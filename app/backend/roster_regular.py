import pandas as pd
from app.backend.variant_entries import normalize_variant_level
from typing import Set, List, Optional, Any

from app.backend.roster_utils import (
    get_player_name,
    prepare_two_way_scores,
    build_listed_group_limits,
    count_listed_groups,
    normalize_listed_position,
    select_starting_pitchers,
    select_additional_pitchers,
    select_starting_lineup,
    positions_needing_backup,
    select_backups,
    ensure_minimum_ls_hitters,
    ensure_minimum_left_pitchers,
)

TOTAL_ROSTER_SIZE = 26


# ============================================================
# OVERRIDE HELPERS
# ============================================================

def _card_id_key(value: Any) -> str:
    """
    Normalize a Card ID for reliable comparisons between UI strings
    and numeric values loaded from pandas / Excel.
    """
    if value is None:
        return ""

    text = str(value).strip()

    if text.endswith(".0"):
        possible_int = text[:-2]
        if possible_int.lstrip("-").isdigit():
            return possible_int

    return text


def _is_variant_row(row: pd.Series) -> bool:
    """
    Match the existing variant rule used by roster_utils:
    a card is a variant when Level is not blank / None.
    """
    return normalize_variant_level(row.get("Level", "None")) != "None"


def _normalize_pitcher_role(value: Any) -> str:
    """
    Convert OOTP pitcher-role values to the roster role used internally.

    11 -> SP
    12 -> RP
    13 -> RP (closer counts as bullpen)
    """
    if value is None:
        return "SP"

    text = str(value).strip()

    if text.endswith(".0"):
        text = text[:-2]

    try:
        role_number = int(text)
    except (TypeError, ValueError):
        role_number = 11

    if role_number == 11:
        return "SP"

    if role_number in {12, 13}:
        return "RP"

    return "SP"


def _find_card_row(
    df: pd.DataFrame,
    requested_card_id: Any,
) -> Optional[pd.Series]:
    """
    Find one card in df using a normalized Card ID comparison.
    """
    requested_key = _card_id_key(
        requested_card_id
    )

    if not requested_key:
        return None

    if "Card ID" not in df.columns:
        return None

    keys = df["Card ID"].apply(
        _card_id_key
    )

    matches = df[
        keys == requested_key
    ]

    if matches.empty:
        return None

    return matches.iloc[0].copy()


def _validate_forced_listed_limits(
    forced_df: pd.DataFrame,
    listed_group_limits,
) -> None:
    """
    Confirm the forced hitter cards do not themselves exceed any listed
    position maximum.
    """
    if forced_df is None or forced_df.empty:
        return

    counts = count_listed_groups(
        forced_df
    )

    labels = {
        "C": "catchers",
        "IF": "infielders",
        "OF": "outfielders",
        "DH": "designated hitters",
    }

    for group, limit in listed_group_limits.items():
        current = counts.get(
            group,
            0,
        )

        if current > limit:
            raise ValueError(
                f"Force Include selects {current} listed "
                f"{labels.get(group, group)} but the current "
                f"maximum is {limit}."
            )


def _prepare_forced_cards(
    df: pd.DataFrame,
    force_include_card_ids: List[Any],
    total_pitchers: int,
    use_dh: bool,
    variant_limit: int,
    listed_group_limits,
) -> pd.DataFrame:
    """
    Validate and prepare Force Include cards.

    Forced cards always use their listed / primary position.

    Pitchers:
      listed SP -> SP
      listed RP/CL -> RP

    Hitters:
      listed hitter position remains authoritative for roster grouping.
      Forced hitters are rostered as hitters and may later be used as
      starters or bench players by the normal roster process.

    Every forced row receives ForceIncluded=True so later repair passes
    can protect it.
    """
    include_ids = [
        card_id
        for card_id in (
            force_include_card_ids
            or []
        )
        if _card_id_key(card_id)
    ]

    if not include_ids:
        return pd.DataFrame()

    normalized_ids = [
        _card_id_key(card_id)
        for card_id in include_ids
    ]

    if len(normalized_ids) != len(
        set(normalized_ids)
    ):
        raise ValueError(
            "The same card is selected more than once "
            "under Force Include."
        )

    forced_rows: List[pd.Series] = []
    forced_player_names: Set[str] = set()

    for requested_id in include_ids:
        row = _find_card_row(
            df,
            requested_id,
        )

        if row is None:
            raise ValueError(
                f"Force Include card {requested_id} is not eligible "
                f"under the current roster filters/settings."
            )

        player_name = get_player_name(
            row
        )

        if player_name in forced_player_names:
            raise ValueError(
                f"Force Include contains more than one card for "
                f"{player_name}. A player may only appear once "
                f"on the roster."
            )

        forced_player_names.add(
            player_name
        )

        listed_position = normalize_listed_position(
            row.get(
                "Position",
                "",
            )
        )

        row["PlayerName"] = player_name
        row["ForceIncluded"] = True
        row["StartingLineup"] = ""

        if listed_position == "P":
            pitcher_role = _normalize_pitcher_role(
                row.get(
                    "Pitcher Role",
                    11,
                )
            )

            row["RosterGroup"] = "Pitcher"
            row["PitcherSelectionRole"] = pitcher_role

        else:
            if listed_position == "DH" and not use_dh:
                raise ValueError(
                    f"{player_name} cannot be Force Included because "
                    f"the card is listed as DH and Designated Hitter "
                    f"is disabled."
                )

            row["RosterGroup"] = "Hitter"
            row["PitcherSelectionRole"] = ""

        forced_rows.append(
            row
        )

    forced_df = pd.DataFrame(
        forced_rows
    ).reset_index(
        drop=True
    )

    forced_pitcher_count = int(
        (
            forced_df["RosterGroup"]
            == "Pitcher"
        ).sum()
    )

    if forced_pitcher_count > total_pitchers:
        raise ValueError(
            f"Force Include selects {forced_pitcher_count} pitchers, "
            f"but the roster is configured for only "
            f"{total_pitchers} pitchers."
        )

    forced_variant_count = sum(
        _is_variant_row(row)
        for _, row in forced_df.iterrows()
    )

    if (
        variant_limit is not None
        and variant_limit >= 0
        and forced_variant_count > variant_limit
    ):
        raise ValueError(
            f"Force Include selects {forced_variant_count} variant "
            f"cards, but the current variant limit is "
            f"{variant_limit}."
        )

    _validate_forced_listed_limits(
        forced_df,
        listed_group_limits,
    )

    if len(forced_df) > TOTAL_ROSTER_SIZE:
        raise ValueError(
            "Force Include selects more cards than the roster can hold."
        )

    return forced_df


# ============================================================
# REGULAR ROSTER BUILDER
# ============================================================

def build_regular_roster(
    df: pd.DataFrame,
    total_pitchers: int,
    min_starters: int,
    min_control: float,
    use_dh: bool,
    variant_limit: int,
    max_listed_catchers: int = 2,
    max_listed_infielders: int = 7,
    max_listed_outfielders: int = 5,
    max_listed_dh: int = 1,
    two_way_value_percent: int = 0,
    minimum_ls_hitters: int = 0,
    minimum_left_pitchers: int = 0,
    force_include_card_ids: Optional[List[Any]] = None,
    force_exclude_card_ids: Optional[List[Any]] = None,
):
    """
    Build the 26-man regular roster using:
      - starting pitchers
      - relievers
      - starting lineup
      - backups
      - optional Force Include / Force Exclude overrides

    df should already be UI-filtered and scored.

    Force Exclude:
      - removes the specific selected cards from the candidate pool.

    Force Include:
      - requires the specific selected cards to remain on the roster.
      - forced cards must already be legal under the active filters.
      - forced cards always use their listed / primary position.
      - listed SP stays SP.
      - listed RP/CL stays bullpen.
      - listed hitters remain hitters at their listed position group.
      - forced cards still obey variant limits, listed-position maximums,
        pitcher counts, DH legality, and all other roster rules.

    Hard rule enforced here:
      Any card treated as a pitcher (Score_SP > 0 or Score_P > 0)
      with Control < min_control is removed from the pool entirely.
    """

    force_include_card_ids = (
        force_include_card_ids
        or []
    )

    force_exclude_card_ids = (
        force_exclude_card_ids
        or []
    )

    # ------------------------------------------------------------------
    # COPY + REQUIRED FIELDS
    # ------------------------------------------------------------------
    df = df.copy()
    df["PlayerName"] = df.apply(
        get_player_name,
        axis=1,
    )

    if "StartingLineup" not in df.columns:
        df["StartingLineup"] = ""
    else:
        df["StartingLineup"] = (
            df["StartingLineup"]
            .fillna("")
        )

    for col in [
        "Control",
        "Score_SP",
        "Score_P",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col],
                errors="coerce",
            ).fillna(0)
        else:
            df[col] = 0

    if "Score_Best" in df.columns:
        df["Score_Best"] = pd.to_numeric(
            df["Score_Best"],
            errors="coerce",
        ).fillna(0)
    else:
        df["Score_Best"] = 0

    if "Bats" not in df.columns:
        df["Bats"] = ""

    # ------------------------------------------------------------------
    # BASIC OVERRIDE VALIDATION
    # ------------------------------------------------------------------
    include_keys = {
        _card_id_key(card_id)
        for card_id in force_include_card_ids
        if _card_id_key(card_id)
    }

    exclude_keys = {
        _card_id_key(card_id)
        for card_id in force_exclude_card_ids
        if _card_id_key(card_id)
    }

    overlap = (
        include_keys
        & exclude_keys
    )

    if overlap:
        raise ValueError(
            "A card cannot be both Force Include and Force Exclude."
        )

    # ------------------------------------------------------------------
    # FORCE EXCLUDE
    # ------------------------------------------------------------------
    if exclude_keys and "Card ID" in df.columns:
        df = df[
            ~df["Card ID"]
            .apply(_card_id_key)
            .isin(exclude_keys)
        ].copy()

    # ------------------------------------------------------------------
    # TWO-WAY SCORING
    # ------------------------------------------------------------------
    df = prepare_two_way_scores(
        df,
        two_way_value_percent=two_way_value_percent,
    )

    # ------------------------------------------------------------------
    # PITCHER CONTROL FILTER
    # ------------------------------------------------------------------
    if min_control > 0:
        pitcher_mask = (
            (df["Score_SP"] > 0)
            | (df["Score_P"] > 0)
        )

        df = df[
            ~pitcher_mask
            | (df["Control"] >= min_control)
        ].copy()

    # ------------------------------------------------------------------
    # LISTED-POSITION MAXIMUMS
    # ------------------------------------------------------------------
    listed_group_limits = build_listed_group_limits(
        max_listed_catchers=max_listed_catchers,
        max_listed_infielders=max_listed_infielders,
        max_listed_outfielders=max_listed_outfielders,
        max_listed_dh=max_listed_dh,
    )

    # ------------------------------------------------------------------
    # FORCE INCLUDE
    # ------------------------------------------------------------------
    forced_df = _prepare_forced_cards(
        df=df,
        force_include_card_ids=force_include_card_ids,
        total_pitchers=total_pitchers,
        use_dh=use_dh,
        variant_limit=variant_limit,
        listed_group_limits=listed_group_limits,
    )

    # The Regular selector requires a positive DH score. Catch an empty
    # DH score pool before it can return a lineup without the required DH.
    if use_dh:
        dh_scores = pd.to_numeric(
            df.get("Score_DH", pd.Series(0, index=df.index)),
            errors="coerce",
        ).fillna(0)
        if not dh_scores.gt(0).any():
            raise ValueError(
                "Designated Hitter (DH) is enabled, but no eligible card has "
                "a positive DH score. Check the active profile's DH modifiers "
                "(all-zero DH weights can cause this), card filters and Force "
                "Exclude selections. Disable DH only if the tournament does "
                "not require one."
            )

    used_ids: Set[object] = set()
    used_players: Set[str] = set()
    used_variants: List[object] = []

    if forced_df.empty:
        current_roster = pd.DataFrame()
    else:
        current_roster = forced_df.copy()

        used_ids.update(
            forced_df["Card ID"].tolist()
        )

        used_players.update(
            forced_df["PlayerName"].tolist()
        )

        for _, row in forced_df.iterrows():
            if _is_variant_row(row):
                used_variants.append(
                    row.get(
                        "Card ID"
                    )
                )

    forced_pitcher_count = 0
    forced_sp_count = 0

    if not current_roster.empty:
        forced_pitcher_count = int(
            current_roster[
                "PitcherSelectionRole"
            ].isin(
                ["SP", "RP"]
            ).sum()
        )

        forced_sp_count = int(
            (
                current_roster[
                    "PitcherSelectionRole"
                ]
                == "SP"
            ).sum()
        )

    # ------------------------------------------------------------------
    # 1. SELECT STARTING PITCHERS
    # ------------------------------------------------------------------
    remaining_min_starters = max(
        min_starters
        - forced_sp_count,
        0,
    )

    df_sp = select_starting_pitchers(
        df=df,
        min_starters=remaining_min_starters,
        min_control=min_control,
        used_ids=used_ids,
        used_players=used_players,
        variant_limit=variant_limit,
        current_variants=used_variants,
        listed_group_limits=listed_group_limits,
        current_roster_df=current_roster,
    )

    if not df_sp.empty:
        used_ids.update(
            df_sp["Card ID"].tolist()
        )

        used_players.update(
            df_sp["PlayerName"].tolist()
        )

        # The selector already records actual variant Card IDs in
        # used_variants. Do not append Variant cells (including blanks)
        # again here.

        df_sp["StartingLineup"] = (
            df_sp.get(
                "StartingLineup",
                "",
            )
        )

        df_sp["RosterGroup"] = "Pitcher"
        df_sp["PitcherSelectionRole"] = "SP"
        df_sp["ForceIncluded"] = False

        current_roster = pd.concat(
            [
                current_roster,
                df_sp,
            ],
            ignore_index=True,
            sort=False,
        )

    # ------------------------------------------------------------------
    # 2. SELECT RELIEVERS / CLOSERS
    # ------------------------------------------------------------------
    currently_selected_pitchers = (
        forced_pitcher_count
        + len(df_sp)
    )

    remaining_pitchers = max(
        total_pitchers
        - currently_selected_pitchers,
        0,
    )

    df_rp = select_additional_pitchers(
        df=df,
        num_needed=remaining_pitchers,
        min_control=min_control,
        used_ids=used_ids,
        used_players=used_players,
        variant_limit=variant_limit,
        current_variants=used_variants,
        listed_group_limits=listed_group_limits,
        current_roster_df=current_roster,
    )

    if not df_rp.empty:
        used_ids.update(
            df_rp["Card ID"].tolist()
        )

        used_players.update(
            df_rp["PlayerName"].tolist()
        )

        # The selector already records actual variant Card IDs in
        # used_variants. Do not append Variant cells (including blanks)
        # again here.

        df_rp["StartingLineup"] = (
            df_rp.get(
                "StartingLineup",
                "",
            )
        )

        df_rp["RosterGroup"] = "Pitcher"
        df_rp["PitcherSelectionRole"] = "RP"
        df_rp["ForceIncluded"] = False

        current_roster = pd.concat(
            [
                current_roster,
                df_rp,
            ],
            ignore_index=True,
            sort=False,
        )

    # ------------------------------------------------------------------
    # VERIFY EXACT PITCHER COUNT
    # ------------------------------------------------------------------
    actual_pitcher_count = 0

    if not current_roster.empty:
        actual_pitcher_count = int(
            current_roster[
                "PitcherSelectionRole"
            ].isin(
                ["SP", "RP"]
            ).sum()
        )

    if actual_pitcher_count < total_pitchers:
        raise ValueError(
            f"No complete regular roster could be created. "
            f"Only {actual_pitcher_count} of the requested "
            f"{total_pitchers} pitcher spots could be filled."
        )

    actual_sp_count = int(
        (
            current_roster[
                "PitcherSelectionRole"
            ]
            == "SP"
        ).sum()
    )

    if actual_sp_count < min_starters:
        raise ValueError(
            f"No complete regular roster could be created. "
            f"Only {actual_sp_count} starting pitchers could be selected "
            f"but the roster requires at least {min_starters}."
        )

    # ------------------------------------------------------------------
    # 3. SELECT STARTING LINEUP / HITTERS
    # ------------------------------------------------------------------
    df_hitters = select_starting_lineup(
        df=df,
        used_ids=used_ids,
        used_players=used_players,
        variant_limit=variant_limit,
        current_variants=used_variants,
        use_dh=use_dh,
        listed_group_limits=listed_group_limits,
        current_roster_df=current_roster,
    )

    if not df_hitters.empty:
        used_ids.update(
            df_hitters["Card ID"].tolist()
        )

        used_players.update(
            df_hitters["PlayerName"].tolist()
        )

        # The selector already records actual variant Card IDs in
        # used_variants. Do not append Variant cells (including blanks)
        # again here.

        df_hitters["StartingLineup"] = (
            df_hitters.get(
                "StartingLineup",
                "",
            )
        )

        df_hitters["RosterGroup"] = "Hitter"
        df_hitters["PitcherSelectionRole"] = ""
        df_hitters["ForceIncluded"] = False

        current_roster = pd.concat(
            [
                current_roster,
                df_hitters,
            ],
            ignore_index=True,
            sort=False,
        )

    if current_roster.empty:
        raise ValueError(
            "No regular roster could be created from the current "
            "filters/settings."
        )

    current_roster["StartingLineup"] = (
        current_roster
        .get(
            "StartingLineup",
            "",
        )
        .fillna("")
    )

    # ------------------------------------------------------------------
    # 4. SELECT BACKUPS
    # ------------------------------------------------------------------
    num_backup_slots = max(
        TOTAL_ROSTER_SIZE
        - len(current_roster),
        0,
    )

    if num_backup_slots > 0:
        pos_need_backup = positions_needing_backup(
            current_roster
        )

        df_backups = select_backups(
            df=df,
            used_ids=used_ids,
            used_players=used_players,
            variant_limit=variant_limit,
            current_variants=used_variants,
            num_backup_slots=num_backup_slots,
            positions_need_backup=pos_need_backup,
            listed_group_limits=listed_group_limits,
            current_roster_df=current_roster,
        )

        if not df_backups.empty:
            df_backups["StartingLineup"] = ""
            df_backups["RosterGroup"] = "Hitter"
            df_backups["PitcherSelectionRole"] = ""
            df_backups["ForceIncluded"] = False

            current_roster = pd.concat(
                [
                    current_roster,
                    df_backups,
                ],
                ignore_index=True,
                sort=False,
            )

    current_roster["StartingLineup"] = (
        current_roster["StartingLineup"]
        .fillna("")
    )

    # ------------------------------------------------------------------
    # 5. VERIFY COMPLETE ROSTER
    # ------------------------------------------------------------------
    if len(current_roster) < TOTAL_ROSTER_SIZE:
        raise ValueError(
            f"No complete regular roster could be created. "
            f"Only {len(current_roster)} of "
            f"{TOTAL_ROSTER_SIZE} roster spots were filled."
        )

    if len(current_roster) > TOTAL_ROSTER_SIZE:
        raise ValueError(
            f"The roster builder produced {len(current_roster)} players "
            f"instead of {TOTAL_ROSTER_SIZE}. Check the Force Include "
            f"settings and roster configuration."
        )

    # ------------------------------------------------------------------
    # 6. HANDEDNESS REPAIR PASS
    # ------------------------------------------------------------------
    current_roster = ensure_minimum_ls_hitters(
        roster_df=current_roster,
        candidate_df=df,
        minimum_ls_hitters=minimum_ls_hitters,
        variant_limit=variant_limit,
        listed_group_limits=listed_group_limits,
    )

    # ------------------------------------------------------------------
    # 7. LEFT-HANDED PITCHER REPAIR PASS
    # ------------------------------------------------------------------
    current_roster = ensure_minimum_left_pitchers(
        roster_df=current_roster,
        candidate_df=df,
        minimum_left_pitchers=minimum_left_pitchers,
        variant_limit=variant_limit,
    )

    current_roster["StartingLineup"] = (
        current_roster["StartingLineup"]
        .fillna("")
    )

    actual_variants = sum(_is_variant_row(row) for _, row in current_roster.iterrows())
    if variant_limit is not None and variant_limit >= 0 and actual_variants > variant_limit:
        raise ValueError(
            f"Final regular roster contains {actual_variants} variants, "
            f"exceeding the requested maximum of {variant_limit}."
        )

    return current_roster.reset_index(
        drop=True
    )


# ----------------------------------------------------------------------
# UI WRAPPER
# ----------------------------------------------------------------------

def build_roster(df, roster_cfg):
    return build_regular_roster(
        df=df,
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