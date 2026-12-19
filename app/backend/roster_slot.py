"""
Slot roster construction using integer linear programming (PuLP).

Key ideas:
• Maximize total roster score while respecting tier-or-lower slot limits.
• Keep this builder completely separate from Regular and Cap rosters.
• A slot at a given tier may be filled by that tier or any lower tier.
• Enforce roster structure, lineup coverage, backups, handedness,
  listed-position maximums, and variant limits.
• Allow cards with valid pitching scores to fill pitcher roles even when
  their primary/listed position is DH or another hitter position.
• Add configurable two-way hitter credit to pitcher objective scores
  without changing the pure Score_SP or Score_P columns.

Tier definitions:
• Perfect: 100+
• Diamond: 90–99
• Gold: 80–89
• Silver: 70–79
• Bronze: 60–69
• Iron: 59 and below

Dependencies:
    pip install pulp pandas
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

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


# ---------------------------------------------------------------------------
# POSITION CONSTANTS
# ---------------------------------------------------------------------------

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

LISTED_GROUPS: Tuple[str, ...] = (
    "C",
    "IF",
    "OF",
    "DH",
)

LISTED_POSITION_CODE_GROUP: Dict[int, Optional[str]] = {
    1: None,
    2: "C",
    3: "IF",
    4: "IF",
    5: "IF",
    6: "IF",
    7: "OF",
    8: "OF",
    9: "OF",
    10: "DH",
    11: None,
    12: None,
    13: None,
}

SLOT_TIERS: Tuple[str, ...] = (
    "Perfect",
    "Diamond",
    "Gold",
    "Silver",
    "Bronze",
    "Iron",
)



# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

@dataclass
class SlotRosterConfig:
    """
    Configuration for tier-or-lower Slot Roster optimization.
    """

    roster_size: int = 26

    # Slot quantities. Each tier accepts that tier or any lower tier.
    perfect_slots: int = 0
    diamond_slots: int = 0
    gold_slots: int = 0
    silver_slots: int = 0
    bronze_slots: int = 0
    iron_slots: int = 0

    # Roster structure.
    num_pitchers: int = 12
    num_starters: int = 5
    use_dh: bool = True

    # Minimum pitcher control.
    min_control: float = 0

    # Concrete tier-entitlement distribution produced by the Slot builder.
    slot_distribution: Dict[str, Dict[str, int]] = field(
        default_factory=dict
    )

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
    minimum_ls_hitters: int = 0

    # Minimum number of left-handed pitchers assigned to SP or RP.
    minimum_left_pitchers: int = 0

    # Roster overrides.
    force_include_card_ids: Tuple[str, ...] = ()
    force_exclude_card_ids: Tuple[str, ...] = ()

    # Column names.
    score_col: str = "TotalScore"
    value_col: str = "Card Value"
    is_pitcher_col: str = "IsPitcher"
    is_starter_elig_col: str = "IsStarterEligible"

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

    def slot_limits(self) -> Dict[str, int]:
        return {
            "Perfect": max(int(self.perfect_slots), 0),
            "Diamond": max(int(self.diamond_slots), 0),
            "Gold": max(int(self.gold_slots), 0),
            "Silver": max(int(self.silver_slots), 0),
            "Bronze": max(int(self.bronze_slots), 0),
            "Iron": max(int(self.iron_slots), 0),
        }

    def listed_group_limits(self) -> Dict[str, int]:
        return {
            "C": max(int(self.max_listed_catchers), 0),
            "IF": max(int(self.max_listed_infielders), 0),
            "OF": max(int(self.max_listed_outfielders), 0),
            "DH": max(int(self.max_listed_dh), 0),
        }


# ---------------------------------------------------------------------------
# BASIC NORMALIZATION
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


def _to_binary_series(
    series: pd.Series,
) -> pd.Series:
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

    result = pd.Series(
        0,
        index=series.index,
        dtype=int,
    )

    result[text.isin(true_values)] = 1
    result[text.isin(false_values)] = 0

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

        result.loc[unknown] = (
            numeric > 0
        ).astype(int)

    return result.astype(int)


def _normalize_slot_pool_df(
    pool_df: pd.DataFrame,
    config: SlotRosterConfig,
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

    for column in dict.fromkeys(numeric_cols):
        if column in df.columns:
            df[column] = _to_numeric_series(
                df[column],
                default=0.0,
            )

    binary_cols = [
        config.is_pitcher_col,
        config.is_starter_elig_col,
    ]

    binary_cols.extend(
        POSITION_FLAG_MAP.values()
    )

    for column in dict.fromkeys(binary_cols):
        if column in df.columns:
            df[column] = _to_binary_series(
                df[column]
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

    for column in text_cols:
        if column in df.columns:
            df[column] = (
                df[column]
                .fillna("")
                .astype(str)
            )

    return df


# ---------------------------------------------------------------------------
# SLOT-TIER HELPERS
# ---------------------------------------------------------------------------

def _slot_tier_from_value(
    value: Any,
) -> str:
    """
    Assign a card to exactly one Slot Roster tier.

    Perfect includes all card values of 100 or higher, including
    cards displayed as Super Cards.
    """
    try:
        card_value = float(value)
    except (TypeError, ValueError):
        card_value = 0.0

    if card_value >= 100:
        return "Perfect"

    if card_value >= 90:
        return "Diamond"

    if card_value >= 80:
        return "Gold"

    if card_value >= 70:
        return "Silver"

    if card_value >= 60:
        return "Bronze"

    return "Iron"


def _add_slot_tiers(
    df: pd.DataFrame,
    config: SlotRosterConfig,
) -> pd.DataFrame:
    out = df.copy()

    out["SlotTier"] = (
        out[config.value_col]
        .apply(_slot_tier_from_value)
    )

    return out


def _distribution_capacities(
    config: SlotRosterConfig,
) -> Dict[str, int]:
    lineup_count = len(config.lineup_positions())
    bench_count = (
        config.roster_size
        - config.num_pitchers
        - lineup_count
    )

    if bench_count < 0:
        raise ValueError(
            "Roster structure impossible: negative bench count."
        )

    if config.num_starters > config.num_pitchers:
        raise ValueError(
            "Roster structure impossible: starting pitchers "
            "exceed total pitchers."
        )

    return {
        "Lineup": lineup_count,
        "SP": int(config.num_starters),
        "RP": int(config.num_pitchers - config.num_starters),
        "Bench": bench_count,
    }


def _normalized_distribution_target(
    config: SlotRosterConfig,
) -> tuple[
    Dict[str, Dict[str, int]],
    Dict[str, int],
    Tuple[str, ...],
]:
    capacities = _distribution_capacities(config)
    slot_limits = config.slot_limits()

    active_tiers = tuple(
        tier
        for tier in SLOT_TIERS
        if int(slot_limits.get(tier, 0)) > 0
    )

    if len(active_tiers) < 2:
        raise ValueError(
            "A single-tier tournament should use the "
            "Regular Roster Builder."
        )

    raw = config.slot_distribution or {}

    target = {
        group: {
            tier: 0
            for tier in SLOT_TIERS
        }
        for group in (
            "Lineup",
            "SP",
            "RP",
            "Bench",
        )
    }

    for group in target:
        group_values = raw.get(group, {})

        for tier in active_tiers:
            try:
                value = int(group_values.get(tier, 0))
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"{group} / {tier} must be a whole number."
                ) from exc

            if value < 0:
                raise ValueError(
                    f"{group} / {tier} cannot be negative."
                )

            target[group][tier] = value

    for tier in active_tiers:
        actual = sum(target[group][tier] for group in target)
        expected = int(slot_limits[tier])

        if actual != expected:
            raise ValueError(
                f"{tier} distribution totals {actual}, "
                f"but the tournament provides {expected}."
            )

    for group, expected in capacities.items():
        actual = sum(target[group][tier] for tier in active_tiers)

        if actual != expected:
            raise ValueError(
                f"{group} distribution totals {actual}, "
                f"but the roster structure requires {expected}."
            )

    return target, capacities, active_tiers


def _validate_slot_configuration(
    config: SlotRosterConfig,
) -> None:
    if not 15 <= int(config.roster_size) <= 26:
        raise ValueError(
            "Slot roster size must be between 15 and 26."
        )

    slot_limits = config.slot_limits()
    slot_total = sum(slot_limits.values())

    if slot_total != int(config.roster_size):
        raise ValueError(
            f"Slot quantities total {slot_total}, but the roster "
            f"size is {config.roster_size}."
        )

    if config.num_pitchers < 0:
        raise ValueError(
            "Pitcher count cannot be negative."
        )

    if config.num_pitchers > config.roster_size:
        raise ValueError(
            "Pitcher count cannot exceed roster size."
        )

    if config.num_starters < 0:
        raise ValueError(
            "Starting-pitcher count cannot be negative."
        )

    if config.num_starters > config.num_pitchers:
        raise ValueError(
            "Starting pitchers cannot exceed total pitchers."
        )

    _normalized_distribution_target(config)


def _validate_slot_availability(
    df: pd.DataFrame,
    config: SlotRosterConfig,
) -> None:
    """
    Confirm that the eligible pool can satisfy tier-or-lower slots.

    Lower-tier slots cannot be filled by higher-tier cards, so availability
    is checked cumulatively from Iron upward.

    Example:
        5 Iron slots require at least 5 Iron cards.
        4 Bronze plus 5 Iron slots require at least 9 Bronze-or-lower cards.
    """
    slot_limits = config.slot_limits()

    available_counts = (
        df["SlotTier"]
        .value_counts()
        .to_dict()
    )

    tier_order_low_to_high = [
        "Iron",
        "Bronze",
        "Silver",
        "Gold",
        "Diamond",
        "Perfect",
    ]

    cumulative_required = 0
    cumulative_available = 0
    shortages = []

    for tier in tier_order_low_to_high:
        cumulative_required += int(
            slot_limits.get(tier, 0)
        )

        cumulative_available += int(
            available_counts.get(tier, 0)
        )

        if cumulative_available < cumulative_required:
            shortages.append(
                f"{tier}-or-lower slots require "
                f"{cumulative_required} eligible cards, but only "
                f"{cumulative_available} are available"
            )

    if shortages:
        raise ValueError(
            "Not enough eligible cards to fill the requested "
            "tier-or-lower slots:\n"
            + "\n".join(shortages)
        )


# ---------------------------------------------------------------------------
# HANDEDNESS HELPERS
# ---------------------------------------------------------------------------

def _normalize_bats_value(
    value: Any,
) -> str:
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


def _is_ls_hitter_value(
    value: Any,
) -> int:
    return int(
        _normalize_bats_value(value)
        in {"L", "S"}
    )


def _normalize_throws_value(
    value: Any,
) -> str:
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


def _is_left_pitcher_value(
    value: Any,
) -> int:
    return int(
        _normalize_throws_value(value) == "L"
    )


# ---------------------------------------------------------------------------
# LISTED-POSITION HELPERS
# ---------------------------------------------------------------------------

def _normalize_position_text(
    value: Any,
) -> str:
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
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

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
    out = df.copy()

    score_sp = _to_numeric_series(
        out.get(
            "Score_SP",
            pd.Series(
                0.0,
                index=out.index,
            ),
        )
    )

    score_p = _to_numeric_series(
        out.get(
            "Score_P",
            pd.Series(
                0.0,
                index=out.index,
            ),
        )
    )

    score_best = _to_numeric_series(
        out.get(
            "Score_Best",
            pd.Series(
                0.0,
                index=out.index,
            ),
        )
    )

    score_dh = _to_numeric_series(
        out.get(
            "Score_DH",
            pd.Series(
                0.0,
                index=out.index,
            ),
        )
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
# INPUT VALIDATION
# ---------------------------------------------------------------------------

def _validate_pool_columns(
    pool_df: pd.DataFrame,
    config: SlotRosterConfig,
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
        column
        for column in required
        if column not in pool_df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required pool_df columns: {missing}"
        )

    required_flags = set(
        POSITION_FLAG_MAP.values()
    )

    missing_flags = [
        column
        for column in required_flags
        if column not in pool_df.columns
    ]

    if missing_flags:
        raise ValueError(
            f"Missing position flags: {missing_flags}"
        )


# ---------------------------------------------------------------------------
# FORCE EXCLUDE HELPERS
# ---------------------------------------------------------------------------

def _card_id_key(value: Any) -> str:
    """
    Normalize Card IDs so UI string values compare reliably with
    values loaded from pandas.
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
    config: SlotRosterConfig,
) -> pd.DataFrame:
    """
    Remove exact Card IDs selected under Force Exclude.

    This is card-specific. Other versions of the same player remain
    eligible unless they are separately excluded.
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
        None,
    )

    if value is None or str(value).strip() == "":
        value = row.get(
            "Position",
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
    config: SlotRosterConfig,
) -> list[Dict[str, Any]]:
    """
    Resolve exact Force Include Card IDs against the already-filtered
    Slot candidate pool.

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

    forced: list[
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
                f"under the current filters or tournament settings."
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
# PUBLIC BUILD API
# ---------------------------------------------------------------------------

def build_slot_roster(
    pool_df: pd.DataFrame,
    config: SlotRosterConfig,
    solver: Optional[pulp.LpSolver_CMD] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Build the highest-scoring legal Slot Roster.
    """
    _validate_slot_configuration(config)
    _validate_pool_columns(pool_df, config)

    df = _normalize_slot_pool_df(
        pool_df,
        config,
    )

    # Force Exclude is applied before all Slot optimization work.
    # With no exclusions selected, original Slot behavior is preserved.
    df = _apply_force_excludes(
        df,
        config,
    )

    df = _add_listed_groups(df)

    df = _add_slot_tiers(
        df,
        config,
    )

    df = _prepare_two_way_scores(
        df,
        config.two_way_value_percent,
    )

    forced_includes = (
        _resolve_force_includes(
            df,
            config,
        )
    )

    if df.empty:
        raise ValueError(
            "No eligible players remain after filtering."
        )

    if len(df) < config.roster_size:
        raise ValueError(
            f"Not enough eligible players ({len(df)}) to fill a "
            f"{config.roster_size}-player roster."
        )

    _validate_slot_availability(
        df,
        config,
    )

    if solver is None:
        solver = pulp.PULP_CBC_CMD(
            msg=False
        )

    idx = list(df.index)

    lineup_positions = config.lineup_positions()
    backup_positions = config.backup_required_positions

    lineup_count = len(lineup_positions)

    (
        distribution_target,
        capacities,
        active_entitlement_tiers,
    ) = _normalized_distribution_target(
        config
    )

    bench_count = capacities["Bench"]

    # -------------------------------------------------------------------
    # PRECOMPUTED VALUES
    # -------------------------------------------------------------------

    score_sp_pure = df["Score_SP"]
    score_p_pure = df["Score_P"]

    control = df.get(
        "Control",
        pd.Series(
            0.0,
            index=df.index,
        ),
    )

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

    # Listed pitchers must occupy a pitching slot, even if their
    # batting score is positive.  Preserve two-way pitcher objective
    # credit and allow hitter-listed two-way cards to fill SP/RP.
    listed_positions = df.apply(_normalize_listed_position_for_force, axis=1)
    listed_pitcher = listed_positions.eq("P")
    hitter_eligible = (
        (df["HitterCredit"] > 0) & ~listed_pitcher
    ).astype(int).to_dict()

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

    level_series = (
        df["Level"]
        .astype(str)
        .str.strip()
    )

    is_variant = (
        level_series != "None"
    ).astype(int).to_dict()

    listed_group = (
        df["ListedGroup"]
        .to_dict()
    )

    slot_tier = (
        df["SlotTier"]
        .to_dict()
    )


    pos_elig: Dict[tuple, int] = {}

    for i in idx:
        for position in config.position_cols:
            flag_column = POSITION_FLAG_MAP[
                position
            ]

            pos_elig[(i, position)] = (
                int(df.at[i, flag_column])
                if flag_column in df.columns
                else 0
            )
            if listed_pitcher.at[i]:
                pos_elig[(i, position)] = 0
            elif position == "DH" and listed_positions.at[i] == "DH":
                # Scoring's legacy role flags suppress batting flags on
                # two-way cards. A listed DH may still fill its DH role.
                pos_elig[(i, position)] = int(df.at[i, "Score_DH"] > 0)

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
            score_column = POSITION_SCORE_MAP[
                position
            ]

            pos_score[(i, position)] = (
                float(df.at[i, score_column])
                if score_column in df.columns
                else 0.0
            )

    minimum_ls_hitters = max(
        int(config.minimum_ls_hitters or 0),
        0,
    )

    hitter_slots = (
        lineup_count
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
            f"left-handed pitchers is impossible because the roster "
            f"contains only {config.num_pitchers} pitcher spots."
        )

    # -------------------------------------------------------------------
    # MODEL VARIABLES
    # -------------------------------------------------------------------

    problem = pulp.LpProblem(
        "SlotRosterILP",
        pulp.LpMaximize,
    )

    x = pulp.LpVariable.dicts(
        "x",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    sp = pulp.LpVariable.dicts(
        "sp",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

    rp = pulp.LpVariable.dicts(
        "rp",
        idx,
        0,
        1,
        pulp.LpBinary,
    )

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

    bench = pulp.LpVariable.dicts(
        "bench",
        idx,
        0,
        1,
        pulp.LpBinary,
    )


    # Compact entitlement ownership variables.
    #
    # Only 4 x active-tier integer variables are needed, regardless of
    # player-pool size. These describe how many tournament entitlements of
    # each tier are owned by each roster group.
    entitlement_owned = pulp.LpVariable.dicts(
        "entitlement_owned",
        (
            (group, tier)
            for group in (
                "Lineup",
                "SP",
                "RP",
                "Bench",
            )
            for tier in active_entitlement_tiers
        ),
        lowBound=0,
        cat=pulp.LpInteger,
    )


    # Compact entitlement utilization flow.
    #
    # flow[group, entitlement_tier, actual_tier] counts how many cards of
    # actual_tier consume an entitlement_tier owned by that group.
    #
    # Only legal downward substitutions are represented:
    # actual_tier may equal entitlement_tier or be lower.
    #
    # This is an aggregate matching model, so it creates at most
    # 4 * 6 * 6 small integer variables rather than player-by-tier binaries.
    entitlement_flow = {}

    for group in (
        "Lineup",
        "SP",
        "RP",
        "Bench",
    ):
        for entitlement_tier in active_entitlement_tiers:
            entitlement_index = SLOT_TIERS.index(
                entitlement_tier
            )

            for actual_tier in SLOT_TIERS[
                entitlement_index:
            ]:
                entitlement_flow[
                    (
                        group,
                        entitlement_tier,
                        actual_tier,
                    )
                ] = pulp.LpVariable(
                    (
                        "entitlement_flow_"
                        f"{group}_"
                        f"{entitlement_tier}_"
                        f"{actual_tier}"
                    ),
                    lowBound=0,
                    cat=pulp.LpInteger,
                )

    # -------------------------------------------------------------------
    # OBJECTIVE
    # -------------------------------------------------------------------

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

    # Tiny tie-breaker toward higher-value cards when scores are equal.
    value_tiebreaker = (
        1e-5
        * pulp.lpSum(
            float(df.at[i, config.value_col])
            * x[i]
            for i in idx
        )
    )

    # Absolute deviation of entitlement OWNERSHIP from the requested grid.
    deviation_plus = {}
    deviation_minus = {}

    for group in (
        "Lineup",
        "SP",
        "RP",
        "Bench",
    ):
        for tier in active_entitlement_tiers:
            deviation_plus[(group, tier)] = pulp.LpVariable(
                f"dev_plus_{group}_{tier}",
                lowBound=0,
            )
            deviation_minus[(group, tier)] = pulp.LpVariable(
                f"dev_minus_{group}_{tier}",
                lowBound=0,
            )

            problem += (
                entitlement_owned[(group, tier)]
                - int(distribution_target[group][tier])
                == deviation_plus[(group, tier)]
                - deviation_minus[(group, tier)]
            )

    total_absolute_deviation = (
        pulp.lpSum(deviation_plus.values())
        + pulp.lpSum(deviation_minus.values())
    )

    # Moving one entitlement between groups creates one +1 and one -1.
    moved_entitlements = 0.5 * total_absolute_deviation

    strictness_key = _normalize_strictness(config.strictness)
    strictness_value = STRICTNESS_K.get(
        strictness_key,
        STRICTNESS_K["balanced"],
    )

    avg_role_score = float(
        pd.concat(
            [
                df["Score_TwoWay_SP"],
                df["Score_TwoWay_P"],
                df["HitterCredit"],
            ],
            axis=1,
        )
        .replace([float("inf"), float("-inf")], 0)
        .fillna(0)
        .to_numpy()
        .mean()
    )

    deviation_penalty_coeff = (
        strictness_value
        * max(avg_role_score, 1.0)
    )

    # Escalating tolerance for downward substitution.
    #
    # We care about two things:
    #
    # 1) Local drop distance:
    #    a one-tier exception can be legitimate; deeper drops should cost more.
    #
    # 2) Cumulative premium shortfall:
    #    a chain such as Perfect->Diamond, Diamond->Gold, Gold->Silver must not
    #    escape cheaply just because each individual step is only one tier.
    #
    # The cumulative term compares, for every premium threshold, how many
    # actual selected cards are at-or-above that threshold versus how many
    # entitlements exist at-or-above that threshold.
    #
    # Example:
    #   Missing one Perfect creates a Perfect-threshold shortfall.
    #   Missing one Perfect AND one Diamond creates shortfall at both
    #   Perfect and Diamond thresholds, so the cost escalates naturally.
    #
    # These are penalties for DEVIATION FROM ENTITLEMENT UTILIZATION, not
    # permanent values assigned to the tiers themselves.

    drop_distance_factor = {
        0: 0.00,
        1: 0.04,
        2: 0.45,
        3: 1.25,
        4: 2.75,
        5: 4.50,
    }

    local_downward_substitution_penalty = pulp.lpSum(
        (
            max(avg_role_score, 1.0)
            * drop_distance_factor[
                SLOT_TIERS.index(actual_tier)
                - SLOT_TIERS.index(entitlement_tier)
            ]
            * flow_var
        )
        for (
            group,
            entitlement_tier,
            actual_tier,
        ), flow_var in entitlement_flow.items()
    )

    # Cumulative utilization shortfalls by premium threshold.
    #
    # Threshold 0 = Perfect only
    # Threshold 1 = Perfect + Diamond
    # Threshold 2 = Perfect + Diamond + Gold
    # ...through the tier immediately above the baseline.
    #
    # The baseline itself is intentionally excluded because using the baseline
    # is ordinary roster construction, not a premium shortfall.
    baseline_tier = active_entitlement_tiers[-1]
    baseline_index = SLOT_TIERS.index(
        baseline_tier
    )

    cumulative_shortfall_vars = {}
    cumulative_shortfall_penalty_terms = []

    # Escalation by threshold depth. Higher thresholds are more important,
    # but every additional missing premium layer adds another penalty.
    threshold_factor = {
        0: 0.55,   # Perfect threshold
        1: 0.42,   # Diamond-or-better threshold
        2: 0.30,   # Gold-or-better threshold
        3: 0.22,   # Silver-or-better threshold
        4: 0.16,   # Bronze-or-better threshold
    }

    for threshold_index in range(
        baseline_index
    ):
        threshold_tiers = SLOT_TIERS[
            :threshold_index + 1
        ]

        entitlement_at_or_above = sum(
            int(
                config.slot_limits().get(
                    tier,
                    0,
                )
            )
            for tier in threshold_tiers
        )

        actual_at_or_above = pulp.lpSum(
            x[i]
            * int(
                slot_tier[i]
                in threshold_tiers
            )
            for i in idx
        )

        shortfall = pulp.LpVariable(
            f"premium_shortfall_{threshold_index}",
            lowBound=0,
        )

        problem += (
            shortfall
            >= entitlement_at_or_above
            - actual_at_or_above
        )

        cumulative_shortfall_vars[
            threshold_index
        ] = shortfall

        cumulative_shortfall_penalty_terms.append(
            (
                max(avg_role_score, 1.0)
                * threshold_factor.get(
                    threshold_index,
                    0.12,
                )
                * shortfall
            )
        )

    cumulative_premium_shortfall_penalty = pulp.lpSum(
        cumulative_shortfall_penalty_terms
    )

    downward_substitution_penalty = (
        local_downward_substitution_penalty
        + cumulative_premium_shortfall_penalty
    )

    problem += (
        role_score_term
        + value_tiebreaker
        - deviation_penalty_coeff * moved_entitlements
        - downward_substitution_penalty
    ), "TotalObjective"

    # -------------------------------------------------------------------
    # HARD CONSTRAINTS
    # -------------------------------------------------------------------

    # Exact total roster size.
    problem += (
        pulp.lpSum(
            x[i]
            for i in idx
        )
        == config.roster_size
    )

    # Tier-or-lower slot limits.
    #
    # Each tier is a maximum, not an exact quota. Cumulative upper bounds
    # enforce the OOTP rule that a slot may be filled by its own tier or any
    # lower tier.
    #
    # Example:
    #   8 Perfect slots and 18 Diamond slots means:
    #       Perfect cards <= 8
    #       Perfect + Diamond cards <= 26
    cumulative_tiers = []

    for tier in SLOT_TIERS:
        cumulative_tiers.append(tier)

        cumulative_limit = sum(
            config.slot_limits().get(
                cumulative_tier,
                0,
            )
            for cumulative_tier in cumulative_tiers
        )

        problem += (
            pulp.lpSum(
                x[i]
                * int(
                    slot_tier[i]
                    in cumulative_tiers
                )
                for i in idx
            )
            <= cumulative_limit
        )

    # Exact pitcher count.
    problem += (
        pulp.lpSum(
            sp[i] + rp[i]
            for i in idx
        )
        == config.num_pitchers
    )

    # Exact starting-pitcher count.
    problem += (
        pulp.lpSum(
            sp[i]
            for i in idx
        )
        == config.num_starters
    )

    # Exactly one starter at every active lineup position.
    for position in lineup_positions:
        problem += (
            pulp.lpSum(
                z[(i, position)]
                for i in idx
            )
            == 1
        )

    for i in idx:
        lineup_assignments = pulp.lpSum(
            z[(i, position)]
            for position in lineup_positions
        )

        # Every selected card fills exactly one optimizer role.
        problem += (
            sp[i]
            + rp[i]
            + lineup_assignments
            + bench[i]
            == x[i]
        )

        problem += (
            sp[i]
            <= starter_eligible[i]
        )

        problem += (
            rp[i]
            <= pitcher_eligible[i]
        )

        problem += (
            bench[i]
            <= hitter_eligible[i]
        )

        for position in lineup_positions:
            problem += (
                z[(i, position)]
                <= pos_elig[(i, position)]
            )

        problem += (
            lineup_assignments
            <= 1
        )

    # Force Include cards are hard constraints.
    # Forced pitchers stay in their listed pitcher role.
    # Forced hitters may start only at their listed position,
    # otherwise they may occupy a bench spot.
    for forced_item in forced_includes:
        i = forced_item[
            "index"
        ]

        role = forced_item[
            "role"
        ]

        listed_position = forced_item[
            "position"
        ]

        problem += (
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

            problem += (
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

            problem += (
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

            problem += (
                sp[i] == 0
            )

            problem += (
                rp[i] == 0
            )

            for lineup_position in lineup_positions:
                if (
                    lineup_position
                    == listed_position
                ):
                    continue

                problem += (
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

                problem += (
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
                problem += (
                    bench[i] == 1
                )

    # Exact bench count.
    problem += (
        pulp.lpSum(
            bench[i]
            for i in idx
        )
        == bench_count
    )

    # ---------------------------------------------------------------
    # COMPACT TIER-ENTITLEMENT OWNERSHIP
    # ---------------------------------------------------------------

    # Every tournament entitlement exists exactly once across the groups.
    for tier in active_entitlement_tiers:
        problem += (
            pulp.lpSum(
                entitlement_owned[(group, tier)]
                for group in (
                    "Lineup",
                    "SP",
                    "RP",
                    "Bench",
                )
            )
            == int(config.slot_limits()[tier])
        )

    # Each group owns exactly as many entitlements as it has roster spots.
    for group, capacity in capacities.items():
        problem += (
            pulp.lpSum(
                entitlement_owned[(group, tier)]
                for tier in active_entitlement_tiers
            )
            == int(capacity)
        )

    # Actual selected card tiers must be matched to the entitlements owned
    # by that group. This is the missing one-to-one utilization relationship,
    # expressed compactly in aggregate tier counts.

    group_role_expression = {
        "Lineup": {
            i: pulp.lpSum(
                z[(i, position)]
                for position in lineup_positions
            )
            for i in idx
        },
        "SP": {
            i: sp[i]
            for i in idx
        },
        "RP": {
            i: rp[i]
            for i in idx
        },
        "Bench": {
            i: bench[i]
            for i in idx
        },
    }

    # Every owned entitlement is consumed exactly once.
    for group in (
        "Lineup",
        "SP",
        "RP",
        "Bench",
    ):
        for entitlement_tier in active_entitlement_tiers:
            entitlement_index = SLOT_TIERS.index(
                entitlement_tier
            )

            problem += (
                pulp.lpSum(
                    entitlement_flow[
                        (
                            group,
                            entitlement_tier,
                            actual_tier,
                        )
                    ]
                    for actual_tier in SLOT_TIERS[
                        entitlement_index:
                    ]
                )
                == entitlement_owned[
                    (group, entitlement_tier)
                ]
            )

    # Every actual selected card is matched to exactly one legal entitlement
    # in its own roster group.
    for group in (
        "Lineup",
        "SP",
        "RP",
        "Bench",
    ):
        for actual_tier in SLOT_TIERS:
            actual_selected_count = pulp.lpSum(
                group_role_expression[group][i]
                * int(
                    slot_tier[i] == actual_tier
                )
                for i in idx
            )

            legal_flow_terms = []

            actual_index = SLOT_TIERS.index(
                actual_tier
            )

            for entitlement_tier in (
                active_entitlement_tiers
            ):
                entitlement_index = (
                    SLOT_TIERS.index(
                        entitlement_tier
                    )
                )

                if entitlement_index <= actual_index:
                    flow_key = (
                        group,
                        entitlement_tier,
                        actual_tier,
                    )

                    if flow_key in entitlement_flow:
                        legal_flow_terms.append(
                            entitlement_flow[
                                flow_key
                            ]
                        )

            problem += (
                pulp.lpSum(
                    legal_flow_terms
                )
                == actual_selected_count
            )

    # Backup coverage.
    for position in backup_positions:
        problem += (
            pulp.lpSum(
                x[i]
                * pos_elig[(i, position)]
                for i in idx
            )
            >= 2
        )

    # Listed-position maximums.
    for group, limit in (
        config.listed_group_limits().items()
    ):
        problem += (
            pulp.lpSum(
                x[i]
                * int(
                    listed_group[i] == group
                )
                for i in idx
            )
            <= limit
        )

    # Minimum left-handed or switch hitters.
    if minimum_ls_hitters > 0:
        problem += (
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
    if minimum_left_pitchers > 0:
        problem += (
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
        problem += (
            pulp.lpSum(
                x[i] * is_variant[i]
                for i in idx
            )
            <= max(
                int(config.variant_limit),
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

        for player_key, rows in player_groups.items():
            if player_key == "|":
                continue

            if len(rows) > 1:
                problem += (
                    pulp.lpSum(
                        x[i]
                        for i in rows
                    )
                    <= 1
                )

    # -------------------------------------------------------------------
    # SOLVE
    # -------------------------------------------------------------------

    exact_distribution_constraint_names = []

    if strictness_key == "very_strict":
        for group in (
            "Lineup",
            "SP",
            "RP",
            "Bench",
        ):
            for tier in active_entitlement_tiers:
                name = f"ExactDistribution_{group}_{tier}"

                problem += (
                    entitlement_owned[(group, tier)]
                    == int(distribution_target[group][tier])
                ), name

                exact_distribution_constraint_names.append(name)

    status = problem.solve(solver)
    status_text = pulp.LpStatus[status]

    if strictness_key == "very_strict" and status_text != "Optimal":
        for name in exact_distribution_constraint_names:
            problem.constraints.pop(name, None)

        problem.setObjective(-total_absolute_deviation)

        deviation_status = problem.solve(solver)
        deviation_status_text = pulp.LpStatus[deviation_status]

        if deviation_status_text != "Optimal":
            raise RuntimeError(
                "Slot roster optimization failed. "
                f"Status: {deviation_status_text}. "
                "The requested tier-or-lower slots and roster rules may be "
                "incompatible with the eligible player pool."
            )

        minimum_deviation = float(
            pulp.value(total_absolute_deviation) or 0.0
        )

        problem += (
            total_absolute_deviation
            <= minimum_deviation + 1e-6
        ), "MinimumNecessaryDistributionDeviation"

        problem.setObjective(
            role_score_term
            + value_tiebreaker
            - downward_substitution_penalty
        )

        status = problem.solve(solver)
        status_text = pulp.LpStatus[status]

    if status_text != "Optimal":
        raise RuntimeError(
            "Slot roster optimization failed. "
            f"Status: {status_text}. "
            "The requested tier-or-lower slots and roster rules may be "
            "incompatible with the eligible player pool."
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
    lineup_positions_selected = []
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

        team_roles.append(team_role)
        lineup_positions_selected.append(
            lineup_position
        )
        selected_as_pitcher_values.append(
            selected_as_pitcher
        )

    roster_df["TeamRole"] = team_roles

    roster_df["LineupPos"] = (
        lineup_positions_selected
    )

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

    entitlement_actual = {
        group: {
            tier: int(
                round(
                    float(
                        pulp.value(
                            entitlement_owned[(group, tier)]
                        )
                        or 0.0
                    )
                )
            )
            for tier in active_entitlement_tiers
        }
        for group in (
            "Lineup",
            "SP",
            "RP",
            "Bench",
        )
    }

    drop_usage = {
        0: 0,
        1: 0,
        2: 0,
        3: 0,
        4: 0,
        5: 0,
    }

    for (
        group,
        entitlement_tier,
        actual_tier,
    ), flow_var in entitlement_flow.items():
        amount = int(
            round(
                float(
                    pulp.value(flow_var)
                    or 0.0
                )
            )
        )

        distance = (
            SLOT_TIERS.index(actual_tier)
            - SLOT_TIERS.index(entitlement_tier)
        )

        drop_usage[distance] += amount

    premium_shortfall_usage = {
        threshold_index: int(
            round(
                float(
                    pulp.value(shortfall_var)
                    or 0.0
                )
            )
        )
        for threshold_index, shortfall_var
        in cumulative_shortfall_vars.items()
    }

    validation = validate_slot_roster(roster_df, config)
    if not validation["ok"]:
        raise RuntimeError("Invalid slot roster: " + "; ".join(validation["errors"]))

    summary = summarize_slot_roster(
        roster_df,
        config,
        distribution_target=distribution_target,
        entitlement_actual=entitlement_actual,
        moved_entitlements=float(
            (pulp.value(total_absolute_deviation) or 0.0)
            / 2.0
        ),
        drop_usage=drop_usage,
        premium_shortfall_usage=premium_shortfall_usage,
    )

    summary["solver_status"] = status_text
    summary["solution_status"] = pulp.LpSolution.get(problem.sol_status, "Unknown")
    summary["objective_value"] = float(pulp.value(problem.objective))
    return roster_df, summary


# ---------------------------------------------------------------------------
# SUMMARY
# ---------------------------------------------------------------------------

def summarize_slot_roster(
    roster_df: pd.DataFrame,
    config: SlotRosterConfig,
    distribution_target: Optional[
        Dict[str, Dict[str, int]]
    ] = None,
    entitlement_actual: Optional[
        Dict[str, Dict[str, int]]
    ] = None,
    moved_entitlements: float = 0.0,
    drop_usage: Optional[Dict[int, int]] = None,
    premium_shortfall_usage: Optional[
        Dict[int, int]
    ] = None,
) -> Dict[str, Any]:
    df = _normalize_slot_pool_df(
        roster_df,
        config,
    )

    if "ListedGroup" not in df.columns:
        df = _add_listed_groups(df)

    if "SlotTier" not in df.columns:
        df = _add_slot_tiers(
            df,
            config,
        )

    total_score = float(
        df[config.score_col].sum()
    )

    total_value = float(
        df[config.value_col].sum()
    )

    slot_counts = {
        tier: int(
            (
                df["SlotTier"] == tier
            ).sum()
        )
        for tier in SLOT_TIERS
    }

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

        num_bench = int(
            (
                df["TeamRole"] == "Bench"
            ).sum()
        )
    else:
        num_pitchers = 0
        num_sp = 0
        num_rp = 0
        num_hit_starters = 0
        num_bench = 0

    num_variants = int(
        (
            df["Level"]
            .astype(str)
            .str.strip()
            != "None"
        ).sum()
    )

    hitter_role_mask = (
        df["TeamRole"]
        .isin(["Starter", "Bench"])
        if "TeamRole" in df.columns
        else pd.Series(
            False,
            index=df.index,
        )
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

    bats_series = df.get(
        "Bats",
        pd.Series(
            "",
            index=df.index,
        ),
    )

    throws_series = df.get(
        "Throws",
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

    if distribution_target is None:
        (
            distribution_target,
            _capacities,
            active_tiers,
        ) = _normalized_distribution_target(config)
    else:
        active_tiers = tuple(
            tier
            for tier in SLOT_TIERS
            if int(config.slot_limits().get(tier, 0)) > 0
        )

    if entitlement_actual is None:
        entitlement_actual = {
            group: {
                tier: int(distribution_target[group].get(tier, 0))
                for tier in active_tiers
            }
            for group in (
                "Lineup",
                "SP",
                "RP",
                "Bench",
            )
        }

    return {
        "total_score": total_score,
        "total_value": total_value,
        "num_players": len(df),
        "roster_size": config.roster_size,
        "num_pitchers": num_pitchers,
        "num_SP": num_sp,
        "num_RP": num_rp,
        "num_hit_starters": num_hit_starters,
        "num_bench": num_bench,
        "num_variants": num_variants,
        "variant_limit": config.variant_limit,
        "slot_counts": slot_counts,
        "slot_limits": config.slot_limits(),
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
        "distribution_target": distribution_target,
        "entitlement_actual": entitlement_actual,
        "moved_entitlements": float(moved_entitlements),
        "drop_usage": dict(
            drop_usage or {}
        ),
        "premium_shortfall_usage": dict(
            premium_shortfall_usage or {}
        ),
        "strictness": config.strictness,
    }


# ---------------------------------------------------------------------------
# FINAL ROSTER VALIDATION
# ---------------------------------------------------------------------------

def validate_slot_roster(
    roster_df: pd.DataFrame,
    config: SlotRosterConfig,
) -> Dict[str, Any]:
    df = _normalize_slot_pool_df(
        roster_df,
        config,
    )

    if "ListedGroup" not in df.columns:
        df = _add_listed_groups(df)

    if "SlotTier" not in df.columns:
        df = _add_slot_tiers(
            df,
            config,
        )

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

    if len(df) != config.roster_size:
        errors.append(
            f"Roster size {len(df)} does not equal "
            f"{config.roster_size}."
        )
        checks["roster_size"] = False
    else:
        checks["roster_size"] = True

    slot_counts = {
        tier: int(
            (
                df["SlotTier"] == tier
            ).sum()
        )
        for tier in SLOT_TIERS
    }

    slots_ok = True
    cumulative_tiers = []

    for tier in SLOT_TIERS:
        cumulative_tiers.append(tier)

        selected_at_or_above = sum(
            slot_counts.get(
                selected_tier,
                0,
            )
            for selected_tier in cumulative_tiers
        )

        allowed_at_or_above = sum(
            config.slot_limits().get(
                allowed_tier,
                0,
            )
            for allowed_tier in cumulative_tiers
        )

        if selected_at_or_above > allowed_at_or_above:
            errors.append(
                f"{tier}-or-higher card count "
                f"{selected_at_or_above} exceeds the allowed "
                f"{allowed_at_or_above}."
            )
            slots_ok = False

    checks["slot_counts"] = slots_ok

    if "TeamRole" in df.columns:
        pitcher_count = int(
            df["TeamRole"]
            .isin(["SP", "RP"])
            .sum()
        )

        checks["pitcher_count"] = (
            pitcher_count
            == config.num_pitchers
        )

        if not checks["pitcher_count"]:
            errors.append(
                f"Pitcher count {pitcher_count} does not equal "
                f"{config.num_pitchers}."
            )

        starter_count = int(
            (
                df["TeamRole"] == "SP"
            ).sum()
        )

        checks["sp_count"] = (
            starter_count
            == config.num_starters
        )

        if not checks["sp_count"]:
            errors.append(
                f"Starting-pitcher count {starter_count} does not "
                f"equal {config.num_starters}."
            )
    else:
        checks["pitcher_count"] = False
        checks["sp_count"] = False
        errors.append(
            "Missing TeamRole column."
        )

    if "LineupPos" in df.columns:
        lineup_counts = (
            df["LineupPos"]
            .value_counts(dropna=True)
            .to_dict()
        )

        lineup_ok = True

        for position in config.lineup_positions():
            count = lineup_counts.get(
                position,
                0,
            )

            if count != 1:
                errors.append(
                    f"Lineup position {position} has {count} "
                    "assigned starters."
                )
                lineup_ok = False

        checks["lineup_filled"] = lineup_ok
    else:
        checks["lineup_filled"] = False
        errors.append(
            "Missing LineupPos column."
        )

    backups_ok = True

    for position in config.backup_required_positions:
        flag_column = POSITION_FLAG_MAP[
            position
        ]

        eligible_count = int(
            (
                df[flag_column] > 0
            ).sum()
        )

        if eligible_count < 2:
            errors.append(
                f"Position {position} has only "
                f"{eligible_count} playable cards."
            )
            backups_ok = False

    checks["backups"] = backups_ok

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
                f"Listed group {group} has {count} cards; "
                f"maximum is {limit}."
            )
            listed_limits_ok = False

    checks["listed_group_limits"] = (
        listed_limits_ok
    )

    minimum_ls_hitters = max(
        int(config.minimum_ls_hitters or 0),
        0,
    )

    hitter_role_mask = (
        df["TeamRole"]
        .isin(["Starter", "Bench"])
        if "TeamRole" in df.columns
        else pd.Series(
            False,
            index=df.index,
        )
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

    checks["minimum_ls_hitters"] = (
        num_ls_hitters
        >= minimum_ls_hitters
    )

    if not checks["minimum_ls_hitters"]:
        errors.append(
            f"L/S hitter count {num_ls_hitters} is below "
            f"{minimum_ls_hitters}."
        )

    minimum_left_pitchers = max(
        int(config.minimum_left_pitchers or 0),
        0,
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

    checks["minimum_left_pitchers"] = (
        num_left_pitchers
        >= minimum_left_pitchers
    )

    if not checks["minimum_left_pitchers"]:
        errors.append(
            f"Left-handed pitcher count {num_left_pitchers} "
            f"is below {minimum_left_pitchers}."
        )

    num_variants = int(
        (
            df["Level"]
            .astype(str)
            .str.strip()
            != "None"
        ).sum()
    )

    checks["variant_limit"] = (
        num_variants
        <= max(
            int(config.variant_limit),
            0,
        )
    )

    if not checks["variant_limit"]:
        errors.append(
            f"Variant count {num_variants} exceeds "
            f"{config.variant_limit}."
        )

    return {
        "ok": all(checks.values()),
        "errors": errors,
        "checks": checks,
    }