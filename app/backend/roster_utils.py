import pandas as pd
from typing import Dict, List, Set, Optional, Any


# ================================================
# POSITION DEFINITIONS
# ================================================

POSITION_COLS: Dict[str, str] = {
    "C":  "Score_C",
    "1B": "Score_1B",
    "2B": "Score_2B",
    "3B": "Score_3B",
    "SS": "Score_SS",
    "LF": "Score_LF",
    "CF": "Score_CF",
    "RF": "Score_RF",
}

FIELDING_POSITIONS: List[str] = ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"]

DEFAULT_LISTED_GROUP_LIMITS: Dict[str, int] = {
    "C": 2,
    "IF": 7,
    "OF": 5,
    "DH": 1,
}


# ================================================
# BASIC UTILITIES
# ================================================

def _num(series_or_value, default=0):
    """
    Convert a Series or scalar value to numeric safely.
    Because CSV imports love turning numbers into strings like a cursed magic trick.
    """
    if isinstance(series_or_value, pd.Series):
        return pd.to_numeric(series_or_value, errors="coerce").fillna(default)

    try:
        value = pd.to_numeric(series_or_value, errors="coerce")
        if pd.isna(value):
            return default
        return value
    except Exception:
        return default


def _ensure_numeric_columns(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    """
    Return a copy with selected columns converted to numeric.
    Missing columns are created as zero.
    """
    out = df.copy()
    for col in cols:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0)
        else:
            out[col] = 0
    return out


def get_eligible_positions(row: pd.Series) -> List[str]:
    """
    Return list of positions this row can play, based on Score_* > 0.
    """
    eligible: List[str] = []
    for pos, col in POSITION_COLS.items():
        score = row.get(col, 0)
        try:
            if pd.notna(score) and float(score) > 0:
                eligible.append(pos)
        except (TypeError, ValueError):
            continue
    return eligible


def get_player_name(row: pd.Series) -> str:
    first = str(row.get("FirstName", "")).strip()
    last = str(row.get("LastName", "")).strip()
    if first and last:
        return f"{first} {last}"
    if last:
        return last
    return first


# ============================================================
# LISTED POSITION / GROUP LIMIT HELPERS
# ============================================================

def normalize_listed_position(raw_pos: Any) -> str:
    """
    Normalize the player's primary/listed position.

    Numeric PT/OOTP-style position codes:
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

    This is about listed position only.
    It does not determine defensive eligibility.
    """
    if raw_pos is None:
        return ""

    pos_str = str(raw_pos).strip().upper()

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
        return mapping.get(int(pos_str), pos_str)

    aliases = {
        "SP": "P",
        "RP": "P",
        "CL": "P",
        "PITCHER": "P",
        "CATCHER": "C",
        "FIRST BASE": "1B",
        "SECOND BASE": "2B",
        "THIRD BASE": "3B",
        "SHORTSTOP": "SS",
        "LEFT FIELD": "LF",
        "CENTER FIELD": "CF",
        "CENTRE FIELD": "CF",
        "RIGHT FIELD": "RF",
        "DESIGNATED HITTER": "DH",
    }

    return aliases.get(pos_str, pos_str)


def get_listed_position_group(row: pd.Series) -> Optional[str]:
    """
    Return the listed-position group used for maximum counting.

    C  -> C
    1B/2B/3B/SS -> IF
    LF/CF/RF -> OF
    DH -> DH
    P and unknowns do not count against these hitter-group maximums.
    """
    pos = normalize_listed_position(row.get("Position", ""))

    if pos == "C":
        return "C"
    if pos in {"1B", "2B", "3B", "SS"}:
        return "IF"
    if pos in {"LF", "CF", "RF"}:
        return "OF"
    if pos == "DH":
        return "DH"

    return None


def build_listed_group_limits(
    max_listed_catchers: int = 2,
    max_listed_infielders: int = 7,
    max_listed_outfielders: int = 5,
    max_listed_dh: int = 1,
) -> Dict[str, int]:
    """
    Build the listed-position maximum dictionary.
    Values are maximums, not targets.
    """
    return {
        "C": int(max_listed_catchers),
        "IF": int(max_listed_infielders),
        "OF": int(max_listed_outfielders),
        "DH": int(max_listed_dh),
    }


def count_listed_groups(df: Optional[pd.DataFrame]) -> Dict[str, int]:
    """
    Count selected players by listed-position group.
    """
    counts = {"C": 0, "IF": 0, "OF": 0, "DH": 0}

    if df is None or df.empty:
        return counts

    for _, row in df.iterrows():
        group = get_listed_position_group(row)
        if group in counts:
            counts[group] += 1

    return counts


def _normalize_group_limits(
    listed_group_limits: Optional[Dict[str, int]],
) -> Dict[str, int]:
    limits = DEFAULT_LISTED_GROUP_LIMITS.copy()
    if listed_group_limits:
        for key in limits:
            if key in listed_group_limits:
                try:
                    limits[key] = int(listed_group_limits[key])
                except Exception:
                    pass
    return limits


def _can_take_listed_group(
    row: pd.Series,
    listed_group_limits: Optional[Dict[str, int]],
    listed_group_counts: Dict[str, int],
) -> bool:
    """
    Return True if adding row would not exceed listed-position maximums.
    Pitchers and unknown listed positions do not count against these groups.
    """
    limits = _normalize_group_limits(listed_group_limits)
    group = get_listed_position_group(row)

    if group is None:
        return True

    return listed_group_counts.get(group, 0) < limits.get(group, 9999)


def _record_listed_group(
    row: pd.Series,
    listed_group_counts: Dict[str, int],
) -> None:
    group = get_listed_position_group(row)
    if group in listed_group_counts:
        listed_group_counts[group] += 1


# ============================================================
# TWO-WAY SCORE HELPERS
# ============================================================

def two_way_percent_to_factor(two_way_value_percent: int) -> float:
    """
    UI percent converts to internal factor as percent / 200.

      0%   -> 0.00
      10%  -> 0.05
      50%  -> 0.25
      100% -> 0.50
    """
    try:
        pct = float(two_way_value_percent)
    except Exception:
        pct = 0.0

    pct = max(0.0, min(100.0, pct))
    return pct / 200.0


def prepare_two_way_scores(
    df: pd.DataFrame,
    two_way_value_percent: int = 0,
) -> pd.DataFrame:
    """
    Add build-time two-way adjusted pitcher score columns.

    Original columns are preserved:
      - Score_SP
      - Score_P
      - Score_Best
      - Score_DH

    New columns:
      - TwoWay_Hitter_Score
      - TwoWay_Credit
      - Score_TwoWay_SP
      - Score_TwoWay_P

    Hitter credit source is max(Score_Best, Score_DH), because a DH-only
    two-way card can have real hitting value even if Score_Best is zero.
    """
    out = df.copy()

    needed = ["Score_SP", "Score_P", "Score_Best", "Score_DH"]
    out = _ensure_numeric_columns(out, needed)

    factor = two_way_percent_to_factor(two_way_value_percent)

    hitter_score = out[["Score_Best", "Score_DH"]].max(axis=1)
    has_pitcher_value = (out["Score_SP"] > 0) | (out["Score_P"] > 0)
    has_hitter_value = hitter_score > 0

    two_way_mask = has_pitcher_value & has_hitter_value

    out["TwoWay_Hitter_Score"] = hitter_score
    out["TwoWay_Credit"] = 0.0
    out.loc[two_way_mask, "TwoWay_Credit"] = (
        out.loc[two_way_mask, "TwoWay_Hitter_Score"] * factor
    )

    out["Score_TwoWay_SP"] = out["Score_SP"] + out["TwoWay_Credit"]
    out["Score_TwoWay_P"] = out["Score_P"] + out["TwoWay_Credit"]

    return out


def _score_sort_column(df: pd.DataFrame, preferred: str, fallback: str) -> str:
    """
    Use preferred score column when present, otherwise fallback.
    """
    if preferred in df.columns:
        return preferred
    return fallback


# ============================================================
# VARIANT LOGIC — MINIMAL FIX
# ============================================================

def _is_variant_row(row: pd.Series) -> bool:
    """
    A card is a variant ONLY if Level != 'None'.
    Variant column is ignored entirely to match cap roster logic.
    """
    level = str(row.get("Level", "None")).strip()
    return level != "None"


def _can_take_variant(variant_limit: int, current_variants: List[object]) -> bool:
    """
    variant_limit applies to the total number of variant CARDS allowed.
    """
    if variant_limit is None or variant_limit < 0:
        return True
    return len(current_variants) < variant_limit


def _maybe_record_variant(row: pd.Series, current_variants: List[object]) -> None:
    """
    Count variant cards. We just append Card ID if this card is variant.
    """
    if _is_variant_row(row):
        current_variants.append(row.get("Card ID"))


# ============================================================
# STARTING PITCHERS
# ============================================================

def select_starting_pitchers(
    df: pd.DataFrame,
    min_starters: int,
    min_control: float,
    used_ids: Set[object],
    used_players: Set[str],
    variant_limit: int,
    current_variants: List[object],
    listed_group_limits: Optional[Dict[str, int]] = None,
    current_roster_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:

    df = _ensure_numeric_columns(df, ["Score_SP", "Score_TwoWay_SP", "Control"])
    sort_col = _score_sort_column(df, "Score_TwoWay_SP", "Score_SP")

    listed_group_counts = count_listed_groups(current_roster_df)

    df_sp = df[
        (df["Score_SP"] > 0) &
        (df["Control"] >= min_control) &
        (~df["Card ID"].isin(used_ids)) &
        (~df["PlayerName"].isin(used_players))
    ].copy()

    if df_sp.empty:
        return pd.DataFrame()

    df_sp = df_sp.sort_values(sort_col, ascending=False)

    chosen_rows: List[pd.Series] = []

    for _, row in df_sp.iterrows():
        if len(chosen_rows) >= min_starters:
            break

        if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
            continue

        if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
            continue

        chosen_rows.append(row)
        used_ids.add(row["Card ID"])
        used_players.add(row["PlayerName"])
        _maybe_record_variant(row, current_variants)
        _record_listed_group(row, listed_group_counts)

    return pd.DataFrame(chosen_rows).reset_index(drop=True)


# ============================================================
# ADDITIONAL PITCHERS
# ============================================================

def select_additional_pitchers(
    df: pd.DataFrame,
    num_needed: int,
    min_control: float,
    used_ids: Set[object],
    used_players: Set[str],
    variant_limit: int,
    current_variants: List[object],
    listed_group_limits: Optional[Dict[str, int]] = None,
    current_roster_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:

    if num_needed <= 0:
        return pd.DataFrame()

    df = _ensure_numeric_columns(df, ["Score_P", "Score_TwoWay_P", "Control"])
    sort_col = _score_sort_column(df, "Score_TwoWay_P", "Score_P")

    listed_group_counts = count_listed_groups(current_roster_df)

    df_rp = df[
        (df["Score_P"] > 0) &
        (df["Control"] >= min_control) &
        (~df["Card ID"].isin(used_ids)) &
        (~df["PlayerName"].isin(used_players))
    ].copy()

    if df_rp.empty:
        return pd.DataFrame()

    df_rp = df_rp.sort_values(sort_col, ascending=False)

    chosen_rows: List[pd.Series] = []

    for _, row in df_rp.iterrows():
        if len(chosen_rows) >= num_needed:
            break

        if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
            continue

        if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
            continue

        chosen_rows.append(row)
        used_ids.add(row["Card ID"])
        used_players.add(row["PlayerName"])
        _maybe_record_variant(row, current_variants)
        _record_listed_group(row, listed_group_counts)

    return pd.DataFrame(chosen_rows).reset_index(drop=True)


# ============================================================
# STARTING LINEUP
# ============================================================

def _best_available_for_position(
    df: pd.DataFrame,
    pos: str,
    used_ids: Set[object],
    used_players: Set[str],
    variant_limit: int,
    current_variants: List[object],
    listed_group_limits: Optional[Dict[str, int]],
    listed_group_counts: Dict[str, int],
) -> Optional[pd.Series]:
    """
    Find the best currently available candidate for a specific lineup position.
    This tries the full ranked list, not just the first row, because the first
    row may be blocked by duplicate-player, variant, or listed-group rules.
    """
    col = POSITION_COLS.get(pos)
    if not col or col not in df.columns:
        return None

    pool = df[
        (df[col] > 0) &
        (~df["Card ID"].isin(used_ids)) &
        (~df["PlayerName"].isin(used_players))
    ].copy()

    if pool.empty:
        return None

    pool = pool.sort_values(col, ascending=False)

    for _, row in pool.iterrows():
        if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
            continue

        if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
            continue

        return row

    return None


def select_starting_lineup(
    df: pd.DataFrame,
    used_ids: Set[object],
    used_players: Set[str],
    variant_limit: int,
    current_variants: List[object],
    use_dh: bool,
    listed_group_limits: Optional[Dict[str, int]] = None,
    current_roster_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:

    numeric_cols = list(POSITION_COLS.values()) + ["Score_DH"]
    df = _ensure_numeric_columns(df, numeric_cols)

    listed_group_counts = count_listed_groups(current_roster_df)

    remaining_positions = FIELDING_POSITIONS.copy()
    lineup_rows: List[pd.Series] = []
    assignments: Dict[str, object] = {}

    # Fielding positions.
    # Each pass finds the best available candidate for every still-unfilled
    # position, then chooses the strongest available position/candidate pair.
    # This fixes the old one-shot top-candidate collision bug.
    while remaining_positions:
        best_pos = None
        best_row = None
        best_score = -1.0

        for pos in remaining_positions:
            row = _best_available_for_position(
                df=df,
                pos=pos,
                used_ids=used_ids,
                used_players=used_players,
                variant_limit=variant_limit,
                current_variants=current_variants,
                listed_group_limits=listed_group_limits,
                listed_group_counts=listed_group_counts,
            )

            if row is None:
                continue

            score = float(row.get(POSITION_COLS[pos], 0) or 0)
            if score > best_score:
                best_score = score
                best_pos = pos
                best_row = row

        if best_pos is None or best_row is None:
            break

        lineup_rows.append(best_row)
        assignments[best_pos] = best_row["Card ID"]

        used_ids.add(best_row["Card ID"])
        used_players.add(best_row["PlayerName"])
        _maybe_record_variant(best_row, current_variants)
        _record_listed_group(best_row, listed_group_counts)

        remaining_positions.remove(best_pos)

    # DH
    if use_dh and "Score_DH" in df.columns:
        df_dh = df[
            (~df["Card ID"].isin(used_ids)) &
            (~df["PlayerName"].isin(used_players)) &
            (df["Score_DH"] > 0)
        ].copy()

        if not df_dh.empty:
            df_dh = df_dh.sort_values("Score_DH", ascending=False)

            for _, row in df_dh.iterrows():
                if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
                    continue

                if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
                    continue

                lineup_rows.append(row)
                assignments["DH"] = row["Card ID"]

                used_ids.add(row["Card ID"])
                used_players.add(row["PlayerName"])
                _maybe_record_variant(row, current_variants)
                _record_listed_group(row, listed_group_counts)
                break

    if not lineup_rows:
        return pd.DataFrame()

    df_lineup = pd.DataFrame(lineup_rows)
    df_lineup["StartingLineup"] = ""

    for pos, card_id in assignments.items():
        df_lineup.loc[df_lineup["Card ID"] == card_id, "StartingLineup"] = pos

    return df_lineup.reset_index(drop=True)


# ============================================================
# BACKUPS
# ============================================================

def positions_needing_backup(current_roster: pd.DataFrame) -> Set[str]:
    counts = {pos: 0 for pos in POSITION_COLS}

    current_roster = _ensure_numeric_columns(
        current_roster,
        list(POSITION_COLS.values()),
    )

    for _, row in current_roster.iterrows():
        for pos in get_eligible_positions(row):
            if pos in counts:
                counts[pos] += 1

    return {pos for pos, count in counts.items() if count < 2}


def select_backups(
    df: pd.DataFrame,
    used_ids: Set[object],
    used_players: Set[str],
    variant_limit: int,
    current_variants: List[object],
    num_backup_slots: int,
    positions_need_backup: Set[str],
    listed_group_limits: Optional[Dict[str, int]] = None,
    current_roster_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:

    numeric_cols = list(POSITION_COLS.values()) + ["Score_Best"]
    df = _ensure_numeric_columns(df, numeric_cols)

    listed_group_counts = count_listed_groups(current_roster_df)

    backups_indices: List[int] = []
    uncovered = set(positions_need_backup)

    candidates = df[
        (~df["Card ID"].isin(used_ids)) &
        (~df["PlayerName"].isin(used_players))
    ].copy()

    candidates = candidates[candidates["Score_Best"] > 0]
    candidates["EligiblePositions"] = candidates.apply(get_eligible_positions, axis=1)
    candidates = candidates[candidates["EligiblePositions"].map(len) > 0]

    # Coverage pass
    while num_backup_slots > 0 and uncovered:
        best_idx = None
        best_utility = 0.0

        for idx, row in candidates.iterrows():
            positions = set(row["EligiblePositions"]) & uncovered
            if not positions:
                continue

            if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
                continue

            if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
                continue

            utility = 0.0
            for pos in positions:
                col = POSITION_COLS[pos]
                score = row.get(col, 0) or 0
                if pd.notna(score):
                    utility += float(score)

            if utility > best_utility:
                best_utility = utility
                best_idx = idx

        if best_idx is None:
            break

        chosen = candidates.loc[best_idx]
        backups_indices.append(best_idx)
        num_backup_slots -= 1

        used_ids.add(chosen["Card ID"])
        used_players.add(chosen["PlayerName"])
        _maybe_record_variant(chosen, current_variants)
        _record_listed_group(chosen, listed_group_counts)

        uncovered -= set(chosen["EligiblePositions"])
        candidates = candidates.drop(index=best_idx)

    # Fill remaining slots
    if num_backup_slots > 0:
        extra = df[
            (~df["Card ID"].isin(used_ids)) &
            (~df["PlayerName"].isin(used_players)) &
            (df["Score_Best"] > 0)
        ].copy()

        if not extra.empty:
            extra = extra.sort_values("Score_Best", ascending=False)

            for idx, row in extra.iterrows():
                if num_backup_slots <= 0:
                    break

                if _is_variant_row(row) and not _can_take_variant(variant_limit, current_variants):
                    continue

                if not _can_take_listed_group(row, listed_group_limits, listed_group_counts):
                    continue

                backups_indices.append(idx)
                num_backup_slots -= 1

                used_ids.add(row["Card ID"])
                used_players.add(row["PlayerName"])
                _maybe_record_variant(row, current_variants)
                _record_listed_group(row, listed_group_counts)

    return df.loc[backups_indices].copy() if backups_indices else pd.DataFrame()


# ============================================================
# ALTERNATES
# ============================================================

def get_pitcher_alternates(
    df: pd.DataFrame,
    roster_df: pd.DataFrame,
    min_control: float,
    num_alts: int = 3,
) -> Dict[str, pd.DataFrame]:

    df = _ensure_numeric_columns(df, ["Control", "Score_SP", "Score_P", "Score_TwoWay_SP", "Score_TwoWay_P"])

    used_ids: Set[object] = set(roster_df["Card ID"].tolist())
    used_players: Set[str] = set(roster_df["PlayerName"].tolist())

    df_remaining = df[
        (~df["Card ID"].isin(used_ids)) &
        (~df["PlayerName"].isin(used_players)) &
        (df["Control"] >= min_control)
    ].copy()

    result: Dict[str, pd.DataFrame] = {}

    sp_sort_col = _score_sort_column(df_remaining, "Score_TwoWay_SP", "Score_SP")
    rp_sort_col = _score_sort_column(df_remaining, "Score_TwoWay_P", "Score_P")

    # SP
    df_sp_pool = df_remaining[df_remaining["Score_SP"] > 0].copy()
    if not df_sp_pool.empty:
        df_sp_pool = df_sp_pool.sort_values(sp_sort_col, ascending=False)
        df_sp = df_sp_pool.head(num_alts).copy()
        result["SP"] = df_sp.reset_index(drop=True)

        used_ids.update(df_sp["Card ID"].tolist())
        used_players.update(df_sp["PlayerName"].tolist())
    else:
        result["SP"] = pd.DataFrame()

    # RP
    df_rp_pool = df_remaining[
        (df_remaining["Score_P"] > 0) &
        (~df_remaining["Card ID"].isin(used_ids)) &
        (~df_remaining["PlayerName"].isin(used_players))
    ].copy()

    if not df_rp_pool.empty:
        df_rp_pool = df_rp_pool.sort_values(rp_sort_col, ascending=False)
        df_rp = df_rp_pool.head(num_alts).copy()
        result["RP"] = df_rp.reset_index(drop=True)
    else:
        result["RP"] = pd.DataFrame()

    return result


def get_hitter_alternates(
    df: pd.DataFrame,
    roster_df: pd.DataFrame,
    use_dh: bool,
    num_alts: int = 3,
) -> Dict[str, pd.DataFrame]:

    numeric_cols = list(POSITION_COLS.values()) + ["Score_DH"]
    df = _ensure_numeric_columns(df, numeric_cols)

    roster_ids = set(roster_df["Card ID"].tolist())
    roster_players = set(roster_df["PlayerName"].tolist())

    df_remaining = df[
        (~df["Card ID"].isin(roster_ids)) &
        (~df["PlayerName"].isin(roster_players))
    ].copy()

    result: Dict[str, pd.DataFrame] = {}

    used_alt_ids: Set[object] = set()
    used_alt_players: Set[str] = set()

    # Field positions
    for pos, col in POSITION_COLS.items():
        if col not in df_remaining.columns:
            result[pos] = pd.DataFrame()
            continue

        pool = df_remaining[
            (df_remaining[col] > 0) &
            (~df_remaining["Card ID"].isin(used_alt_ids)) &
            (~df_remaining["PlayerName"].isin(used_alt_players))
        ].copy()

        if pool.empty:
            result[pos] = pd.DataFrame()
            continue

        pool = pool.sort_values(col, ascending=False)
        chosen = pool.head(num_alts).copy()
        result[pos] = chosen.reset_index(drop=True)

        used_alt_ids.update(chosen["Card ID"].tolist())
        used_alt_players.update(chosen["PlayerName"].tolist())

    # DH
    if use_dh and "Score_DH" in df_remaining.columns:
        pool = df_remaining[
            (df_remaining["Score_DH"] > 0) &
            (~df_remaining["Card ID"].isin(used_alt_ids)) &
            (~df_remaining["PlayerName"].isin(used_alt_players))
        ].copy()

        if not pool.empty:
            pool = pool.sort_values("Score_DH", ascending=False)
            chosen = pool.head(num_alts).copy()
            result["DH"] = chosen.reset_index(drop=True)
        else:
            result["DH"] = pd.DataFrame()
    else:
        result["DH"] = pd.DataFrame()

    return result


def get_all_alternates(
    df: pd.DataFrame,
    roster_df: pd.DataFrame,
    min_control: float,
    use_dh: bool,
    num_alts: int = 3,
) -> Dict[str, Dict[str, pd.DataFrame]]:
    return {
        "pitchers": get_pitcher_alternates(
            df=df,
            roster_df=roster_df,
            min_control=min_control,
            num_alts=num_alts,
        ),
        "positions": get_hitter_alternates(
            df=df,
            roster_df=roster_df,
            use_dh=use_dh,
            num_alts=num_alts,
        ),
    }

# ============================================================
# HITTER HANDEDNESS GUARDRAIL
# ============================================================

def _normalize_bats_value(value: Any) -> str:
    """
    Normalize batting-handedness values.

    Supported source values:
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

    mapping = {
        "1": "R",
        "2": "L",
        "3": "S",
        "R": "R",
        "L": "L",
        "S": "S",
    }

    return mapping.get(text, "")


def _is_ls_hitter(row: pd.Series) -> bool:
    """
    Return True for a left-handed or switch hitter.
    """
    return _normalize_bats_value(
        row.get("Bats", "")
    ) in {"L", "S"}


def _count_ls_hitters(roster_df: pd.DataFrame) -> int:
    """
    Count left-handed and switch hitters on the roster.

    Only rows marked RosterGroup == "Hitter" count.
    Pitchers do not count, including pitchers who also have batting value.
    """
    if roster_df is None or roster_df.empty:
        return 0

    if "RosterGroup" not in roster_df.columns:
        return 0

    hitters = roster_df[
        roster_df["RosterGroup"] == "Hitter"
    ]

    return sum(
        _is_ls_hitter(row)
        for _, row in hitters.iterrows()
    )


def _hitter_role_score(
    row: pd.Series,
    starting_assignment: str,
) -> float:
    """
    Return the candidate's score for the exact roster role being replaced.

    Starting players are evaluated at their assigned position.
    Bench players are evaluated using Score_Best.
    """
    assignment = str(
        starting_assignment or ""
    ).strip().upper()

    if assignment in POSITION_COLS:
        score_col = POSITION_COLS[assignment]

    elif assignment == "DH":
        score_col = "Score_DH"

    else:
        score_col = "Score_Best"

    try:
        value = pd.to_numeric(
            row.get(score_col, 0),
            errors="coerce",
        )

        if pd.isna(value):
            return 0.0

        return float(value)

    except (TypeError, ValueError):
        return 0.0


def _coverage_counts(
    roster_df: pd.DataFrame,
) -> Dict[str, int]:
    """
    Count how many rostered hitters can cover each fielding position.
    """
    counts = {
        pos: 0
        for pos in POSITION_COLS
    }

    if roster_df is None or roster_df.empty:
        return counts

    if "RosterGroup" in roster_df.columns:
        hitters = roster_df[
            roster_df["RosterGroup"] == "Hitter"
        ]
    else:
        hitters = roster_df

    hitters = _ensure_numeric_columns(
        hitters,
        list(POSITION_COLS.values()),
    )

    for _, row in hitters.iterrows():
        for pos in get_eligible_positions(row):
            if pos in counts:
                counts[pos] += 1

    return counts


def _coverage_is_preserved(
    before_roster: pd.DataFrame,
    after_roster: pd.DataFrame,
) -> bool:
    """
    Prevent handedness swaps from damaging defensive coverage.

    If a position had at least two playable players before the swap,
    it must still have at least two afterward.

    If it had only one before the swap, it must retain at least one.
    """
    before_counts = _coverage_counts(
        before_roster
    )

    after_counts = _coverage_counts(
        after_roster
    )

    for pos in POSITION_COLS:
        required = min(
            before_counts.get(pos, 0),
            2,
        )

        if after_counts.get(pos, 0) < required:
            return False

    return True


def _variant_count(
    roster_df: pd.DataFrame,
) -> int:
    """
    Count actual variant cards using the existing Level-based rule.
    """
    if roster_df is None or roster_df.empty:
        return 0

    return sum(
        _is_variant_row(row)
        for _, row in roster_df.iterrows()
    )


def _listed_limits_are_valid(
    roster_df: pd.DataFrame,
    listed_group_limits: Optional[Dict[str, int]],
) -> bool:
    """
    Confirm the hypothetical roster remains within all listed-position
    maximums.
    """
    limits = _normalize_group_limits(
        listed_group_limits
    )

    counts = count_listed_groups(
        roster_df
    )

    for group, limit in limits.items():
        if counts.get(group, 0) > limit:
            return False

    return True


def _candidate_is_hitter_eligible(
    row: pd.Series,
) -> bool:
    """
    Return True when a candidate has legitimate hitter value.

    This permits:
      - a defensive hitter through Score_Best
      - a DH-only hitter through Score_DH
      - a hitter with at least one positive positional score
    """
    try:
        score_best = float(
            row.get("Score_Best", 0) or 0
        )
    except (TypeError, ValueError):
        score_best = 0.0

    try:
        score_dh = float(
            row.get("Score_DH", 0) or 0
        )
    except (TypeError, ValueError):
        score_dh = 0.0

    if score_best > 0 or score_dh > 0:
        return True

    for score_col in POSITION_COLS.values():
        try:
            if float(
                row.get(score_col, 0) or 0
            ) > 0:
                return True
        except (TypeError, ValueError):
            continue

    return False


def ensure_minimum_ls_hitters(
    roster_df: pd.DataFrame,
    candidate_df: pd.DataFrame,
    minimum_ls_hitters: int,
    variant_limit: int,
    listed_group_limits: Optional[Dict[str, int]] = None,
) -> pd.DataFrame:
    """
    Ensure the final roster contains at least the requested number of
    left-handed or switch hitters.

    A value of zero means handedness does not matter and the roster is
    returned unchanged.

    The function first accepts the best roster selected by the normal
    builder. If that roster falls below the requested minimum, it makes
    the smallest safe hitter swaps it can find.

    Every swap must preserve:
      - total roster size
      - pitcher count
      - unique Card ID
      - unique player
      - starting-lineup position
      - defensive coverage
      - listed-position maximums
      - variant limit

    Pitchers are never replaced by this function.
    """
    try:
        minimum_required = int(
            minimum_ls_hitters
        )
    except (TypeError, ValueError):
        minimum_required = 0

    minimum_required = max(
        0,
        minimum_required,
    )

    if minimum_required == 0:
        return roster_df.copy()

    if roster_df is None or roster_df.empty:
        raise ValueError(
            "The minimum L/S hitter rule could not be applied "
            "because no roster was created."
        )

    roster = roster_df.copy().reset_index(
        drop=True
    )

    candidates = candidate_df.copy()

    if "RosterGroup" not in roster.columns:
        raise ValueError(
            "The roster is missing its internal hitter/pitcher "
            "group labels."
        )

    hitter_count = int(
        (
            roster["RosterGroup"]
            == "Hitter"
        ).sum()
    )

    if minimum_required > hitter_count:
        raise ValueError(
            f"The requested minimum of {minimum_required} L/S hitters "
            f"is impossible because the roster contains only "
            f"{hitter_count} hitter spots."
        )

    current_ls_count = _count_ls_hitters(
        roster
    )

    if current_ls_count >= minimum_required:
        return roster

    # Ensure the fields used by the swap evaluation are numeric.
    numeric_cols = (
        list(POSITION_COLS.values())
        + [
            "Score_Best",
            "Score_DH",
        ]
    )

    candidates = _ensure_numeric_columns(
        candidates,
        numeric_cols,
    )

    roster = _ensure_numeric_columns(
        roster,
        numeric_cols,
    )

    if "PlayerName" not in candidates.columns:
        candidates["PlayerName"] = candidates.apply(
            get_player_name,
            axis=1,
        )

    if "PlayerName" not in roster.columns:
        roster["PlayerName"] = roster.apply(
            get_player_name,
            axis=1,
        )

    # Continue making one safe swap at a time until the minimum is met.
    while current_ls_count < minimum_required:
        roster_ids = set(
            roster["Card ID"].tolist()
        )

        roster_players = set(
            roster["PlayerName"].tolist()
        )

        # Only unrostered L/S hitters can solve the shortage.
        available_candidates = candidates[
            (~candidates["Card ID"].isin(roster_ids))
            & (
                ~candidates["PlayerName"]
                .isin(roster_players)
            )
        ].copy()

        if available_candidates.empty:
            raise ValueError(
                f"Could not satisfy the minimum of "
                f"{minimum_required} L/S hitters. "
                f"The current roster contains {current_ls_count}, "
                f"and no unused eligible L/S hitters remain."
            )

        available_candidates = available_candidates[
            available_candidates.apply(
                _is_ls_hitter,
                axis=1,
            )
        ]

        available_candidates = available_candidates[
            available_candidates.apply(
                _candidate_is_hitter_eligible,
                axis=1,
            )
        ]

        if available_candidates.empty:
            raise ValueError(
                f"Could not satisfy the minimum of "
                f"{minimum_required} L/S hitters. "
                f"No unused left-handed or switch hitters are "
                f"eligible for a roster spot."
            )

        # Only replace hitters who do not already satisfy the rule.
        removable_indices = []

        for index, row in roster.iterrows():
            if row.get("RosterGroup") != "Hitter":
                continue

            if _is_ls_hitter(row):
                continue

            removable_indices.append(index)

        best_swap = None

        for outgoing_index in removable_indices:
            outgoing = roster.loc[
                outgoing_index
            ]

            starting_assignment = str(
                outgoing.get(
                    "StartingLineup",
                    "",
                )
                or ""
            ).strip()

            outgoing_score = _hitter_role_score(
                outgoing,
                starting_assignment,
            )

            for candidate_index, candidate in (
                available_candidates.iterrows()
            ):
                candidate_score = _hitter_role_score(
                    candidate,
                    starting_assignment,
                )

                # A starting player must be replaced by somebody who
                # can play the same assigned role.
                if starting_assignment and candidate_score <= 0:
                    continue

                # Bench replacements must still possess real overall
                # hitter value.
                if (
                    not starting_assignment
                    and candidate_score <= 0
                ):
                    continue

                replacement = candidate.copy()
                replacement["StartingLineup"] = (
                    starting_assignment
                )
                replacement["RosterGroup"] = "Hitter"

                hypothetical = roster.drop(
                    index=outgoing_index
                ).copy()

                hypothetical = pd.concat(
                    [
                        hypothetical,
                        replacement.to_frame().T,
                    ],
                    ignore_index=True,
                    sort=False,
                )

                # Preserve defensive depth.
                if not _coverage_is_preserved(
                    roster,
                    hypothetical,
                ):
                    continue

                # Preserve listed-position maximums.
                if not _listed_limits_are_valid(
                    hypothetical,
                    listed_group_limits,
                ):
                    continue

                # Preserve the variant limit.
                if (
                    variant_limit is not None
                    and variant_limit >= 0
                    and _variant_count(
                        hypothetical
                    ) > variant_limit
                ):
                    continue

                # Prefer the swap that sacrifices the least score.
                score_loss = (
                    outgoing_score
                    - candidate_score
                )

                swap_key = (
                    score_loss,
                    -candidate_score,
                    str(
                        candidate.get(
                            "PlayerName",
                            "",
                        )
                    ),
                )

                if (
                    best_swap is None
                    or swap_key < best_swap["key"]
                ):
                    best_swap = {
                        "key": swap_key,
                        "outgoing_index": outgoing_index,
                        "replacement": replacement,
                    }

        if best_swap is None:
            raise ValueError(
                f"Could not safely satisfy the minimum of "
                f"{minimum_required} L/S hitters. "
                f"The current roster contains {current_ls_count}, "
                f"but every possible swap would break defensive "
                f"coverage, a listed-position maximum, the variant "
                f"limit, or a starting-lineup assignment."
            )

        roster = roster.drop(
            index=best_swap["outgoing_index"]
        )

        roster = pd.concat(
            [
                roster,
                best_swap["replacement"]
                .to_frame()
                .T,
            ],
            ignore_index=True,
            sort=False,
        )

        current_ls_count = _count_ls_hitters(
            roster
        )

    return roster.reset_index(
        drop=True
    )

# ============================================================
# LEFT-HANDED PITCHER GUARDRAIL
# ============================================================

def _is_left_handed_pitcher(row: pd.Series) -> bool:
    """
    Return True when the card throws left-handed.

    Supported source values:
      2 / 2.0 / "2" -> left-handed
      L / "L"       -> left-handed
    """
    value = row.get("Throws", "")

    if value is None:
        return False

    text = str(value).strip().upper()

    if text.endswith(".0"):
        text = text[:-2]

    return text in {"2", "L"}


def _pitcher_role_score(
    df: pd.DataFrame,
    role: str,
) -> pd.Series:
    """
    Return the effective score used for the requested pitcher role.

    SP replacements use Score_TwoWay_SP when available, otherwise Score_SP.
    RP replacements use Score_TwoWay_P when available, otherwise Score_P.
    """
    if role == "SP":
        score_col = _score_sort_column(
            df,
            "Score_TwoWay_SP",
            "Score_SP",
        )
    else:
        score_col = _score_sort_column(
            df,
            "Score_TwoWay_P",
            "Score_P",
        )

    if score_col not in df.columns:
        return pd.Series(
            0.0,
            index=df.index,
            dtype=float,
        )

    return pd.to_numeric(
        df[score_col],
        errors="coerce",
    ).fillna(0.0)


def _count_left_pitchers(
    roster_df: pd.DataFrame,
) -> int:
    """
    Count left-handed cards selected into pitcher roles.

    Only PitcherSelectionRole values SP and RP count. A two-way card selected
    as a hitter therefore does not count, even if it throws left-handed.
    """
    if roster_df is None or roster_df.empty:
        return 0

    if "PitcherSelectionRole" not in roster_df.columns:
        return 0

    pitchers = roster_df[
        roster_df["PitcherSelectionRole"].isin(
            ["SP", "RP"]
        )
    ]

    return sum(
        _is_left_handed_pitcher(row)
        for _, row in pitchers.iterrows()
    )


def ensure_minimum_left_pitchers(
    roster_df: pd.DataFrame,
    candidate_df: pd.DataFrame,
    minimum_left_pitchers: int,
    variant_limit: int,
) -> pd.DataFrame:
    """
    Ensure the final roster contains at least the requested number of
    left-handed pitchers.

    A value of zero means handedness does not matter and the roster is
    returned unchanged.

    Only cards explicitly selected into SP or RP roles count. Hitters never
    count, including left-handed hitters and two-way cards selected as hitters.

    Every repair swap preserves:
      - total roster size
      - exact SP/RP slot counts
      - unique Card ID
      - unique player
      - pitcher-role eligibility
      - variant limit

    The valid swap with the smallest score loss is chosen each time.
    """
    try:
        minimum_required = int(
            minimum_left_pitchers
        )
    except (TypeError, ValueError):
        minimum_required = 0

    minimum_required = max(
        0,
        minimum_required,
    )

    if minimum_required == 0:
        return roster_df.copy()

    if roster_df is None or roster_df.empty:
        raise ValueError(
            "The minimum left-handed pitcher rule could not be applied "
            "because no roster was created."
        )

    roster = roster_df.copy().reset_index(
        drop=True
    )

    if "PitcherSelectionRole" not in roster.columns:
        raise ValueError(
            "The roster is missing its internal SP/RP selection labels."
        )

    pitcher_count = int(
        roster["PitcherSelectionRole"].isin(
            ["SP", "RP"]
        ).sum()
    )

    if minimum_required > pitcher_count:
        raise ValueError(
            f"The requested minimum of {minimum_required} left-handed "
            f"pitchers is impossible because the roster contains only "
            f"{pitcher_count} pitcher spots."
        )

    current_left_count = _count_left_pitchers(
        roster
    )

    if current_left_count >= minimum_required:
        return roster

    candidates = candidate_df.copy()

    numeric_cols = [
        "Score_SP",
        "Score_P",
        "Score_TwoWay_SP",
        "Score_TwoWay_P",
    ]

    candidates = _ensure_numeric_columns(
        candidates,
        numeric_cols,
    )

    roster = _ensure_numeric_columns(
        roster,
        numeric_cols,
    )

    if "PlayerName" not in candidates.columns:
        candidates["PlayerName"] = candidates.apply(
            get_player_name,
            axis=1,
        )

    if "PlayerName" not in roster.columns:
        roster["PlayerName"] = roster.apply(
            get_player_name,
            axis=1,
        )

    if "Throws" not in candidates.columns:
        candidates["Throws"] = ""

    while current_left_count < minimum_required:
        roster_ids = set(
            roster["Card ID"].tolist()
        )

        roster_players = set(
            roster["PlayerName"].tolist()
        )

        available_candidates = candidates[
            (~candidates["Card ID"].isin(roster_ids))
            & (
                ~candidates["PlayerName"]
                .isin(roster_players)
            )
        ].copy()

        available_candidates = available_candidates[
            available_candidates.apply(
                _is_left_handed_pitcher,
                axis=1,
            )
        ]

        if available_candidates.empty:
            raise ValueError(
                f"Could not satisfy the minimum of {minimum_required} "
                f"left-handed pitchers. The current roster contains "
                f"{current_left_count}, and no unused eligible left-handed "
                f"pitchers remain."
            )

        best_swap = None
        current_variant_count = _variant_count(
            roster
        )

        for role in ("SP", "RP"):
            outgoing_pool = roster[
                (roster["PitcherSelectionRole"] == role)
                & ~roster.apply(
                    _is_left_handed_pitcher,
                    axis=1,
                )
            ].copy()

            if outgoing_pool.empty:
                continue

            outgoing_scores = _pitcher_role_score(
                outgoing_pool,
                role,
            )

            candidate_scores = _pitcher_role_score(
                available_candidates,
                role,
            )

            role_candidates = available_candidates[
                candidate_scores > 0
            ].copy()

            if role_candidates.empty:
                continue

            role_candidates["_RoleScore"] = (
                candidate_scores.loc[
                    role_candidates.index
                ]
            )

            for outgoing_index, outgoing in (
                outgoing_pool.iterrows()
            ):
                outgoing_score = float(
                    outgoing_scores.loc[
                        outgoing_index
                    ]
                )

                for _, incoming in role_candidates.iterrows():
                    outgoing_variant = _is_variant_row(
                        outgoing
                    )
                    incoming_variant = _is_variant_row(
                        incoming
                    )

                    projected_variants = (
                        current_variant_count
                        - int(outgoing_variant)
                        + int(incoming_variant)
                    )

                    if (
                        variant_limit is not None
                        and variant_limit >= 0
                        and projected_variants > variant_limit
                    ):
                        continue

                    incoming_score = float(
                        incoming["_RoleScore"]
                    )

                    score_loss = (
                        outgoing_score
                        - incoming_score
                    )

                    swap_key = (
                        score_loss,
                        -incoming_score,
                        str(
                            incoming.get(
                                "PlayerName",
                                "",
                            )
                        ),
                    )

                    if (
                        best_swap is None
                        or swap_key < best_swap["key"]
                    ):
                        replacement = incoming.drop(
                            labels=["_RoleScore"],
                            errors="ignore",
                        ).copy()

                        replacement["RosterGroup"] = "Pitcher"
                        replacement["PitcherSelectionRole"] = role
                        replacement["StartingLineup"] = outgoing.get(
                            "StartingLineup",
                            "",
                        )

                        best_swap = {
                            "key": swap_key,
                            "outgoing_index": outgoing_index,
                            "replacement": replacement,
                        }

        if best_swap is None:
            raise ValueError(
                f"Could not safely satisfy the minimum of "
                f"{minimum_required} left-handed pitchers. "
                f"Every possible same-role swap would violate pitcher "
                f"eligibility, player uniqueness, or the variant limit."
            )

        outgoing_index = best_swap[
            "outgoing_index"
        ]

        replacement = best_swap[
            "replacement"
        ]

        for col in replacement.index:
            if col not in roster.columns:
                roster[col] = ""

        roster.loc[outgoing_index] = replacement.reindex(
            roster.columns
        )

        current_left_count = _count_left_pitchers(
            roster
        )

    return roster.reset_index(
        drop=True
    )
