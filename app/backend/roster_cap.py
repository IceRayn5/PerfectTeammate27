"""
Cap roster construction using integer linear programming (PuLP).

Key ideas:
• Maximize team score under a salary cap.
• Enforce roster structure, lineup coverage, backups, and variant limits.
• Enforce user-selected maximums by each card's primary/listed position.
• Keep listed position separate from playable-position eligibility.
• Allow any card with valid pitching scores to fill a pitcher role, even when
  its primary/listed position is DH or another hitter position.
• Add configurable two-way hitter credit to pitcher objective scores without
  changing the pure Score_SP or Score_P columns.
• Use soft cap-percentage targets for Lineup / SP / RP / Bench salary spend.

Dependencies:
    pip install pulp pandas
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import pulp

from app.backend.variant_entries import normalize_variant_level


# ---------------------------------------------------------------------------
# STRICTNESS / MODES
# ---------------------------------------------------------------------------

STRICTNESS_K: Dict[str, float] = {
    "very_strict": 2.0,
    "strict": 1.2,
    "balanced": 0.5,
    "loose": 0.25,
    "very_loose": 0.1,
}

# Human-readable fielding positions used in UI / lineup.
POSITION_LABELS: Tuple[str, ...] = (
    "C",
    "1B",
    "2B",
    "3B",
    "SS",
    "LF",
    "CF",
    "RF",
    "DH",
)

# Mapping from human-readable position to flag column in prepared pool.
POSITION_FLAG_MAP: Dict[str, str] = {
    "C": "CanPlay_C",
    "1B": "CanPlay_1B",
    "2B": "CanPlay_2B",
    "3B": "CanPlay_3B",
    "SS": "CanPlay_SS",
    "LF": "CanPlay_LF",
    "CF": "CanPlay_CF",
    "RF": "CanPlay_RF",
    "DH": "CanPlay_DH",
}

# Position to positional score column in scored_df.
POSITION_SCORE_MAP: Dict[str, str] = {
    "C": "Score_C",
    "1B": "Score_1B",
    "2B": "Score_2B",
    "3B": "Score_3B",
    "SS": "Score_SS",
    "LF": "Score_LF",
    "CF": "Score_CF",
    "RF": "Score_RF",
    "DH": "Score_DH",
}

# Primary/listed-position group labels used only for maximum-count rules.
LISTED_GROUPS: Tuple[str, ...] = (
    "C",
    "IF",
    "OF",
    "DH",
)

# OOTP numeric primary-position codes.
LISTED_POSITION_CODE_GROUP: Dict[int, Optional[str]] = {
    1: None,   # P
    2: "C",
    3: "IF",   # 1B
    4: "IF",   # 2B
    5: "IF",   # 3B
    6: "IF",   # SS
    7: "OF",   # LF
    8: "OF",   # CF
    9: "OF",   # RF
    10: "DH",
    11: None,
    12: None,
    13: None,
}


# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

@dataclass
class CapRosterConfig:
    """
    Configuration for cap roster optimization.

    The scored pool is expected to contain the standard score columns,
    position flags, card value, variant level, and card identity fields.
    """

    cap: int
    min_salary: int

    # Minimum pitcher control.
    min_control: float = 0

    roster_size: int = 26

    # Roster structure.
    num_pitchers: int = 12
    num_starters: int = 5

    use_dh: bool = True

    # Soft cap percentage targets. UI passes fractions from 0 to 1.
    pct_hitters: float = 0.50
    pct_sp: float = 0.25
    pct_rp: float = 0.15
    pct_bench: float = 0.10

    # Strictness:
    # very_strict, strict, balanced, loose, very_loose.
    strictness: str = "balanced"

    # Variant limit based on Level != "None".
    variant_limit: int = 26

    # Maximum cards by primary/listed-position group.
    max_listed_catchers: int = 2
    max_listed_infielders: int = 7
    max_listed_outfielders: int = 5
    max_listed_dh: int = 1

    # Displayed UI percent. Internal factor is percent / 200.
    two_way_value_percent: int = 0

    # Minimum number of left-handed or switch hitters.
    # Zero means handedness does not matter.
    minimum_ls_hitters: int = 0

    # Minimum number of left-handed pitchers assigned to SP or RP roles.
    # Zero means handedness does not matter.
    minimum_left_pitchers: int = 0

    # Temporary UI plumbing for roster overrides.
    # Accepted by the config, but intentionally NOT enforced yet.
    force_include_card_ids: Tuple[str, ...] = ()
    force_exclude_card_ids: Tuple[str, ...] = ()

    # Column names.
    score_col: str = "TotalScore"
    value_col: str = "Card Value"
    is_pitcher_col: str = "IsPitcher"
    is_starter_elig_col: str = "IsStarterEligible"

    # Positions.
    position_cols: Tuple[str, ...] = POSITION_LABELS

    lineup_positions_with_dh: Tuple[str, ...] = (
        "C",
        "1B",
        "2B",
        "3B",
        "SS",
        "LF",
        "CF",
        "RF",
        "DH",
    )

    lineup_positions_without_dh: Tuple[str, ...] = (
        "C",
        "1B",
        "2B",
        "3B",
        "SS",
        "LF",
        "CF",
        "RF",
    )

    # Positions requiring at least two playable rostered cards.
    backup_required_positions: Tuple[str, ...] = (
        "C",
        "1B",
        "2B",
        "3B",
        "SS",
        "LF",
        "CF",
        "RF",
    )

    def lineup_positions(self) -> Tuple[str, ...]:
        return (
            self.lineup_positions_with_dh
            if self.use_dh
            else self.lineup_positions_without_dh
        )

    def listed_group_limits(self) -> Dict[str, int]:
        return {
            "C": max(int(self.max_listed_catchers), 0),
            "IF": max(int(self.max_listed_infielders), 0),
            "OF": max(int(self.max_listed_outfielders), 0),
            "DH": max(int(self.max_listed_dh), 0),
        }


# ---------------------------------------------------------------------------
# NORMALIZATION HELPERS
# ---------------------------------------------------------------------------

def _normalize_strictness(value: str) -> str:
    """
    Convert UI labels such as "Very Loose" to "very_loose".
    """
    return (
        str(value or "balanced")
        .strip()
        .lower()
        .replace(" ", "_")
    )


def _to_numeric_series(
    series: pd.Series,
    default: float = 0.0,
) -> pd.Series:
    return (
        pd.to_numeric(series, errors="coerce")
        .fillna(default)
    )


def _to_binary_series(series: pd.Series) -> pd.Series:
    """
    Convert mixed bool, integer, float, and text flags to 0/1 integers.

    Handles:
      True / False
      1 / 0
      "1" / "0"
      "True" / "False"
      "yes" / "no"
    """
    if series is None:
        return pd.Series(dtype=int)

    text = (
        series
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )

    true_values = {
        "1",
        "true",
        "yes",
        "y",
        "t",
    }

    false_values = {
        "0",
        "false",
        "no",
        "n",
        "f",
        "",
    }

    out = pd.Series(
        0,
        index=series.index,
        dtype=int,
    )

    out[text.isin(true_values)] = 1
    out[text.isin(false_values)] = 0

    unknown = ~(
        text.isin(true_values)
        | text.isin(false_values)
    )

    if unknown.any():
        numeric = (
            pd.to_numeric(
                series[unknown],
                errors="coerce",
            )
            .fillna(0)
        )

        out.loc[unknown] = (
            numeric > 0
        ).astype(int)

    return out.astype(int)


def _normalize_cap_pool_df(
    pool_df: pd.DataFrame,
    config: CapRosterConfig,
) -> pd.DataFrame:
    """
    Normalize every field used in comparisons, sums, or PuLP terms.
    """
    df = pool_df.copy()

    numeric_cols = [
        config.score_col,
        config.value_col,
        "Control",
        "Score_SP",
        "Score_P",
        "Score_Best",
        "Score_DH",
    ]

    numeric_cols.extend(
        POSITION_SCORE_MAP.values()
    )

    for col in dict.fromkeys(numeric_cols):
        if col in df.columns:
            df[col] = _to_numeric_series(
                df[col],
                default=0.0,
            )

    binary_cols = [
        config.is_pitcher_col,
        config.is_starter_elig_col,
    ]

    binary_cols.extend(
        POSITION_FLAG_MAP.values()
    )

    for col in dict.fromkeys(binary_cols):
        if col in df.columns:
            df[col] = _to_binary_series(
                df[col]
            )

    if "Level" in df.columns:
        df["Level"] = (
            df["Level"]
            .map(normalize_variant_level)
        )
    else:
        df["Level"] = "None"

    text_cols = [
        "Card ID",
        "LastName",
        "FirstName",
        "Primary Position Name",
        "Bats",
        "Throws",
    ]

    for col in text_cols:
        if col in df.columns:
            df[col] = (
                df[col]
                .fillna("")
                .astype(str)
            )

    return df


# ---------------------------------------------------------------------------
# HITTER HANDEDNESS HELPERS
# ---------------------------------------------------------------------------

def _normalize_bats_value(value: Any) -> str:
    """
    Normalize batting-handedness values.

    Supported values:
      1 / 1.0 / "1" -> R
      2 / 2.0 / "2" -> L
      3 / 3.0 / "3" -> S
      R / L / S      -> unchanged
    """
    if value is None:
        return ""

    text = str(value).strip().upper()

    if text.endswith(".0"):
        text = text[:-2]

    return {
        "1": "R",
        "2": "L",
        "3": "S",
        "R": "R",
        "L": "L",
        "S": "S",
    }.get(text, "")


def _is_ls_hitter_value(value: Any) -> int:
    """
    Return 1 for a left-handed or switch hitter, otherwise 0.
    """
    return int(
        _normalize_bats_value(value)
        in {"L", "S"}
    )


def _normalize_throws_value(value: Any) -> str:
    """
    Normalize throwing-handedness values.

    Supported values:
      1 / 1.0 / "1" -> R
      2 / 2.0 / "2" -> L
      R / L          -> unchanged
    """
    if value is None:
        return ""

    text = str(value).strip().upper()

    if text.endswith(".0"):
        text = text[:-2]

    return {
        "1": "R",
        "2": "L",
        "R": "R",
        "L": "L",
    }.get(text, "")


def _is_left_pitcher_value(value: Any) -> int:
    """
    Return 1 for a left-handed thrower, otherwise 0.
    """
    return int(
        _normalize_throws_value(value) == "L"
    )


# ---------------------------------------------------------------------------
# LISTED-POSITION HELPERS
# ---------------------------------------------------------------------------

def _normalize_position_text(value: Any) -> str:
    text = str(
        value if value is not None else ""
    )

    text = (
        text
        .strip()
        .upper()
        .replace("_", " ")
        .replace("-", " ")
    )

    return " ".join(
        text.split()
    )


def _listed_group_from_value(
    value: Any,
) -> Optional[str]:
    """
    Return C, IF, OF, DH, or None from a listed-position value.
    """
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    # Numeric values may arrive as int, float, or strings such as "10.0".
    try:
        numeric = float(value)

        if numeric.is_integer():
            return LISTED_POSITION_CODE_GROUP.get(
                int(numeric)
            )
    except (TypeError, ValueError):
        pass

    text = _normalize_position_text(value)
    compact = text.replace(" ", "")

    if not compact:
        return None

    if compact in {
        "NAN",
        "NONE",
        "NULL",
    }:
        return None

    if compact in {
        "C",
        "CA",
        "CATCHER",
    }:
        return "C"

    if compact in {
        "1B",
        "2B",
        "3B",
        "SS",
        "IF",
        "INF",
        "INFIELD",
        "INFIELDER",
        "FIRSTBASE",
        "SECONDBASE",
        "THIRDBASE",
        "SHORTSTOP",
    }:
        return "IF"

    if compact in {
        "LF",
        "CF",
        "RF",
        "OF",
        "OUTFIELD",
        "OUTFIELDER",
        "LEFTFIELD",
        "CENTERFIELD",
        "CENTREFIELD",
        "RIGHTFIELD",
    }:
        return "OF"

    if compact in {
        "DH",
        "DESIGNATEDHITTER",
        "DESIGNATEDHIT",
    }:
        return "DH"

    return None


def _listed_group_for_row(
    row: pd.Series,
) -> Optional[str]:
    """
    Prefer PT27's text primary-position field, then fall back to Position.
    """
    if "Primary Position Name" in row.index:
        group = _listed_group_from_value(
            row.get("Primary Position Name")
        )

        if group is not None:
            return group

    return _listed_group_from_value(
        row.get("Position")
    )


def _add_listed_groups(
    df: pd.DataFrame,
) -> pd.DataFrame:
    out = df.copy()

    out["ListedGroup"] = out.apply(
        _listed_group_for_row,
        axis=1,
    )

    return out


# ---------------------------------------------------------------------------
# TWO-WAY SCORE PREPARATION
# ---------------------------------------------------------------------------

def _prepare_two_way_scores(
    df: pd.DataFrame,
    two_way_value_percent: int,
) -> pd.DataFrame:
    """
    Add pitcher objective columns while preserving pure pitcher scores.

    Internal factor:
        selected percent / 200

    Hitter credit:
        max(Score_Best, Score_DH)
    """
    out = df.copy()

    score_sp = _to_numeric_series(
        out.get(
            "Score_SP",
            pd.Series(
                0.0,
                index=out.index,
            ),
        ),
        default=0.0,
    )

    score_p = _to_numeric_series(
        out.get(
            "Score_P",
            pd.Series(
                0.0,
                index=out.index,
            ),
        ),
        default=0.0,
    )

    score_best = _to_numeric_series(
        out.get(
            "Score_Best",
            pd.Series(
                0.0,
                index=out.index,
            ),
        ),
        default=0.0,
    )

    score_dh = _to_numeric_series(
        out.get(
            "Score_DH",
            pd.Series(
                0.0,
                index=out.index,
            ),
        ),
        default=0.0,
    )

    hitter_credit = pd.concat(
        [
            score_best,
            score_dh,
        ],
        axis=1,
    ).max(axis=1)

    try:
        percent = int(
            two_way_value_percent or 0
        )
    except (TypeError, ValueError):
        percent = 0

    percent = max(
        min(percent, 100),
        0,
    )

    factor = percent / 200.0

    out["HitterCredit"] = hitter_credit

    out["Score_TwoWay_SP"] = (
        score_sp
        + hitter_credit * factor
    )

    out["Score_TwoWay_P"] = (
        score_p
        + hitter_credit * factor
    )

    return out


# ---------------------------------------------------------------------------
# FORCE EXCLUDE HELPERS
# ---------------------------------------------------------------------------

def _card_id_key(value: Any) -> str:
    """
    Normalize Card IDs so UI string values compare reliably with
    values loaded from Excel/pandas.
    """
    if value is None:
        return ""

    text = str(value).strip()

    if text.endswith(".0"):
        possible_int = text[:-2]

        if possible_int.lstrip("-").isdigit():
            return possible_int

    return text


def _apply_force_excludes(
    df: pd.DataFrame,
    config: CapRosterConfig,
) -> pd.DataFrame:
    """
    Remove specifically excluded cards from the Cap candidate pool.

    Force Exclude is card-specific. Other versions of the same player
    remain eligible unless separately excluded.
    """
    exclude_keys = {
        _card_id_key(card_id)
        for card_id in (
            config.force_exclude_card_ids
            or ()
        )
        if _card_id_key(card_id)
    }

    if not exclude_keys:
        return df.copy()

    if "Card ID" not in df.columns:
        raise ValueError(
            "Force Exclude cannot be applied because the card pool "
            "does not contain Card ID."
        )

    card_keys = df["Card ID"].apply(
        _card_id_key
    )

    return df[
        ~card_keys.isin(
            exclude_keys
        )
    ].copy()


# ---------------------------------------------------------------------------
# FORCE INCLUDE HELPERS
# ---------------------------------------------------------------------------

def _normalize_listed_position_for_force(
    row: pd.Series,
) -> str:
    """
    Return the card's listed/primary position for Force Include assignment.

    Forced cards are never reassigned away from their listed position.
    Pitcher cards return "P"; their SP/RP role is resolved separately.
    """
    primary_name = row.get(
        "Primary Position Name",
        "",
    )

    text = _normalize_position_text(
        primary_name
    )

    compact = text.replace(
        " ",
        "",
    )

    name_map = {
        "P": "P",
        "SP": "P",
        "RP": "P",
        "CL": "P",
        "PITCHER": "P",
        "STARTINGPITCHER": "P",
        "RELIEFPITCHER": "P",
        "CLOSER": "P",
        "C": "C",
        "CA": "C",
        "CATCHER": "C",
        "1B": "1B",
        "FIRSTBASE": "1B",
        "2B": "2B",
        "SECONDBASE": "2B",
        "3B": "3B",
        "THIRDBASE": "3B",
        "SS": "SS",
        "SHORTSTOP": "SS",
        "LF": "LF",
        "LEFTFIELD": "LF",
        "CF": "CF",
        "CENTERFIELD": "CF",
        "CENTREFIELD": "CF",
        "RF": "RF",
        "RIGHTFIELD": "RF",
        "DH": "DH",
        "DESIGNATEDHITTER": "DH",
    }

    if compact in name_map:
        return name_map[
            compact
        ]

    raw_position = row.get(
        "Position"
    )

    try:
        numeric = float(
            raw_position
        )

        if numeric.is_integer():
            return {
                1: "P",
                2: "C",
                3: "1B",
                4: "2B",
                5: "3B",
                6: "SS",
                7: "LF",
                8: "CF",
                9: "RF",
                10: "DH",
                11: "P",
                12: "P",
                13: "P",
            }.get(
                int(numeric),
                "",
            )

    except (
        TypeError,
        ValueError,
    ):
        pass

    return name_map.get(_normalize_position_text(raw_position).replace(" ", ""), "")


def _forced_pitcher_role(
    row: pd.Series,
) -> str:
    """
    Preserve the card's listed pitcher role.

      11 -> SP
      12 -> RP
      13 -> RP (closer counts as bullpen)
    """
    value = row.get(
        "Pitcher Role",
        11,
    )

    try:
        role_number = int(
            float(value)
        )
    except (
        TypeError,
        ValueError,
    ):
        role_number = 11

    if role_number == 11:
        return "SP"

    if role_number in {
        12,
        13,
    }:
        return "RP"

    return "SP"


def _force_player_key(
    row: pd.Series,
) -> str:
    last = str(
        row.get(
            "LastName",
            "",
        )
    ).strip()

    first = str(
        row.get(
            "FirstName",
            "",
        )
    ).strip()

    return f"{last}|{first}"


def _resolve_force_includes(
    df: pd.DataFrame,
    config: CapRosterConfig,
) -> List[Dict[str, Any]]:
    """
    Resolve specific Force Include Card IDs against the already-filtered
    Cap candidate pool.

    Forced pitchers:
      listed SP -> SP
      listed RP/CL -> RP

    Forced hitters:
      may start only at their listed position,
      otherwise remain on the bench.
    """
    include_ids = [
        card_id
        for card_id in (
            config.force_include_card_ids
            or ()
        )
        if _card_id_key(
            card_id
        )
    ]

    if not include_ids:
        return []

    include_keys = [
        _card_id_key(
            card_id
        )
        for card_id in include_ids
    ]

    if len(
        include_keys
    ) != len(
        set(
            include_keys
        )
    ):
        raise ValueError(
            "The same card is selected more than once "
            "under Force Include."
        )

    exclude_keys = {
        _card_id_key(
            card_id
        )
        for card_id in (
            config.force_exclude_card_ids
            or ()
        )
        if _card_id_key(
            card_id
        )
    }

    overlap = (
        set(
            include_keys
        )
        & exclude_keys
    )

    if overlap:
        raise ValueError(
            "A card cannot be both Force Include "
            "and Force Exclude."
        )

    if "Card ID" not in df.columns:
        raise ValueError(
            "Force Include cannot be applied because the "
            "candidate pool does not contain Card ID."
        )

    pool_card_keys = df[
        "Card ID"
    ].apply(
        _card_id_key
    )

    forced: List[
        Dict[str, Any]
    ] = []

    forced_player_keys = set()

    for requested_id, requested_key in zip(
        include_ids,
        include_keys,
    ):
        matches = df[
            pool_card_keys
            == requested_key
        ]

        if matches.empty:
            raise ValueError(
                f"Force Include card {requested_id} is not eligible "
                f"under the current filters, minimum salary, "
                f"or tournament settings."
            )

        row_index = matches.index[
            0
        ]

        row = matches.iloc[
            0
        ]

        player_key = _force_player_key(
            row
        )

        if player_key != "|":
            if (
                player_key
                in forced_player_keys
            ):
                first_name = str(
                    row.get(
                        "FirstName",
                        "",
                    )
                ).strip()

                last_name = str(
                    row.get(
                        "LastName",
                        "",
                    )
                ).strip()

                player_name = " ".join(
                    part
                    for part in [
                        first_name,
                        last_name,
                    ]
                    if part
                )

                raise ValueError(
                    f"Force Include contains more than one card "
                    f"for {player_name or 'the same player'}. "
                    f"A player may only appear once on the roster."
                )

            forced_player_keys.add(
                player_key
            )

        listed_position = (
            _normalize_listed_position_for_force(
                row
            )
        )

        if listed_position == "P":
            forced.append(
                {
                    "index": row_index,
                    "card_id": requested_key,
                    "role": _forced_pitcher_role(
                        row
                    ),
                    "position": None,
                }
            )

            continue

        if listed_position not in {
            "C",
            "1B",
            "2B",
            "3B",
            "SS",
            "LF",
            "CF",
            "RF",
            "DH",
        }:
            raise ValueError(
                f"Force Include card {requested_id} has an "
                f"unknown listed position."
            )

        if (
            listed_position == "DH"
            and not config.use_dh
        ):
            raise ValueError(
                f"Force Include card {requested_id} is listed as DH, "
                f"but Designated Hitter is disabled."
            )

        forced.append(
            {
                "index": row_index,
                "card_id": requested_key,
                "role": "Hitter",
                "position": listed_position,
            }
        )

    forced_salary = sum(
        float(
            df.at[
                item["index"],
                config.value_col,
            ]
        )
        for item in forced
    )

    if forced_salary > config.cap:
        raise ValueError(
            f"The Force Include cards cost {forced_salary:.0f}, "
            f"which exceeds the cap of {config.cap}."
        )

    forced_sp_count = sum(
        item["role"] == "SP"
        for item in forced
    )

    forced_pitcher_count = sum(
        item["role"] in {
            "SP",
            "RP",
        }
        for item in forced
    )

    if (
        forced_sp_count
        > config.num_starters
    ):
        raise ValueError(
            f"Force Include selects {forced_sp_count} listed "
            f"starting pitchers, but the roster is configured "
            f"for exactly {config.num_starters} SP."
        )

    if (
        forced_pitcher_count
        > config.num_pitchers
    ):
        raise ValueError(
            f"Force Include selects {forced_pitcher_count} pitchers, "
            f"but the roster is configured for only "
            f"{config.num_pitchers} pitchers."
        )

    return forced


# ---------------------------------------------------------------------------
# PUBLIC API
# ---------------------------------------------------------------------------

def build_cap_roster(
    pool_df: pd.DataFrame,
    config: CapRosterConfig,
    solver: Optional[pulp.LpSolver_CMD] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Build an optimal cap roster under the supplied configuration.
    """
    _validate_pool_columns(
        pool_df,
        config,
    )

    # Normalize first, then create derived listed-group
    # and two-way columns.
    df = _normalize_cap_pool_df(
        pool_df,
        config,
    )

    # Force Exclude is applied before all optimization work.
    # With no exclusions selected, this preserves the original
    # Cap optimizer behavior exactly.
    df = _apply_force_excludes(
        df,
        config,
    )

    df = _add_listed_groups(df)

    df = _prepare_two_way_scores(
        df,
        config.two_way_value_percent,
    )

    # Minimum salary is a card-pool filter.
    df = df[
        df[config.value_col]
        >= config.min_salary
    ].copy()

    if df.empty:
        raise ValueError(
            "No players meet the minimum salary requirement "
            "for this tournament."
        )

    forced_includes = (
        _resolve_force_includes(
            df,
            config,
        )
    )

    if len(df) < config.roster_size:
        raise ValueError(
            f"Not enough players ({len(df)}) to fill a "
            f"{config.roster_size}-man roster."
        )

    if solver is None:
        solver = pulp.PULP_CBC_CMD(
            msg=False
        )

    idx = list(df.index)

    positions = config.position_cols
    lineup_positions = config.lineup_positions()
    backup_positions = (
        config.backup_required_positions
    )

    # -------------------------------------------------------------------
    # PRECOMPUTED DATA
    # -------------------------------------------------------------------

    salary = (
        df[config.value_col]
        .to_dict()
    )

    score_sp_pure = df["Score_SP"]
    score_p_pure = df["Score_P"]

    control = df.get(
        "Control",
        pd.Series(
            0.0,
            index=df.index,
        ),
    )

    # Pitcher eligibility comes from pitching scores,
    # not listed position or IsPitcher.
    pitcher_eligible_series = (
        (
            (score_p_pure > 0)
            | (score_sp_pure > 0)
        )
        & (
            control
            >= float(config.min_control)
        )
    ).astype(int)

    starter_flag = (
        df[config.is_starter_elig_col]
        .astype(int)
    )

    starter_eligible_series = (
        (score_sp_pure > 0)
        & (starter_flag > 0)
        & (
            control
            >= float(config.min_control)
        )
    ).astype(int)

    pitcher_eligible = (
        pitcher_eligible_series
        .to_dict()
    )

    starter_eligible = (
        starter_eligible_series
        .to_dict()
    )

    score_sp = (
        df["Score_TwoWay_SP"]
        .to_dict()
    )

    score_rp = (
        df["Score_TwoWay_P"]
        .to_dict()
    )

    hitter_credit = (
        df["HitterCredit"]
        .to_dict()
    )

    # A bench hitter needs actual hitter value.
    # Playable positions remain separate and determine
    # lineup and backup coverage.
    # Listed pitchers must occupy a pitching slot, even if their
    # batting score is positive.  Preserve two-way pitcher objective
    # credit and allow hitter-listed two-way cards to fill SP/RP.
    listed_positions = df.apply(_normalize_listed_position_for_force, axis=1)
    listed_pitcher = listed_positions.eq("P")
    hitter_eligible = (
        (df["HitterCredit"] > 0) & ~listed_pitcher
    ).astype(int).to_dict()

    # Left-handed / switch-hitter flag.
    # This is counted only when the card fills a hitter role,
    # never when the card is assigned as a pitcher.
    is_ls_hitter = (
        df.get(
            "Bats",
            pd.Series(
                "",
                index=df.index,
            ),
        )
        .apply(_is_ls_hitter_value)
        .astype(int)
        .to_dict()
    )

    # Left-handed pitcher flag.
    # This counts only when the card is assigned to SP or RP.
    is_left_pitcher = (
        df.get(
            "Throws",
            pd.Series(
                "",
                index=df.index,
            ),
        )
        .apply(_is_left_pitcher_value)
        .astype(int)
        .to_dict()
    )

    # Variant flag: Level != "None".
    level_series = (
        df["Level"]
        .astype(str)
        .str.strip()
    )

    is_variant = (
        level_series != "None"
    ).astype(int).to_dict()

    # Listed-position group membership.
    listed_group = (
        df["ListedGroup"]
        .to_dict()
    )

    # Playable-position eligibility.
    pos_elig: Dict[tuple, int] = {}

    for i in idx:
        for position in positions:
            flag_col = POSITION_FLAG_MAP[
                position
            ]

            pos_elig[(i, position)] = (
                int(df.at[i, flag_col])
                if flag_col in df.columns
                else 0
            )
            if listed_pitcher.at[i]:
                pos_elig[(i, position)] = 0
            elif position == "DH" and listed_positions.at[i] == "DH":
                # Scoring's legacy role flags suppress batting flags on
                # two-way cards. A listed DH may still fill its DH role.
                pos_elig[(i, position)] = int(df.at[i, "Score_DH"] > 0)

    # Position-specific lineup scores.
    if "DH" in lineup_positions and not any(
        pos_elig.get((i, "DH"), 0) > 0 for i in idx
    ):
        raise ValueError(
            "Designated Hitter (DH) is enabled, but no eligible card can "
            "fill the DH lineup spot. Check the active profile's DH modifiers "
            "(all-zero DH weights can cause this), card filters and Force "
            "Exclude selections. Disable DH only if the tournament does not "
            "require one."
        )

    pos_score: Dict[tuple, float] = {}

    for i in idx:
        for position in lineup_positions:
            score_col = POSITION_SCORE_MAP[
                position
            ]

            pos_score[(i, position)] = (
                float(df.at[i, score_col])
                if score_col in df.columns
                else 0.0
            )

    role_targets, bench_count = (
        _compute_role_salary_targets(
            config
        )
    )

    minimum_ls_hitters = max(
        int(config.minimum_ls_hitters or 0),
        0,
    )

    hitter_slots = (
        len(lineup_positions)
        + bench_count
    )

    if minimum_ls_hitters > hitter_slots:
        raise ValueError(
            f"The requested minimum of {minimum_ls_hitters} L/S hitters "
            f"is impossible because this roster has only "
            f"{hitter_slots} hitter spots."
        )

    minimum_left_pitchers = max(
        int(config.minimum_left_pitchers or 0),
        0,
    )

    if minimum_left_pitchers > config.num_pitchers:
        raise ValueError(
            f"The requested minimum of {minimum_left_pitchers} "
            f"left-handed pitchers is impossible because this roster "
            f"contains only {config.num_pitchers} pitcher spots."
        )

    # -------------------------------------------------------------------
    # MODEL VARIABLES
    # -------------------------------------------------------------------

    prob = pulp.LpProblem(
        "CapRosterILP",
        pulp.LpMaximize,
    )

    # Selected on roster.
    x = pulp.LpVariable.dicts(
        "x",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    # Assigned starting pitcher.
    sp = pulp.LpVariable.dicts(
        "sp",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    # Assigned relief pitcher.
    rp = pulp.LpVariable.dicts(
        "rp",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    # Assigned starting lineup position.
    z = pulp.LpVariable.dicts(
        "z",
        (
            (i, position)
            for i in idx
            for position in lineup_positions
        ),
        0,
        1,
        pulp.LpBinary,
    )

    # Assigned bench hitter.
    bench = pulp.LpVariable.dicts(
        "bench",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    # -------------------------------------------------------------------
    # OBJECTIVE
    # -------------------------------------------------------------------

    # Pitcher roles use the derived two-way scores.
    # Pure Score_SP and Score_P remain untouched.
    role_score_term = (
        pulp.lpSum(
            score_sp[i] * sp[i]
            for i in idx
        )
        + pulp.lpSum(
            score_rp[i] * rp[i]
            for i in idx
        )
        + pulp.lpSum(
            pos_score[(i, position)]
            * z[(i, position)]
            for i in idx
            for position in lineup_positions
        )
        + pulp.lpSum(
            hitter_credit[i]
            * bench[i]
            for i in idx
        )
    )

    # Tiny tie-breaker toward spending available cap.
    cap_term = (
        1e-4
        * pulp.lpSum(
            salary[i] * x[i]
            for i in idx
        )
    )

    # Salary by selected role for soft allocation penalties.
    salary_lineup = pulp.lpSum(
        salary[i] * z[(i, position)]
        for i in idx
        for position in lineup_positions
    )

    salary_sp = pulp.lpSum(
        salary[i] * sp[i]
        for i in idx
    )

    salary_rp = pulp.lpSum(
        salary[i] * rp[i]
        for i in idx
    )

    salary_bench = pulp.lpSum(
        salary[i] * bench[i]
        for i in idx
    )

    # Under-spend penalty for lineup.
    u_hit = pulp.LpVariable(
        "u_hit",
        lowBound=0,
    )

    # Over-spend penalties for the other role groups.
    o_sp = pulp.LpVariable(
        "o_sp",
        lowBound=0,
    )

    o_rp = pulp.LpVariable(
        "o_rp",
        lowBound=0,
    )

    o_bench = pulp.LpVariable(
        "o_bench",
        lowBound=0,
    )

    prob += (
        u_hit
        >= role_targets["hitters"]
        - salary_lineup
    )

    prob += (
        o_sp
        >= salary_sp
        - role_targets["SP"]
    )

    prob += (
        o_rp
        >= salary_rp
        - role_targets["RP"]
    )

    prob += (
        o_bench
        >= salary_bench
        - role_targets["bench"]
    )

    strictness_key = _normalize_strictness(
        config.strictness
    )

    strictness_value = STRICTNESS_K.get(
        strictness_key,
        STRICTNESS_K["balanced"],
    )

    avg_score = float(
        df[config.score_col].mean()
    )

    avg_value = float(
        df[config.value_col].mean()
    )

    score_per_salary = (
        avg_score
        / max(avg_value, 1.0)
    )

    penalty_coeff = (
        strictness_value
        * score_per_salary
        * 5.0
    )

    cap_shape_penalty = (
        penalty_coeff
        * (
            u_hit
            + o_sp
            + o_rp
            + o_bench
        )
    )

    prob += (
        role_score_term
        + cap_term
        - cap_shape_penalty
    ), "TotalObjective"

    # -------------------------------------------------------------------
    # CONSTRAINTS
    # -------------------------------------------------------------------

    # Total roster size.
    prob += (
        pulp.lpSum(
            x[i]
            for i in idx
        )
        == config.roster_size
    )

    # Pitcher counts are based on assigned pitcher roles,
    # not listed position and not IsPitcher.
    prob += (
        pulp.lpSum(
            sp[i] + rp[i]
            for i in idx
        )
        == config.num_pitchers
    )

    # Exact number of starting pitchers.
    prob += (
        pulp.lpSum(
            sp[i]
            for i in idx
        )
        == config.num_starters
    )

    # Salary cap.
    prob += (
        pulp.lpSum(
            salary[i] * x[i]
            for i in idx
        )
        <= config.cap
    )

    # Exactly one starter at each active lineup position.
    for position in lineup_positions:
        prob += (
            pulp.lpSum(
                z[(i, position)]
                for i in idx
            )
            == 1
        )

    for i in idx:
        sum_lineup_assignments = pulp.lpSum(
            z[(i, position)]
            for position in lineup_positions
        )

        # Every selected card fills exactly one optimizer role:
        # SP, RP, one lineup position, or bench.
        prob += (
            sp[i]
            + rp[i]
            + sum_lineup_assignments
            + bench[i]
            == x[i]
        )

        # Pitching-role eligibility.
        prob += (
            sp[i]
            <= starter_eligible[i]
        )

        prob += (
            rp[i]
            <= pitcher_eligible[i]
        )

        # Bench hitter eligibility.
        prob += (
            bench[i]
            <= hitter_eligible[i]
        )

        # Starting-lineup eligibility still comes from
        # actual playable-position flags.
        for position in lineup_positions:
            prob += (
                z[(i, position)]
                <= pos_elig[(i, position)]
            )

        # One player cannot occupy multiple lineup positions.
        prob += (
            sum_lineup_assignments
            <= 1
        )

    # Force Include cards are hard constraints.
    # A forced hitter may start only at the card's listed position,
    # or remain on the bench. It may never be reassigned elsewhere.
    for forced_item in forced_includes:
        i = forced_item[
            "index"
        ]

        role = forced_item[
            "role"
        ]

        listed_position = (
            forced_item[
                "position"
            ]
        )

        prob += (
            x[i] == 1
        )

        if role == "SP":
            if (
                starter_eligible[i]
                <= 0
            ):
                raise ValueError(
                    f"Force Include card "
                    f"{forced_item['card_id']} is listed as SP "
                    f"but is not eligible for an SP role under "
                    f"the current control/scoring settings."
                )

            prob += (
                sp[i] == 1
            )

        elif role == "RP":
            if (
                pitcher_eligible[i]
                <= 0
            ):
                raise ValueError(
                    f"Force Include card "
                    f"{forced_item['card_id']} is listed as RP/CL "
                    f"but is not eligible for a pitcher role under "
                    f"the current control/scoring settings."
                )

            prob += (
                rp[i] == 1
            )

        elif role == "Hitter":
            if (
                hitter_eligible[i]
                <= 0
            ):
                raise ValueError(
                    f"Force Include card "
                    f"{forced_item['card_id']} has no usable hitter "
                    f"score and cannot fill a hitter roster spot."
                )

            prob += (
                sp[i] == 0
            )

            prob += (
                rp[i] == 0
            )

            for lineup_position in (
                lineup_positions
            ):
                if (
                    lineup_position
                    == listed_position
                ):
                    continue

                prob += (
                    z[
                        (
                            i,
                            lineup_position,
                        )
                    ]
                    == 0
                )

            if (
                listed_position
                in lineup_positions
            ):
                if (
                    pos_elig[
                        (
                            i,
                            listed_position,
                        )
                    ]
                    <= 0
                ):
                    raise ValueError(
                        f"Force Include card "
                        f"{forced_item['card_id']} is listed at "
                        f"{listed_position}, but the imported card data "
                        f"does not show it as playable there."
                    )

                prob += (
                    z[
                        (
                            i,
                            listed_position,
                        )
                    ]
                    + bench[i]
                    == 1
                )

            else:
                prob += (
                    bench[i] == 1
                )

    # Exact bench count follows from roster size,
    # pitcher count, and active lineup size.
    prob += (
        pulp.lpSum(
            bench[i]
            for i in idx
        )
        == bench_count
    )

    # Backup coverage uses playable positions,
    # regardless of primary/listed position.
    for position in backup_positions:
        prob += (
            pulp.lpSum(
                x[i]
                * pos_elig[(i, position)]
                for i in idx
            )
            >= 2
        )

    # Hard maximums by primary/listed-position group.
    for group, limit in (
        config.listed_group_limits().items()
    ):
        prob += (
            pulp.lpSum(
                x[i]
                * int(
                    listed_group[i] == group
                )
                for i in idx
            )
            <= limit
        )

    # Minimum left-handed / switch hitters.
    # Count only cards assigned to lineup or bench hitter roles.
    if minimum_ls_hitters > 0:
        prob += (
            pulp.lpSum(
                is_ls_hitter[i]
                * (
                    bench[i]
                    + pulp.lpSum(
                        z[(i, position)]
                        for position in lineup_positions
                    )
                )
                for i in idx
            )
            >= minimum_ls_hitters
        )

    # Minimum left-handed pitchers.
    # Count only cards assigned to SP or RP roles.
    if minimum_left_pitchers > 0:
        prob += (
            pulp.lpSum(
                is_left_pitcher[i]
                * (
                    sp[i]
                    + rp[i]
                )
                for i in idx
            )
            >= minimum_left_pitchers
        )

    # Variant limit.
    if config.variant_limit < config.roster_size:
        prob += (
            pulp.lpSum(
                x[i] * is_variant[i]
                for i in idx
            )
            <= max(
                config.variant_limit,
                0,
            )
        )

    # One card version per real player.
    if {
        "LastName",
        "FirstName",
    }.issubset(df.columns):
        df["PlayerKey"] = (
            df["LastName"]
            .astype(str)
            .str.strip()
            + "|"
            + df["FirstName"]
            .astype(str)
            .str.strip()
        )

        player_groups = (
            df.groupby("PlayerKey").groups
        )

        for player_key, rows in (
            player_groups.items()
        ):
            if player_key == "|":
                continue

            if len(rows) > 1:
                prob += (
                    pulp.lpSum(
                        x[i]
                        for i in rows
                    )
                    <= 1
                )

    # -------------------------------------------------------------------
    # SOLVE
    # -------------------------------------------------------------------

    status = prob.solve(solver)

    status_text = pulp.LpStatus[
        status
    ]

    if status_text != "Optimal":
        raise RuntimeError(
            "Cap roster optimization failed. "
            f"Status: {status_text}"
        )

    # -------------------------------------------------------------------
    # EXTRACT SOLUTION
    # -------------------------------------------------------------------

    selected_idx = [
        i
        for i in idx
        if (
            x[i].value() is not None
            and x[i].value() > 0.5
        )
    ]

    roster_df = (
        df.loc[selected_idx]
        .copy()
    )

    roster_df["OnRoster"] = 1

    # Report and validate the same effective position flags the solver used.
    for (index, position), eligible in pos_elig.items():
        if index in roster_df.index:
            roster_df.at[index, POSITION_FLAG_MAP[position]] = eligible

    forced_index_set = {
        item["index"]
        for item in forced_includes
    }

    roster_df[
        "ForceIncluded"
    ] = [
        roster_index
        in forced_index_set
        for roster_index
        in roster_df.index
    ]

    team_roles = []
    lineup_position_values = []
    selected_as_pitcher_values = []

    for i in roster_df.index:
        sp_value = sp[i].value()
        rp_value = rp[i].value()

        is_sp = bool(
            sp_value is not None
            and sp_value > 0.5
        )

        is_rp = bool(
            rp_value is not None
            and rp_value > 0.5
        )

        if is_sp:
            team_role = "SP"
            lineup_position = None
            selected_as_pitcher = 1

        elif is_rp:
            team_role = "RP"
            lineup_position = None
            selected_as_pitcher = 1

        else:
            lineup_position = None

            for position in lineup_positions:
                assignment_value = (
                    z[(i, position)].value()
                )

                if (
                    assignment_value is not None
                    and assignment_value > 0.5
                ):
                    lineup_position = position
                    break

            if lineup_position is not None:
                team_role = "Starter"
            else:
                team_role = "Bench"

            selected_as_pitcher = 0

        team_roles.append(
            team_role
        )

        lineup_position_values.append(
            lineup_position
        )

        selected_as_pitcher_values.append(
            selected_as_pitcher
        )

    roster_df["TeamRole"] = team_roles

    roster_df["LineupPos"] = (
        lineup_position_values
    )

    # This distinguishes assigned pitcher role from the original
    # static IsPitcher field. A listed-DH two-way card selected
    # as an SP or RP will correctly receive value 1 here.
    roster_df["SelectedAsPitcher"] = (
        selected_as_pitcher_values
    )

    role_order = {
        "SP": 0,
        "RP": 1,
        "Starter": 2,
        "Bench": 3,
    }

    roster_df["RoleSort"] = (
        roster_df["TeamRole"]
        .map(role_order)
        .fillna(99)
    )

    roster_df = (
        roster_df
        .sort_values(
            [
                "RoleSort",
                config.score_col,
            ],
            ascending=[
                True,
                False,
            ],
        )
        .drop(
            columns=["RoleSort"]
        )
        .reset_index(drop=True)
    )

    validation = validate_cap_roster(roster_df, config)
    if not validation["ok"]:
        raise RuntimeError("Invalid cap roster: " + "; ".join(validation["errors"]))

    summary = summarize_cap_roster(
        roster_df,
        config,
        role_targets,
    )

    summary["solver_status"] = status_text
    summary["solution_status"] = pulp.LpSolution.get(prob.sol_status, "Unknown")
    summary["objective_value"] = float(pulp.value(prob.objective))
    return roster_df, summary


# ---------------------------------------------------------------------------
# ROLE TARGET CALCULATION
# ---------------------------------------------------------------------------

def _compute_role_salary_targets(
    config: CapRosterConfig,
) -> tuple[Dict[str, float], int]:
    """
    Compute target salary spend for lineup hitters, SP, RP, and bench.

    Each role receives its minimum-salary baseline first. The selected
    percentages divide only the discretionary cap remaining above that floor.
    """
    lineup_count = len(
        config.lineup_positions()
    )

    bench_count = (
        config.roster_size
        - config.num_pitchers
        - lineup_count
    )

    if bench_count < 0:
        raise ValueError(
            "Roster structure impossible: "
            "negative bench count."
        )

    if config.num_starters > config.num_pitchers:
        raise ValueError(
            "Roster structure impossible: "
            "starting pitchers exceed total pitchers."
        )

    baseline_hitters = (
        lineup_count
        * config.min_salary
    )

    baseline_sp = (
        config.num_starters
        * config.min_salary
    )

    baseline_rp = (
        (
            config.num_pitchers
            - config.num_starters
        )
        * config.min_salary
    )

    baseline_bench = (
        bench_count
        * config.min_salary
    )

    total_baseline = (
        baseline_hitters
        + baseline_sp
        + baseline_rp
        + baseline_bench
    )

    if total_baseline > config.cap:
        raise ValueError(
            f"Cap {config.cap} is too low to fill the roster "
            f"at minimum salary. Baseline = {total_baseline}."
        )

    discretionary = max(
        config.cap - total_baseline,
        0.0,
    )

    pct_hitters = max(
        config.pct_hitters,
        0.0,
    )

    pct_sp = max(
        config.pct_sp,
        0.0,
    )

    pct_rp = max(
        config.pct_rp,
        0.0,
    )

    pct_bench = max(
        config.pct_bench,
        0.0,
    )

    total_pct = (
        pct_hitters
        + pct_sp
        + pct_rp
        + pct_bench
    )

    if total_pct <= 0:
        pct_hitters = 0.25
        pct_sp = 0.25
        pct_rp = 0.25
        pct_bench = 0.25
        total_pct = 1.0

    pct_hitters /= total_pct
    pct_sp /= total_pct
    pct_rp /= total_pct
    pct_bench /= total_pct

    target_hitters = (
        baseline_hitters
        + pct_hitters * discretionary
    )

    target_sp = (
        baseline_sp
        + pct_sp * discretionary
    )

    target_rp = (
        baseline_rp
        + pct_rp * discretionary
    )

    target_bench = (
        baseline_bench
        + pct_bench * discretionary
    )

    return {
        "hitters": float(target_hitters),
        "SP": float(target_sp),
        "RP": float(target_rp),
        "bench": float(target_bench),
    }, bench_count


# ---------------------------------------------------------------------------
# INPUT VALIDATION
# ---------------------------------------------------------------------------

def _validate_pool_columns(
    pool_df: pd.DataFrame,
    config: CapRosterConfig,
) -> None:
    required = [
        config.score_col,
        config.value_col,
        config.is_pitcher_col,
        config.is_starter_elig_col,
        "Score_SP",
        "Score_P",
        "Score_Best",
        "Score_DH",
        "Position",
    ]

    missing = [
        col
        for col in required
        if col not in pool_df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required pool_df columns: {missing}"
        )

    flag_cols = set(
        POSITION_FLAG_MAP.values()
    )

    missing_flags = [
        col
        for col in flag_cols
        if col not in pool_df.columns
    ]

    if missing_flags:
        raise ValueError(
            f"Missing position flags: {missing_flags}"
        )


# ---------------------------------------------------------------------------
# SUMMARY
# ---------------------------------------------------------------------------

def summarize_cap_roster(
    roster_df: pd.DataFrame,
    config: CapRosterConfig,
    role_targets: Dict[str, float],
) -> Dict[str, Any]:
    """
    Return totals and role-allocation details for the results screen.
    """
    df = _normalize_cap_pool_df(
        roster_df,
        config,
    )

    if "ListedGroup" not in df.columns:
        df = _add_listed_groups(df)

    total_score = float(
        df[config.score_col].sum()
    )

    total_value = float(
        df[config.value_col].sum()
    )

    cap_used_pct = (
        total_value
        / config.cap
        * 100
        if config.cap > 0
        else 0
    )

    num_players = len(df)

    if "TeamRole" in df.columns:
        num_pitchers = int(
            df["TeamRole"]
            .isin(["SP", "RP"])
            .sum()
        )

        num_sp = int(
            (
                df["TeamRole"] == "SP"
            ).sum()
        )

        num_rp = int(
            (
                df["TeamRole"] == "RP"
            ).sum()
        )

        num_hit_starters = int(
            (
                df["TeamRole"] == "Starter"
            ).sum()
        )
    else:
        num_pitchers = 0
        num_sp = 0
        num_rp = 0
        num_hit_starters = 0

    salary_hit = float(
        df.loc[
            df["TeamRole"] == "Starter",
            config.value_col,
        ].sum()
    )

    salary_sp = float(
        df.loc[
            df["TeamRole"] == "SP",
            config.value_col,
        ].sum()
    )

    salary_rp = float(
        df.loc[
            df["TeamRole"] == "RP",
            config.value_col,
        ].sum()
    )

    salary_bench = float(
        df.loc[
            df["TeamRole"] == "Bench",
            config.value_col,
        ].sum()
    )

    num_variants = int(
        (
            df["Level"]
            .astype(str)
            .str.strip()
            != "None"
        ).sum()
    )

    if "TeamRole" in df.columns:
        hitter_role_mask = (
            df["TeamRole"]
            .isin(["Starter", "Bench"])
        )
    else:
        hitter_role_mask = pd.Series(
            False,
            index=df.index,
        )

    bats_series = df.get(
        "Bats",
        pd.Series(
            "",
            index=df.index,
        ),
    )

    num_ls_hitters = int(
        (
            bats_series
            .apply(_is_ls_hitter_value)
            .astype(bool)
            & hitter_role_mask
        ).sum()
    )

    throws_series = df.get(
        "Throws",
        pd.Series(
            "",
            index=df.index,
        ),
    )

    pitcher_role_mask = (
        df["TeamRole"]
        .isin(["SP", "RP"])
        if "TeamRole" in df.columns
        else pd.Series(
            False,
            index=df.index,
        )
    )

    num_left_pitchers = int(
        (
            throws_series
            .apply(_is_left_pitcher_value)
            .astype(bool)
            & pitcher_role_mask
        ).sum()
    )

    listed_counts = {
        group: int(
            (
                df["ListedGroup"] == group
            ).sum()
        )
        for group in LISTED_GROUPS
    }

    if total_value > 0:
        actual_pct = {
            "hitters": (
                salary_hit / total_value
            ),
            "SP": (
                salary_sp / total_value
            ),
            "RP": (
                salary_rp / total_value
            ),
            "bench": (
                salary_bench / total_value
            ),
        }
    else:
        actual_pct = {
            "hitters": 0.0,
            "SP": 0.0,
            "RP": 0.0,
            "bench": 0.0,
        }

    target_total = sum(
        role_targets.values()
    )

    if target_total > 0:
        target_pct = {
            key: value / target_total
            for key, value
            in role_targets.items()
        }
    else:
        target_pct = {
            "hitters": 0.25,
            "SP": 0.25,
            "RP": 0.25,
            "bench": 0.25,
        }

    return {
        "total_score": total_score,
        "total_value": total_value,
        "cap": config.cap,
        "cap_used_pct": cap_used_pct,
        "num_players": num_players,
        "num_pitchers": num_pitchers,
        "num_SP": num_sp,
        "num_RP": num_rp,
        "num_hit_starters": num_hit_starters,
        "num_variants": num_variants,
        "variant_limit": config.variant_limit,
        "listed_group_counts": listed_counts,
        "listed_group_limits": (
            config.listed_group_limits()
        ),
        "two_way_value_percent": (
            config.two_way_value_percent
        ),
        "minimum_ls_hitters": (
            config.minimum_ls_hitters
        ),
        "num_ls_hitters": num_ls_hitters,
        "minimum_left_pitchers": (
            config.minimum_left_pitchers
        ),
        "num_left_pitchers": (
            num_left_pitchers
        ),
        "role_salary": {
            "hitters": salary_hit,
            "SP": salary_sp,
            "RP": salary_rp,
            "bench": salary_bench,
        },
        "role_pct_actual": actual_pct,
        "role_salary_target": role_targets,
        "role_pct_target": target_pct,
        "strictness": config.strictness,
    }


# ---------------------------------------------------------------------------
# FINAL ROSTER VALIDATION
# ---------------------------------------------------------------------------

def validate_cap_roster(
    roster_df: pd.DataFrame,
    config: CapRosterConfig,
) -> Dict[str, Any]:
    """
    Validate an extracted cap roster against its major hard constraints.
    """
    df = _normalize_cap_pool_df(
        roster_df,
        config,
    )

    if "ListedGroup" not in df.columns:
        df = _add_listed_groups(df)

    errors: list[str] = []
    checks: Dict[str, bool] = {}

    if "TeamRole" in df.columns:
        roles = df["TeamRole"]
        listed_pitchers = df.apply(
            _normalize_listed_position_for_force, axis=1
        ).eq("P")
        misplaced = listed_pitchers & ~roles.isin(["SP", "RP"])
        checks["listed_pitcher_roles"] = not misplaced.any()
        if misplaced.any():
            errors.append("Listed pitcher(s) assigned to hitter roles: " +
                          ", ".join(df.loc[misplaced, "Card ID"].astype(str)))
        checks["valid_roles"] = roles.isin(["SP", "RP", "Starter", "Bench"]).all()
        if not checks["valid_roles"]:
            errors.append("Unexpected roster role.")
        checks["hitter_count"] = int(roles.isin(["Starter", "Bench"]).sum()) == (
            config.roster_size - config.num_pitchers
        )
        if not checks["hitter_count"]:
            errors.append("Actual hitter count does not match roster configuration.")
        if "LineupPos" in df.columns:
            starters = df.loc[roles.eq("Starter")]
            lineup_ok = True
            for _, row in starters.iterrows():
                position = row["LineupPos"]
                if position not in config.lineup_positions() or not row.get(
                    POSITION_FLAG_MAP.get(position, ""), 0
                ):
                    lineup_ok = False
            if df.loc[~roles.eq("Starter"), "LineupPos"].notna().any():
                lineup_ok = False
            checks["lineup_assignments"] = lineup_ok
            if not lineup_ok:
                errors.append("Invalid or ineligible starting lineup assignment.")
        if "SelectedAsPitcher" in df.columns:
            checks["pitcher_assignment_flag"] = (
                pd.to_numeric(df["SelectedAsPitcher"], errors="coerce")
                .eq(roles.isin(["SP", "RP"]).astype(int)).all()
            )
            if not checks["pitcher_assignment_flag"]:
                errors.append("Pitcher assignment flags disagree with roster roles.")
    if "Card ID" in df.columns:
        checks["unique_card_ids"] = not df["Card ID"].duplicated().any()
        if not checks["unique_card_ids"]:
            errors.append("The roster contains duplicate Card IDs.")
        selected_ids = df["Card ID"].map(_card_id_key)
        include_ids = {_card_id_key(value) for value in config.force_include_card_ids}
        exclude_ids = {_card_id_key(value) for value in config.force_exclude_card_ids}
        include_ids.discard("")
        exclude_ids.discard("")
        checks["forced_includes"] = include_ids.issubset(set(selected_ids))
        checks["forced_excludes"] = not bool(exclude_ids.intersection(selected_ids))
        if not checks["forced_includes"]:
            errors.append("One or more Force Include cards are missing.")
        if not checks["forced_excludes"]:
            errors.append("A Force Exclude card appears on the roster.")
        if "TeamRole" in df.columns:
            for _, row in df.loc[selected_ids.isin(include_ids)].iterrows():
                listed = _normalize_listed_position_for_force(row)
                role = row["TeamRole"]
                valid = (
                    role == _forced_pitcher_role(row) if listed == "P"
                    else role == "Bench" or (
                        role == "Starter" and row.get("LineupPos") == listed
                    )
                )
                if not valid:
                    checks["forced_includes"] = False
                    errors.append(f"Force Include card {row['Card ID']} has the wrong assigned role.")

    # Roster size.
    if len(df) != config.roster_size:
        errors.append(
            f"Roster size {len(df)} != expected "
            f"{config.roster_size}."
        )
        checks["roster_size"] = False
    else:
        checks["roster_size"] = True

    # Pitcher-role count.
    if "TeamRole" in df.columns:
        num_pitchers = int(
            df["TeamRole"]
            .isin(["SP", "RP"])
            .sum()
        )

        if num_pitchers != config.num_pitchers:
            errors.append(
                f"Pitcher count {num_pitchers} != expected "
                f"{config.num_pitchers}."
            )
            checks["pitcher_count"] = False
        else:
            checks["pitcher_count"] = True
    else:
        errors.append(
            "Missing 'TeamRole' column; "
            "cannot verify pitcher count."
        )
        checks["pitcher_count"] = False

    # Starting-pitcher count.
    if "TeamRole" in df.columns:
        num_sp = int(
            (
                df["TeamRole"] == "SP"
            ).sum()
        )

        if num_sp != config.num_starters:
            errors.append(
                f"SP count {num_sp} != expected "
                f"{config.num_starters}."
            )
            checks["sp_count"] = False
        else:
            checks["sp_count"] = True
    else:
        errors.append(
            "Missing 'TeamRole' column; "
            "cannot verify SP count."
        )
        checks["sp_count"] = False

    # Salary cap.
    total_value = float(
        df[config.value_col].sum()
    )

    if total_value > config.cap + 1e-6:
        errors.append(
            f"Total value {total_value} exceeds "
            f"cap {config.cap}."
        )
        checks["salary_cap"] = False
    else:
        checks["salary_cap"] = True

    # Lineup coverage.
    if "LineupPos" in df.columns:
        lineup_counts = (
            df["LineupPos"]
            .value_counts(dropna=True)
            .to_dict()
        )

        lineup_ok = True

        for position in (
            config.lineup_positions()
        ):
            count = lineup_counts.get(
                position,
                0,
            )

            if count != 1:
                errors.append(
                    f"Lineup position {position} has "
                    f"{count} starters, expected 1."
                )
                lineup_ok = False

        checks["lineup_filled"] = lineup_ok
    else:
        errors.append(
            "Missing 'LineupPos' column; "
            "cannot verify lineup."
        )
        checks["lineup_filled"] = False

    # Backup coverage.
    backups_ok = True

    for position in (
        config.backup_required_positions
    ):
        flag_col = POSITION_FLAG_MAP[
            position
        ]

        if flag_col not in df.columns:
            errors.append(
                f"Cannot check backups: "
                f"'{flag_col}' missing."
            )
            backups_ok = False
            continue

        eligible_count = int(
            (
                df[flag_col] > 0
            ).sum()
        )

        if eligible_count < 2:
            errors.append(
                f"Position {position} has "
                f"{eligible_count} eligible players; "
                "needs at least 2."
            )
            backups_ok = False

    checks["backups"] = backups_ok

    # Listed-position maximums.
    listed_limits_ok = True

    for group, limit in (
        config.listed_group_limits().items()
    ):
        count = int(
            (
                df["ListedGroup"] == group
            ).sum()
        )

        if count > limit:
            errors.append(
                f"Listed group {group} has "
                f"{count} cards; maximum is {limit}."
            )
            listed_limits_ok = False

    checks["listed_group_limits"] = (
        listed_limits_ok
    )

    # Minimum left-handed / switch hitters.
    minimum_ls_hitters = max(
        int(config.minimum_ls_hitters or 0),
        0,
    )

    if "TeamRole" in df.columns:
        hitter_role_mask = (
            df["TeamRole"]
            .isin(["Starter", "Bench"])
        )

        bats_series = df.get(
            "Bats",
            pd.Series(
                "",
                index=df.index,
            ),
        )

        num_ls_hitters = int(
            (
                bats_series
                .apply(_is_ls_hitter_value)
                .astype(bool)
                & hitter_role_mask
            ).sum()
        )

        if num_ls_hitters < minimum_ls_hitters:
            errors.append(
                f"L/S hitter count {num_ls_hitters} is below "
                f"the requested minimum of {minimum_ls_hitters}."
            )
            checks["minimum_ls_hitters"] = False
        else:
            checks["minimum_ls_hitters"] = True
    else:
        errors.append(
            "Missing 'TeamRole' column; "
            "cannot verify L/S hitter minimum."
        )
        checks["minimum_ls_hitters"] = False

    # Minimum left-handed pitchers.
    minimum_left_pitchers = max(
        int(config.minimum_left_pitchers or 0),
        0,
    )

    if "TeamRole" in df.columns:
        pitcher_role_mask = (
            df["TeamRole"]
            .isin(["SP", "RP"])
        )

        throws_series = df.get(
            "Throws",
            pd.Series(
                "",
                index=df.index,
            ),
        )

        num_left_pitchers = int(
            (
                throws_series
                .apply(_is_left_pitcher_value)
                .astype(bool)
                & pitcher_role_mask
            ).sum()
        )

        if num_left_pitchers < minimum_left_pitchers:
            errors.append(
                f"Left-handed pitcher count {num_left_pitchers} is below "
                f"the requested minimum of {minimum_left_pitchers}."
            )
            checks["minimum_left_pitchers"] = False
        else:
            checks["minimum_left_pitchers"] = True
    else:
        errors.append(
            "Missing 'TeamRole' column; "
            "cannot verify left-handed pitcher minimum."
        )
        checks["minimum_left_pitchers"] = False

    # Variant limit.
    if config.variant_limit < config.roster_size:
        num_variants = int(
            (
                df["Level"]
                .astype(str)
                .str.strip()
                != "None"
            ).sum()
        )

        if num_variants > config.variant_limit:
            errors.append(
                f"Variant count {num_variants} exceeds "
                f"limit {config.variant_limit}."
            )
            checks["variant_limit"] = False
        else:
            checks["variant_limit"] = True
    else:
        checks["variant_limit"] = True

    ok = all(
        checks.values()
    )

    return {
        "ok": ok,
        "errors": errors,
        "checks": checks,
    }