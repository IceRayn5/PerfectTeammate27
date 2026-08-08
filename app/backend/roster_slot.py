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

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import pulp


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

TIER_STRENGTH: Dict[str, int] = {
    "Iron": 0,
    "Bronze": 1,
    "Silver": 2,
    "Gold": 3,
    "Diamond": 4,
    "Perfect": 5,
}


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

    # Soft premium-tier allocation targets. UI passes fractions from 0 to 1.
    pct_hitters: float = 0.50
    pct_sp: float = 0.25
    pct_rp: float = 0.25
    pct_bench: float = 0.00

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
            .fillna("None")
            .astype(str)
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


def _compute_tier_upgrade_values(
    config: SlotRosterConfig,
) -> Dict[str, int]:
    """
    Return the discretionary upgrade value for every tier.

    The lowest configured slot tier is treated as the baseline (0).
    Any tier below that baseline is also worth 0 because higher-tier slots
    may legally be filled by lower-tier cards.

    Example:
        14 Perfect / 6 Diamond / 6 Gold
        => Perfect 2, Diamond 1, Gold-or-lower 0
    """
    slot_limits = config.slot_limits()

    configured_tiers = [
        tier
        for tier in SLOT_TIERS
        if int(slot_limits.get(tier, 0)) > 0
    ]

    if not configured_tiers:
        return {
            tier: 0
            for tier in SLOT_TIERS
        }

    lowest_configured_tier = configured_tiers[-1]
    baseline_strength = TIER_STRENGTH[
        lowest_configured_tier
    ]

    return {
        tier: max(
            TIER_STRENGTH[tier] - baseline_strength,
            0,
        )
        for tier in SLOT_TIERS
    }


def _compute_role_upgrade_targets(
    config: SlotRosterConfig,
) -> tuple[Dict[str, float], int, Dict[str, int], float]:
    """
    Compute soft premium-tier targets for lineup, SP, RP, and bench.

    The selected slot structure defines the total discretionary tier value.
    Percentages divide only that premium value above the lowest configured
    slot tier. They are normalized to 100%.

    Returns:
        role_targets,
        bench_count,
        tier_upgrade_values,
        total_upgrade_budget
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
            "Roster structure impossible: negative bench count."
        )

    if config.num_starters > config.num_pitchers:
        raise ValueError(
            "Roster structure impossible: starting pitchers "
            "exceed total pitchers."
        )

    tier_upgrade_values = (
        _compute_tier_upgrade_values(config)
    )

    slot_limits = config.slot_limits()

    total_upgrade_budget = float(
        sum(
            int(slot_limits.get(tier, 0))
            * int(tier_upgrade_values.get(tier, 0))
            for tier in SLOT_TIERS
        )
    )

    pct_hitters = max(
        float(config.pct_hitters),
        0.0,
    )
    pct_sp = max(
        float(config.pct_sp),
        0.0,
    )
    pct_rp = max(
        float(config.pct_rp),
        0.0,
    )
    pct_bench = max(
        float(config.pct_bench),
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

    role_targets = {
        "hitters": (
            pct_hitters
            * total_upgrade_budget
        ),
        "SP": (
            pct_sp
            * total_upgrade_budget
        ),
        "RP": (
            pct_rp
            * total_upgrade_budget
        ),
        "bench": (
            pct_bench
            * total_upgrade_budget
        ),
    }

    return (
        role_targets,
        bench_count,
        tier_upgrade_values,
        total_upgrade_budget,
    )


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

    df = _add_listed_groups(df)

    df = _add_slot_tiers(
        df,
        config,
    )

    df = _prepare_two_way_scores(
        df,
        config.two_way_value_percent,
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
        role_targets,
        bench_count,
        tier_upgrade_values,
        total_upgrade_budget,
    ) = _compute_role_upgrade_targets(
        config
    )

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

    hitter_eligible = (
        df["HitterCredit"] > 0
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

    tier_upgrade_value = {
        i: int(
            tier_upgrade_values.get(
                slot_tier[i],
                0,
            )
        )
        for i in idx
    }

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

    # Premium-tier usage by selected role. The lowest configured slot tier
    # is worth 0; each tier above it is worth one additional upgrade step.
    upgrade_lineup = pulp.lpSum(
        tier_upgrade_value[i]
        * z[(i, position)]
        for i in idx
        for position in lineup_positions
    )

    upgrade_sp = pulp.lpSum(
        tier_upgrade_value[i]
        * sp[i]
        for i in idx
    )

    upgrade_rp = pulp.lpSum(
        tier_upgrade_value[i]
        * rp[i]
        for i in idx
    )

    upgrade_bench = pulp.lpSum(
        tier_upgrade_value[i]
        * bench[i]
        for i in idx
    )

    # Soft allocation penalties mirror the Cap builder's philosophy:
    # encourage the lineup not to fall below its target, while discouraging
    # SP / RP / Bench from consuming more than their target share.
    u_hit = pulp.LpVariable(
        "u_hit_upgrade",
        lowBound=0,
    )
    o_sp = pulp.LpVariable(
        "o_sp_upgrade",
        lowBound=0,
    )
    o_rp = pulp.LpVariable(
        "o_rp_upgrade",
        lowBound=0,
    )
    o_bench = pulp.LpVariable(
        "o_bench_upgrade",
        lowBound=0,
    )

    problem += (
        u_hit
        >= role_targets["hitters"]
        - upgrade_lineup
    )

    problem += (
        o_sp
        >= upgrade_sp
        - role_targets["SP"]
    )

    problem += (
        o_rp
        >= upgrade_rp
        - role_targets["RP"]
    )

    problem += (
        o_bench
        >= upgrade_bench
        - role_targets["bench"]
    )

    strictness_key = _normalize_strictness(
        config.strictness
    )

    strictness_value = STRICTNESS_K.get(
        strictness_key,
        STRICTNESS_K["balanced"],
    )

    # Scale each upgrade-point penalty into the same general magnitude as
    # roster score. This keeps the percentages influential without turning
    # them into hard constraints.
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

    premium_steps_per_player = (
        total_upgrade_budget
        / max(float(config.roster_size), 1.0)
    )

    score_per_upgrade = (
        avg_role_score
        / max(premium_steps_per_player, 1.0)
    )

    penalty_coeff = (
        strictness_value
        * score_per_upgrade
        * 0.35
    )

    tier_shape_penalty = (
        penalty_coeff
        * (
            u_hit
            + o_sp
            + o_rp
            + o_bench
        )
    )

    problem += (
        role_score_term
        + value_tiebreaker
        - tier_shape_penalty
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

    # Exact bench count.
    problem += (
        pulp.lpSum(
            bench[i]
            for i in idx
        )
        == bench_count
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

    status = problem.solve(solver)

    status_text = pulp.LpStatus[
        status
    ]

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

    summary = summarize_slot_roster(
        roster_df,
        config,
        role_targets=role_targets,
        tier_upgrade_values=tier_upgrade_values,
        total_upgrade_budget=total_upgrade_budget,
    )

    return roster_df, summary


# ---------------------------------------------------------------------------
# SUMMARY
# ---------------------------------------------------------------------------

def summarize_slot_roster(
    roster_df: pd.DataFrame,
    config: SlotRosterConfig,
    role_targets: Optional[Dict[str, float]] = None,
    tier_upgrade_values: Optional[Dict[str, int]] = None,
    total_upgrade_budget: Optional[float] = None,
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

    if tier_upgrade_values is None:
        tier_upgrade_values = (
            _compute_tier_upgrade_values(config)
        )

    if role_targets is None or total_upgrade_budget is None:
        (
            computed_targets,
            _bench_count,
            computed_tier_values,
            computed_total_budget,
        ) = _compute_role_upgrade_targets(
            config
        )

        if role_targets is None:
            role_targets = computed_targets

        if tier_upgrade_values is None:
            tier_upgrade_values = computed_tier_values

        if total_upgrade_budget is None:
            total_upgrade_budget = computed_total_budget

    df["TierUpgradeValue"] = (
        df["SlotTier"]
        .map(tier_upgrade_values)
        .fillna(0)
        .astype(float)
    )

    role_upgrade_actual = {
        "hitters": float(
            df.loc[
                df["TeamRole"] == "Starter",
                "TierUpgradeValue",
            ].sum()
        ),
        "SP": float(
            df.loc[
                df["TeamRole"] == "SP",
                "TierUpgradeValue",
            ].sum()
        ),
        "RP": float(
            df.loc[
                df["TeamRole"] == "RP",
                "TierUpgradeValue",
            ].sum()
        ),
        "bench": float(
            df.loc[
                df["TeamRole"] == "Bench",
                "TierUpgradeValue",
            ].sum()
        ),
    }

    actual_upgrade_total = sum(
        role_upgrade_actual.values()
    )

    if actual_upgrade_total > 0:
        role_pct_actual = {
            key: value / actual_upgrade_total
            for key, value
            in role_upgrade_actual.items()
        }
    else:
        role_pct_actual = {
            "hitters": 0.0,
            "SP": 0.0,
            "RP": 0.0,
            "bench": 0.0,
        }

    target_total = sum(
        role_targets.values()
    )

    if target_total > 0:
        role_pct_target = {
            key: value / target_total
            for key, value
            in role_targets.items()
        }
    else:
        role_pct_target = {
            "hitters": 0.25,
            "SP": 0.25,
            "RP": 0.25,
            "bench": 0.25,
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
        "role_upgrade_actual": role_upgrade_actual,
        "role_upgrade_target": role_targets,
        "role_pct_actual": role_pct_actual,
        "role_pct_target": role_pct_target,
        "tier_upgrade_values": tier_upgrade_values,
        "total_upgrade_budget": float(
            total_upgrade_budget or 0.0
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