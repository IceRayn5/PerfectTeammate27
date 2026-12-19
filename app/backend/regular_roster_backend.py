from typing import Dict, Any
import pandas as pd

from app.backend.roster_regular import build_regular_roster
from app.backend.card_value_limits import (
    parse_card_value_limits, numeric_card_value_mask,
    validate_forced_card_values, validate_roster_card_values,
)
from app.backend.roster_utils import (
    get_player_name,
    get_all_alternates,
    POSITION_COLS,
)

# ============================================================
# CARD LEVELS / TYPES / LABEL MAPS
# ============================================================

CARD_LEVEL_RANGES = {
    "(A) Super Card":   (101, 9999),
    "(B) Perfect":      (100, 100),
    "(C) High Diamond": (95, 99),
    "(D) Low Diamond":  (90, 94),
    "(E) High Gold":    (85, 89),
    "(F) Low Gold":     (80, 84),
    "(G) High Silver":  (75, 79),
    "(H) Low Silver":   (70, 74),
    "(I) High Bronze":  (65, 69),
    "(J) Low Bronze":   (60, 64),
    "(K) High Iron":    (50, 59),
    "(L) Low Iron":     (0, 49),
}

CARD_TYPE_MAP = {
    "(A) MLB Live Card":       1,
    "(B) Negro League Star":   2,
    "(C) Rookie Sensation":    3,
    "(D) All-Time Legend":     4,
    "(E) Historical All-Star": 5,
    "(F) Future Legend":       6,
    "(G) Snapshot":            7,
    "(H) Unsung Heroes":       8,
    "(I) Hardware Heroes":     9,
    "(J) Veteran Presence":    10,
}

# Keep all three roster screens and the backend on the same labels.
# Legacy saved Cap/Slot filters used a different display name for code 10.
LEGACY_CARD_TYPE_LABELS = {"(J) Special Edition": "(J) Veteran Presence"}
DEFAULT_START_YEAR = 1871
DEFAULT_END_YEAR = 2026

PITCHER_ROLE_LABELS = {
    11: "(A) Starting Pitcher",
    12: "(B) Relief Pitcher",
    13: "(C) Closer",
}

POSITION_LABELS = {
    "C":  "(D) Catcher",
    "1B": "(E) First Base",
    "2B": "(F) Second Base",
    "3B": "(G) Third Base",
    "SS": "(H) Shortstop",
    "LF": "(I) Left Field",
    "CF": "(J) Center Field",
    "RF": "(K) Right Field",
    "DH": "(L) Designated Hitter",
}

ELIGIBLE_POSITION_COLUMNS = {
    "Score_C":  "C",
    "Score_1B": "1B",
    "Score_2B": "2B",
    "Score_3B": "3B",
    "Score_SS": "SS",
    "Score_LF": "LF",
    "Score_CF": "CF",
    "Score_RF": "RF",
}


# ============================================================
# SORT HELPER
# ============================================================

def _prefix_sort_key(label: str) -> str:
    """
    Turn "(A) Starting Pitcher" -> "A" for sorting.
    Anything not in the "(X)" pattern sorts at the end.
    """
    if not isinstance(label, str):
        return "Z"

    if label.startswith("(") and ")" in label:
        return label[1]

    return "Z"


# ============================================================
# FILTER SECTION
# ============================================================

def apply_ui_filters(
    scored_df: pd.DataFrame,
    filter_cfg: Dict[str, Any],
    force_include_card_ids=(),
) -> pd.DataFrame:
    minimum, maximum = parse_card_value_limits(filter_cfg)
    numeric_active = minimum is not None or maximum is not None
    validate_forced_card_values(
        scored_df, force_include_card_ids, minimum, maximum
    )
    df = scored_df.copy()

    owned_only = filter_cfg.get("owned_only", True)
    selected_levels = filter_cfg.get("card_levels", [])
    selected_types = filter_cfg.get("card_types", [])
    start_year = filter_cfg.get("start_year", DEFAULT_START_YEAR)
    end_year = filter_cfg.get("end_year", DEFAULT_END_YEAR)

    # --------------------------------------------------------
    # OWNED FILTER
    # owned is quantity owned, so owned-only means owned > 0.
    # --------------------------------------------------------
    owned_col = None

    if "Owned" in df.columns:
        owned_col = "Owned"
    elif "owned" in df.columns:
        owned_col = "owned"

    if owned_only and owned_col:
        owned_numeric = pd.to_numeric(
            df[owned_col],
            errors="coerce",
        ).fillna(0)

        df = df[owned_numeric > 0]

    # --------------------------------------------------------
    # LEVEL FILTER
    # --------------------------------------------------------
    if numeric_active:
        df = df.loc[numeric_card_value_mask(df, minimum, maximum)]
    elif selected_levels:
        cv_col = None

        if "Card Value" in df.columns:
            cv_col = "Card Value"
        elif "CardValue" in df.columns:
            cv_col = "CardValue"

        if cv_col is not None:
            cv_numeric = pd.to_numeric(
                df[cv_col],
                errors="coerce",
            ).fillna(-1)

            mask = pd.Series(False, index=df.index)

            for level in selected_levels:
                if level in CARD_LEVEL_RANGES:
                    lo, hi = CARD_LEVEL_RANGES[level]
                    mask = mask | cv_numeric.between(lo, hi)

            df = df[mask]

    # --------------------------------------------------------
    # CARD TYPE FILTER
    # --------------------------------------------------------
    if selected_types and "Card Type" in df.columns:
        canonical_types = [
            LEGACY_CARD_TYPE_LABELS.get(card_type, card_type)
            for card_type in selected_types
        ]
        allowed = [
            CARD_TYPE_MAP[card_type]
            for card_type in canonical_types
            if card_type in CARD_TYPE_MAP
        ]

        card_type_numeric = pd.to_numeric(
            df["Card Type"],
            errors="coerce",
        )

        df = df[card_type_numeric.isin(allowed)]

    # --------------------------------------------------------
    # YEAR RANGE FILTER
    # --------------------------------------------------------
    if "Year" in df.columns:
        year_numeric = pd.to_numeric(
            df["Year"],
            errors="coerce",
        )

        df = df[
            (year_numeric >= start_year)
            & (year_numeric <= end_year)
        ]

    # --------------------------------------------------------
    # MIN CONTROL FILTER
    # --------------------------------------------------------
    min_control = filter_cfg.get(
        "min_pitcher_control",
        0,
    )

    if "Control" in df.columns and min_control:
        control_numeric = pd.to_numeric(
            df["Control"],
            errors="coerce",
        ).fillna(0)

        df = df[control_numeric >= min_control]

    return df


def count_matching_players(
    scored_df: pd.DataFrame,
    filter_cfg: Dict[str, Any],
) -> int:
    return len(
        apply_ui_filters(
            scored_df,
            filter_cfg,
        )
    )


# ============================================================
# FIELD FORMATTERS
# ============================================================

def _normalize_position_value(raw_pos) -> str:
    """
    Map numeric Position codes to logical positions.

    1  -> P
    2  -> C
    3  -> 1B
    4  -> 2B
    5  -> 3B
    6  -> SS
    7  -> LF
    8  -> CF
    9  -> RF
    10 -> DH
    """
    pos_str = str(raw_pos).strip()

    if pos_str.endswith(".0"):
        pos_str = pos_str[:-2]

    if pos_str.isdigit():
        mapping = {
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
        }

        return mapping.get(
            int(pos_str),
            pos_str,
        )

    return pos_str


def make_position_label(row: pd.Series) -> str:
    pos = _normalize_position_value(
        row.get("Position", "")
    )

    role = row.get("Pitcher Role", 0)

    if pos == "P":
        try:
            role_number = int(role)
        except (TypeError, ValueError):
            role_number = 11

        return PITCHER_ROLE_LABELS.get(
            role_number,
            "(A) Starting Pitcher",
        )

    return POSITION_LABELS.get(pos, pos)


def make_bats_display(code) -> str:
    try:
        return {
            1: "R",
            2: "L",
            3: "S",
        }[int(float(code))]
    except (TypeError, ValueError, KeyError):
        return ""


def make_throws_display(code) -> str:
    try:
        return {
            1: "R",
            2: "L",
        }[int(float(code))]
    except (TypeError, ValueError, KeyError):
        return ""


def make_eligible_positions(row: pd.Series) -> str:
    eligible = []

    for col, label in ELIGIBLE_POSITION_COLUMNS.items():
        try:
            if float(row.get(col, 0)) > 0:
                eligible.append(label)
        except (TypeError, ValueError):
            continue

    return ", ".join(eligible)


# ============================================================
# COLUMN NORMALIZATION
# ============================================================

def _ensure_standard_columns(
    df: pd.DataFrame,
) -> pd.DataFrame:
    out = df.copy()

    # Names
    out["LastName"] = out.get(
        "LastName",
        out.get("Last Name", ""),
    )

    out["FirstName"] = out.get(
        "FirstName",
        out.get("First Name", ""),
    )

    # Card value
    out["CardValue"] = out.get(
        "CardValue",
        out.get("Card Value", 0),
    )

    out["CardValue"] = pd.to_numeric(
        out["CardValue"],
        errors="coerce",
    ).fillna(0)

    # Starting lineup
    if "StartingLineup" not in out.columns:
        out["StartingLineup"] = ""
    else:
        out["StartingLineup"] = (
            out["StartingLineup"]
            .fillna("")
        )

    # Bats and throws
    out["Bats"] = out.get("Bats", "")
    out["Throws"] = out.get("Throws", "")

    # PlayerName needed for alternates
    if "PlayerName" not in out.columns:
        out["PlayerName"] = out.apply(
            get_player_name,
            axis=1,
        )

    return out


# ============================================================
# STARTING LINEUP FLAGGING
# ============================================================

def _add_starting_flags(
    roster_df: pd.DataFrame,
    roster_cfg: Dict[str, Any],
) -> pd.DataFrame:
    """
    Preserve lineup assignments made by the roster builder.

    The builder already decides hitter positions.
    This function only adds SP labels for display.
    """
    df = roster_df.copy()

    if "StartingLineup" not in df.columns:
        df["StartingLineup"] = ""
    else:
        df["StartingLineup"] = (
            df["StartingLineup"]
            .fillna("")
        )

    min_sp = roster_cfg.get(
        "min_starting_pitchers",
        5,
    )

    sp_score_col = (
        "Score_TwoWay_SP"
        if "Score_TwoWay_SP" in df.columns
        else "Score_SP"
    )

    if sp_score_col not in df.columns:
        return df

    score_sp = pd.to_numeric(
        df[sp_score_col],
        errors="coerce",
    ).fillna(0)

    sp_candidates = df[score_sp > 0].copy()

    if sp_candidates.empty:
        return df

    # Forced SPs stay SP regardless of score.
    forced_sp_indices = []

    if "ForceIncluded" in sp_candidates.columns:
        forced_mask = (
            sp_candidates["ForceIncluded"]
            .fillna(False)
            .astype(bool)
        )

        if "PitcherSelectionRole" in sp_candidates.columns:
            forced_mask = (
                forced_mask
                & (
                    sp_candidates["PitcherSelectionRole"]
                    == "SP"
                )
            )

        forced_sp_indices = (
            sp_candidates[forced_mask]
            .index
            .tolist()
        )

    sp_candidates["_SortScore_SP"] = (
        score_sp.loc[sp_candidates.index]
    )

    remaining_candidates = sp_candidates.drop(
        index=forced_sp_indices,
        errors="ignore",
    ).sort_values(
        "_SortScore_SP",
        ascending=False,
    )

    num_more_needed = max(
        min_sp - len(forced_sp_indices),
        0,
    )

    starter_indices = (
        forced_sp_indices
        + remaining_candidates
        .head(num_more_needed)
        .index
        .tolist()
    )

    df.loc[
        df["StartingLineup"] == "SP",
        "StartingLineup",
    ] = ""

    if starter_indices:
        df.loc[
            starter_indices,
            "StartingLineup",
        ] = "SP"

    return df


# ============================================================
# BUILD + FORMAT ROSTER
# ============================================================

def build_and_format_regular_roster(
    scored_df,
    filter_cfg,
    roster_cfg,
):
    # 1. Filtering
    filtered = apply_ui_filters(
        scored_df,
        filter_cfg,
        force_include_card_ids=roster_cfg.get("force_include_card_ids", []),
    )

    if filtered.empty:
        return pd.DataFrame(), pd.DataFrame()

    filtered = _ensure_standard_columns(filtered)

    # 2. Build the roster
    roster_raw = build_regular_roster(
        df=filtered,
        total_pitchers=roster_cfg.get(
            "num_pitchers",
            12,
        ),
        min_starters=roster_cfg.get(
            "min_starting_pitchers",
            5,
        ),
        min_control=roster_cfg.get(
            "min_pitcher_control",
            0,
        ),
        use_dh=roster_cfg.get(
            "dh",
            True,
        ),
        variant_limit=roster_cfg.get(
            "variant_limit",
            26,
        ),
        max_listed_catchers=roster_cfg.get(
            "max_listed_catchers",
            2,
        ),
        max_listed_infielders=roster_cfg.get(
            "max_listed_infielders",
            7,
        ),
        max_listed_outfielders=roster_cfg.get(
            "max_listed_outfielders",
            5,
        ),
        max_listed_dh=roster_cfg.get(
            "max_listed_dh",
            1,
        ),
        two_way_value_percent=roster_cfg.get(
            "two_way_value_percent",
            0,
        ),
        minimum_ls_hitters=roster_cfg.get(
            "minimum_ls_hitters",
            0,
        ),
        minimum_left_pitchers=roster_cfg.get(
            "minimum_left_pitchers",
            0,
        ),
        force_include_card_ids=roster_cfg.get(
            "force_include_card_ids",
            [],
        ),
        force_exclude_card_ids=roster_cfg.get(
            "force_exclude_card_ids",
            [],
        ),
    )

    validate_roster_card_values(roster_raw, filter_cfg)

    # 3. Starting lineup flags
    roster_with_flags = _add_starting_flags(
        roster_raw,
        roster_cfg,
    )

    # 4. Alternates
    alts = get_all_alternates(
        df=filtered,
        roster_df=roster_with_flags,
        min_control=roster_cfg.get(
            "min_pitcher_control",
            0,
        ),
        use_dh=roster_cfg.get(
            "dh",
            True,
        ),
        num_alts=3,
    )

    alt_frames = [
        df_group
        for category in alts.values()
        for df_group in category.values()
        if (
            df_group is not None
            and not df_group.empty
        )
    ]

    alternates_raw = (
        pd.concat(
            alt_frames,
            ignore_index=True,
        )
        if alt_frames
        else pd.DataFrame()
    )

    # Dedupe alternates
    if not alternates_raw.empty:
        if "Card ID" in alternates_raw.columns:
            alternates_raw = (
                alternates_raw
                .drop_duplicates("Card ID")
            )
        else:
            alternates_raw = (
                alternates_raw
                .drop_duplicates("PlayerName")
            )

    # 5. Format for UI
    roster_out = format_for_ui(
        roster_with_flags,
        include_starting=True,
    )

    alternates_out = format_for_ui(
        alternates_raw,
        include_starting=False,
    )

    return roster_out, alternates_out


# ============================================================
# FORMAT FOR UI
# ============================================================

def format_for_ui(
    df: pd.DataFrame,
    include_starting=True,
) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    out = _ensure_standard_columns(df)

    out["PositionLabel"] = out.apply(
        make_position_label,
        axis=1,
    )

    out["BatsDisplay"] = out["Bats"].apply(
        make_bats_display
    )

    out["ThrowsDisplay"] = out["Throws"].apply(
        make_throws_display
    )

    out["EligiblePositions"] = out.apply(
        make_eligible_positions,
        axis=1,
    )

    if not include_starting:
        out["StartingLineup"] = ""
    else:
        out["StartingLineup"] = (
            out["StartingLineup"]
            .fillna("")
        )

    out["CardValue"] = pd.to_numeric(
        out["CardValue"],
        errors="coerce",
    ).fillna(0).astype(int)

    out = out.sort_values(
        by=[
            "PositionLabel",
            "CardValue",
            "LastName",
        ],
        ascending=[
            True,
            False,
            True,
        ],
        key=lambda col: (
            col.apply(_prefix_sort_key)
            if col.name == "PositionLabel"
            else col
        ),
    ).reset_index(drop=True)

    cols = [
        "PositionLabel",
        "LastName",
        "FirstName",
        "CardValue",
        "Level",
        "BatsDisplay",
        "ThrowsDisplay",
        "EligiblePositions",
        "StartingLineup",
    ]

    for col in cols:
        if col not in out.columns:
            out[col] = ""

    return out[cols].copy()