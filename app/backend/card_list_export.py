# app/backend/card_list_export.py

import os
import sqlite3
from pathlib import Path
from datetime import datetime
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]   # the real project root

DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "perfect_teammate.db"
EXPORT_PATH = DATA_DIR / "view_card_list.xlsx"


# ======================================================================
#   INTERNAL HELPERS
# ======================================================================

def _get_variant_card_ids(db_path: Path = DB_PATH) -> set:
    """Return set of card_id values in variant_entries."""
    if not db_path.exists():
        return set()

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT card_id FROM variant_entries")
        return {str(r[0]) for r in cur.fetchall() if r[0] is not None}
    finally:
        conn.close()


def _map_position(row) -> str:
    """
    Final mapping with alphabetical prefixes.
    Pitchers:
        11 -> (A) Starting Pitcher
        12 -> (B) Relief Pitcher
        13 -> (C) Closer
    Non-Pitchers:
        2  -> (D) Catcher
        3  -> (E) First Base
        4  -> (F) Second Base
        5  -> (G) Third Base
        6  -> (H) Shortstop
        7  -> (I) Left Field
        8  -> (J) Center Field
        9  -> (K) Right Field
        10 -> (L) Designated Hitter
    """
    pos = row.get("Position")
    role = row.get("Pitcher Role")

    if pd.isna(pos):
        return ""

    try:
        pos = int(pos)
    except Exception:
        return ""

    # Pitcher (Position == 1)
    if pos == 1:
        try:
            role = int(role)
        except Exception:
            return ""
        pitcher_map = {
            11: "(A) Starting Pitcher",
            12: "(B) Relief Pitcher",
            13: "(C) Closer",
        }
        return pitcher_map.get(role, "")

    non_pitcher_map = {
        2: "(D) Catcher",
        3: "(E) First Base",
        4: "(F) Second Base",
        5: "(G) Third Base",
        6: "(H) Shortstop",
        7: "(I) Left Field",
        8: "(J) Center Field",
        9: "(K) Right Field",
        10: "(L) Designated Hitter",
    }
    return non_pitcher_map.get(pos, "")


def _map_bats(value) -> str:
    if pd.isna(value):
        return ""
    try:
        v = int(value)
    except Exception:
        return ""
    return {1: "R", 2: "L", 3: "S"}.get(v, "")


def _map_throws(value) -> str:
    if pd.isna(value):
        return ""
    try:
        v = int(value)
    except Exception:
        return ""
    return {1: "R", 2: "L"}.get(v, "")


def _map_card_type(value) -> str:
    if pd.isna(value):
        return ""
    try:
        v = int(value)
    except Exception:
        return ""
    return {
        1: "(A) MLB Live Card",
        2: "(B) Negro League",
        3: "(C) Rookie",
        4: "(D) All-Time Legend",
        5: "(E) Historical All-Time",
        6: "(F) Future Legend",
        7: "(G) Snapshot",
        8: "(H) Unsung Heroes",
        9: "(I) Hardware Heroes",
        10: "(J) Veteran Presence",
    }.get(v, "")


def _build_eligible_positions(row) -> str:
    mapping = [
        ("Score_C", "C"),
        ("Score_1B", "1B"),
        ("Score_2B", "2B"),
        ("Score_3B", "3B"),
        ("Score_SS", "SS"),
        ("Score_LF", "LF"),
        ("Score_CF", "CF"),
        ("Score_RF", "RF"),
        ("Score_DH", "DH"),
        ("Score_SP", "SP"),
        ("Score_P", "P"),
    ]
    positions = []
    for col, label in mapping:
        try:
            if float(row.get(col, 0)) > 0:
                positions.append(label)
        except Exception:
            pass

    if not positions:
        return ""

    # DH special rule
    if "DH" in positions and len(positions) > 1:
        positions = [p for p in positions if p != "DH"]

    return ", ".join(positions)


def _excel_col_letter(idx: int) -> str:
    idx += 1
    letters = []
    while idx:
        idx, remainder = divmod(idx - 1, 26)
        letters.append(chr(65 + remainder))
    return "".join(reversed(letters))


# ======================================================================
#   PREP DATAFRAME
# ======================================================================

def prepare_cardlist_dataframe(scored_df: pd.DataFrame,
                               db_path: Path = DB_PATH) -> pd.DataFrame:

    if scored_df is None or scored_df.empty:
        return pd.DataFrame()

    df = scored_df.copy()

    # Owned
    raw_owned = df.get("owned", df.get("Owned", 0))
    owned_col = raw_owned.apply(lambda v: "Yes" if float(v) >= 0.5 else "No")

    # Names
    last_name = df.get("LastName", df.get("Last Last Name", df.get("Last Name", "")))
    first_name = df.get("FirstName", df.get("First Name", ""))

    # Card Value
    if "Card Value" in df.columns:
        card_value = df["Card Value"]
    elif "TotalScore" in df.columns:
        card_value = df["TotalScore"]
    else:
        raise KeyError("Need 'Card Value' or 'TotalScore' in scored_df.")

    # Position / Bats / Throws / Card Type / Year
    position = df.apply(_map_position, axis=1)
    bats = df["Bats"].apply(_map_bats) if "Bats" in df.columns else ""
    throws = df["Throws"].apply(_map_throws) if "Throws" in df.columns else ""
    card_type = df["Card Type"].apply(_map_card_type) if "Card Type" in df.columns else ""
    year = df.get("Year", "")

    # Score columns
    score_cols = [
        "Score_C","Score_1B","Score_2B","Score_3B","Score_SS",
        "Score_LF","Score_CF","Score_RF","Score_DH","Score_SP","Score_P"
    ]
    scores = {col: df.get(col, 0.0) for col in score_cols}

    eligible_positions = df.assign(**scores).apply(_build_eligible_positions, axis=1)

    # Variant
    cid_col = None
    for c in ["Card ID", "CardID", "card_id"]:
        if c in df.columns:
            cid_col = c
            break
    if cid_col is None:
        raise KeyError("Need a 'Card ID' column.")

    card_id = df[cid_col].astype(str)
    variant_ids = _get_variant_card_ids(db_path)
    variant = card_id.apply(lambda cid: "Yes" if cid in variant_ids else "No")

    # Final DF
    clean_df = pd.DataFrame({
        "Owned": owned_col,
        "Last Name": last_name,
        "First Name": first_name,
        "Card Value": card_value,
        "Position": position,
        "Bats": bats,
        "Throws": throws,
        "Card Type": card_type,
        "Year": year,
        **scores,
        "Eligible Positions": eligible_positions,
        "Variant": variant,
        "Card ID": card_id,
    })

    return clean_df.sort_values(
        by=["Card Value", "Last Name"],
        ascending=[False, True],
        kind="mergesort"
    ).reset_index(drop=True)


# ======================================================================
#   EXPORT — DARK THEME + TITLE BAR + TIER COLORS + AUTO-FIT
# ======================================================================

def export_card_list_to_excel(scored_df: pd.DataFrame,
                              export_path: Path = EXPORT_PATH,
                              db_path: Path = DB_PATH):

    if scored_df is None or scored_df.empty:
        raise ValueError("No scored card data available.")

    clean_df = prepare_cardlist_dataframe(scored_df, db_path=db_path)
    if clean_df.empty:
        raise ValueError("Prepared card list is empty.")

    export_path.parent.mkdir(parents=True, exist_ok=True)

    # Layout:
    # Row 1 = Title bar (merged across all columns)
    # Row 2 = Header row
    # Row 3+ = Data rows
    title_row = 0
    header_row = 1
    start_row = 2

    with pd.ExcelWriter(export_path, engine="xlsxwriter") as writer:
        sheet = "Card List"
        clean_df.to_excel(
            writer,
            sheet_name=sheet,
            startrow=start_row,
            startcol=0,
            index=False,
            header=False     # <-- stop pandas from writing header row
        )


        workbook = writer.book
        ws = writer.sheets[sheet]

        # ============================================================
        # DARK THEME STYLES
        # ============================================================
        body_bg = "#1E1E1E"
        header_bg = "#263238"
        header_border = "#37474F"
        default_font_color = "#FFA726"

        title_fmt = workbook.add_format({
            "bg_color": "#111111",
            "font_color": "#FFFFFF",
            "bold": True,
            "align": "left",
            "valign": "vcenter",
            "font_size": 14,
        })

        header_fmt = workbook.add_format({
            "bg_color": header_bg,
            "font_color": "#FFFFFF",
            "align": "center",
            "valign": "vcenter",
            "bottom": 1,
            "bottom_color": header_border,
            "bold": True
        })

        center_fmt = workbook.add_format({
            "bg_color": body_bg,
            "font_color": default_font_color,
            "align": "center",
            "valign": "vcenter",
        })

        # ============================================================
        # TITLE BAR (MERGED)
        # ============================================================
        ncols = len(clean_df.columns)
        profile = "Default"   # can update if you add multiple profiles
        card_count = len(clean_df)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        title_text = (
            f"Perfect Teammate – Card List Export    |    "
            f"Cards: {card_count:,}    |    "
            f"Profile: {profile}    |    "
            f"Exported: {timestamp}"
        )

        ws.merge_range(
            title_row,
            0,
            title_row,
            ncols - 1,
            title_text,
            title_fmt
        )
        ws.set_row(title_row, 24)

        # ============================================================
        # HEADER ROW (explicit formatting)
        # ============================================================
        for col_idx, col_name in enumerate(clean_df.columns):
            ws.write(header_row, col_idx, col_name, header_fmt)

        # ============================================================
        # APPLY BODY FORMAT
        # ============================================================
        nrows = len(clean_df)
        for r in range(start_row, start_row + nrows):
            ws.set_row(r, None, center_fmt)

        # ============================================================
        # TABLE CREATION
        # ============================================================
        table_range = (
            f"A{header_row+1}:{_excel_col_letter(ncols-1)}{start_row+nrows}"
        )

        ws.add_table(table_range, {
            "name": "CardListTable",
            "columns": [{"header": col} for col in clean_df.columns],
            "style": None
        })

        # ============================================================
        # CONDITIONAL FORMATTING (tier colors)
        # ============================================================
        cv_col = clean_df.columns.get_loc("Card Value")
        cv_letter = _excel_col_letter(cv_col)

        excel_data_start = start_row + 1
        excel_data_end = start_row + nrows

        full_range = f"A{excel_data_start}:{_excel_col_letter(ncols - 1)}{excel_data_end}"

        tier_rules = [
            (">=100", "#b27bff"),
            (">=90", "#389ECC"),
            (">=80", "#BEBA28"),
            (">=70", "#A6A6A6"),
            (">=60", "#A8733E"),
            (">=40", "#808080"),
        ]

        for logic, color in tier_rules:
            fmt = workbook.add_format({
                "font_color": color,
                "align": "center",
            })
            formula = f"=${cv_letter}{excel_data_start}{logic}"
            ws.conditional_format(full_range, {
                "type": "formula",
                "criteria": formula,
                "format": fmt
            })

        # ============================================================
        # AUTO-FIT COLUMNS
        # ============================================================
        for col_idx, col_name in enumerate(clean_df.columns):
            max_len = max(
                len(str(col_name)),
                *(len(str(v)) for v in clean_df.iloc[:, col_idx])
            )
            ws.set_column(col_idx, col_idx, max_len + 3, center_fmt)

        # ============================================================
        # FREEZE PANES (below title + header)
        # ============================================================
        ws.freeze_panes(start_row, 0)

    # Try opening automatically
    try:
        os.startfile(str(export_path))
    except Exception:
        pass
