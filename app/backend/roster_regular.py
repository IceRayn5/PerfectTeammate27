import pandas as pd
from typing import Set, List

from app.backend.roster_utils import (
    get_player_name,
    prepare_two_way_scores,
    build_listed_group_limits,
    select_starting_pitchers,
    select_additional_pitchers,
    select_starting_lineup,
    positions_needing_backup,
    select_backups,
    ensure_minimum_ls_hitters,
    ensure_minimum_left_pitchers,
)

TOTAL_ROSTER_SIZE = 26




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
):
    """
    Build the 26-man regular roster using:
      - starting pitchers
      - relievers
      - starting lineup
      - backups

    df should already be UI-filtered and scored.

    Hard rule enforced here:
      Any card treated as a pitcher (Score_SP > 0 or Score_P > 0)
      with Control < min_control is removed from the pool entirely.

    Phase II.A / II.B:
      - Two-way value is applied at build time through Score_TwoWay_SP
        and Score_TwoWay_P.
      - Listed-position maximums are maximums only, not targets.
      - Listed position affects only roster group counting.
      - Playable positions still drive defensive coverage.

    Phase III.E:
      - minimum_ls_hitters controls the minimum number of left-handed
        or switch-hitting cards among the selected hitter group.
      - A value of 0 means handedness does not matter.
      - The initial best roster is built first.
      - A final repair pass makes safe hitter swaps only when required.
      - minimum_left_pitchers counts only cards selected into SP or RP roles.
      - Two-way cards count only when selected into those pitcher roles.
    """

    # ------------------------------------------------------------------
    # COPY + REQUIRED FIELDS
    # ------------------------------------------------------------------
    df = df.copy()
    df["PlayerName"] = df.apply(get_player_name, axis=1)

    if "StartingLineup" not in df.columns:
        df["StartingLineup"] = ""
    else:
        df["StartingLineup"] = (
            df["StartingLineup"]
            .fillna("")
        )

    # Ensure numeric pitcher scoring/control fields.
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

    # Ensure hitter score is numeric for the handedness repair pass.
    if "Score_Best" in df.columns:
        df["Score_Best"] = pd.to_numeric(
            df["Score_Best"],
            errors="coerce",
        ).fillna(0)
    else:
        df["Score_Best"] = 0

    # Ensure batting-handedness field exists.
    if "Bats" not in df.columns:
        df["Bats"] = ""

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

    used_ids: Set[object] = set()
    used_players: Set[str] = set()
    used_variants: List[object] = []

    current_roster = pd.DataFrame()

    # ------------------------------------------------------------------
    # 1. SELECT STARTING PITCHERS
    # ------------------------------------------------------------------
    df_sp = select_starting_pitchers(
        df=df,
        min_starters=min_starters,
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

        if "Variant" in df_sp.columns:
            used_variants.extend(
                df_sp["Variant"]
                .dropna()
                .tolist()
            )

        df_sp["StartingLineup"] = (
            df_sp.get(
                "StartingLineup",
                "",
            )
        )

        # Internal role marker used by the handedness repair pass.
        df_sp["RosterGroup"] = "Pitcher"
        df_sp["PitcherSelectionRole"] = "SP"

        current_roster = pd.concat(
            [
                current_roster,
                df_sp,
            ],
            ignore_index=True,
        )

    # ------------------------------------------------------------------
    # 2. SELECT RELIEVERS / CLOSERS
    # ------------------------------------------------------------------
    remaining_pitchers = (
        total_pitchers
        - len(df_sp)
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

        if "Variant" in df_rp.columns:
            used_variants.extend(
                df_rp["Variant"]
                .dropna()
                .tolist()
            )

        df_rp["StartingLineup"] = (
            df_rp.get(
                "StartingLineup",
                "",
            )
        )

        # Internal role marker used by the handedness repair pass.
        df_rp["RosterGroup"] = "Pitcher"
        df_rp["PitcherSelectionRole"] = "RP"

        current_roster = pd.concat(
            [
                current_roster,
                df_rp,
            ],
            ignore_index=True,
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

        if "Variant" in df_hitters.columns:
            used_variants.extend(
                df_hitters["Variant"]
                .dropna()
                .tolist()
            )

        df_hitters["StartingLineup"] = (
            df_hitters.get(
                "StartingLineup",
                "",
            )
        )

        # Internal role marker used by the handedness repair pass.
        df_hitters["RosterGroup"] = "Hitter"
        df_hitters["PitcherSelectionRole"] = ""

        current_roster = pd.concat(
            [
                current_roster,
                df_hitters,
            ],
            ignore_index=True,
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

            current_roster = pd.concat(
                [
                    current_roster,
                    df_backups,
                ],
                ignore_index=True,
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
    )