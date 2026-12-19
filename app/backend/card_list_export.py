# app/backend/card_list_export.py

import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from app.backend.variant_entries import DB_PATH, normalize_variant_level


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
EXPORT_PATH = DATA_DIR / "view_card_list.xlsx"


# ======================================================================
# INTERNAL HELPERS
# ======================================================================

def _normalize_card_id(value) -> str:
    """
    Normalize card IDs so database values and DataFrame values compare
    consistently.

    This prevents values such as 12345 and 12345.0 from being treated as
    different card IDs.
    """
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass

    text = str(value).strip()

    if text.lower() in {"", "none", "nan"}:
        return ""

    if text.endswith(".0"):
        possible_integer = text[:-2]

        if possible_integer.lstrip("-").isdigit():
            return possible_integer

    return text


def _find_sqlite_column(
    conn: sqlite3.Connection,
    table_name: str,
    candidates: list[str],
) -> str | None:
    """
    Return the actual SQLite column name matching one of the supplied
    candidate names.

    Matching ignores spaces, underscores, hyphens, and capitalization.
    """
    cursor = conn.execute(
        f'PRAGMA table_info("{table_name}")'
    )
    table_info = cursor.fetchall()

    if not table_info:
        return None

    actual_columns = [
        str(row[1])
        for row in table_info
    ]

    def normalize_column_name(name: str) -> str:
        return (
            str(name)
            .strip()
            .lower()
            .replace(" ", "")
            .replace("_", "")
            .replace("-", "")
        )

    normalized_actual = {
        normalize_column_name(column): column
        for column in actual_columns
    }

    for candidate in candidates:
        match = normalized_actual.get(
            normalize_column_name(candidate)
        )

        if match is not None:
            return match

    return None


def _get_variant_card_ids(
    db_path: Path = DB_PATH,
) -> set[str]:
    """
    Return normalized card IDs stored in variant_entries.

    The variant table has used different Card ID column spellings during
    development, so the database schema is inspected instead of assuming
    the column is named card_id.
    """
    if not db_path.exists():
        return set()

    try:
        with sqlite3.connect(db_path) as conn:
            card_id_column = _find_sqlite_column(
                conn,
                "variant_entries",
                [
                    "card_id",
                    "Card ID",
                    "CardID",
                ],
            )

            if card_id_column is None:
                return set()

            level_column = _find_sqlite_column(conn, "variant_entries", ["level", "variant"])
            if level_column is None:
                return set()
            query = (
                f'SELECT "{card_id_column}", "{level_column}" '
                'FROM "variant_entries"'
            )

            cursor = conn.execute(query)

            return {
                normalized
                for row in cursor.fetchall()
                if row and normalize_variant_level(row[1]) != "None"
                for normalized in [
                    _normalize_card_id(row[0])
                ]
                if normalized
            }

    except sqlite3.Error as exc:
        print(
            "Warning: could not load variant card IDs:",
            exc,
        )
        return set()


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
        value = int(value)
    except Exception:
        return ""

    return {
        1: "R",
        2: "L",
        3: "S",
    }.get(value, "")


def _map_throws(value) -> str:
    if pd.isna(value):
        return ""

    try:
        value = int(value)
    except Exception:
        return ""

    return {
        1: "R",
        2: "L",
    }.get(value, "")


def _map_card_type(value) -> str:
    if pd.isna(value):
        return ""

    try:
        value = int(value)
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
    }.get(value, "")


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

    for column, label in mapping:
        try:
            if float(row.get(column, 0)) > 0:
                positions.append(label)
        except Exception:
            pass

    if not positions:
        return ""

    if "DH" in positions and len(positions) > 1:
        positions = [
            position
            for position in positions
            if position != "DH"
        ]

    return ", ".join(positions)


def _excel_col_letter(idx: int) -> str:
    idx += 1
    letters = []

    while idx:
        idx, remainder = divmod(idx - 1, 26)
        letters.append(
            chr(65 + remainder)
        )

    return "".join(
        reversed(letters)
    )


def _get_dataframe_column(
    df: pd.DataFrame,
    candidates: list[str],
    default="",
):
    """
    Return the first matching DataFrame column from the supplied list.
    """
    for candidate in candidates:
        if candidate in df.columns:
            return df[candidate]

    if isinstance(default, pd.Series):
        return default

    return pd.Series(
        [default] * len(df),
        index=df.index,
    )


# ======================================================================
# PREP DATAFRAME
# ======================================================================

def prepare_cardlist_dataframe(
    scored_df: pd.DataFrame,
    db_path: Path = DB_PATH,
) -> pd.DataFrame:
    if scored_df is None or scored_df.empty:
        return pd.DataFrame()

    df = scored_df.copy()

    # --------------------------------------------------------------
    # Owned
    # --------------------------------------------------------------
    raw_owned = _get_dataframe_column(
        df,
        [
            "owned",
            "Owned",
        ],
        default=0,
    )

    def format_owned(value) -> str:
        try:
            return (
                "Yes"
                if float(value) >= 0.5
                else "No"
            )
        except Exception:
            return "No"

    owned_col = raw_owned.apply(
        format_owned
    )

    # --------------------------------------------------------------
    # Names
    # --------------------------------------------------------------
    last_name = _get_dataframe_column(
        df,
        [
            "LastName",
            "Last Last Name",
            "Last Name",
        ],
    )

    first_name = _get_dataframe_column(
        df,
        [
            "FirstName",
            "First Name",
        ],
    )

    # --------------------------------------------------------------
    # Card Value
    # --------------------------------------------------------------
    if "Card Value" in df.columns:
        raw_card_value = df["Card Value"]

    elif "TotalScore" in df.columns:
        raw_card_value = df["TotalScore"]

    else:
        raise KeyError(
            "Need 'Card Value' or 'TotalScore' "
            "in scored_df."
        )

    # Export Card Value as a true numeric Excel value so filtering and
    # largest-to-smallest sorting work correctly.
    card_value = pd.to_numeric(
        raw_card_value,
        errors="coerce",
    ).fillna(0)

    if (
        card_value
        .mod(1)
        .eq(0)
        .all()
    ):
        card_value = card_value.astype(int)

    # --------------------------------------------------------------
    # Position / Bats / Throws / Card Type / Year
    # --------------------------------------------------------------
    position = df.apply(
        _map_position,
        axis=1,
    )

    if "Bats" in df.columns:
        bats = df["Bats"].apply(
            _map_bats
        )
    else:
        bats = pd.Series(
            [""] * len(df),
            index=df.index,
        )

    if "Throws" in df.columns:
        throws = df["Throws"].apply(
            _map_throws
        )
    else:
        throws = pd.Series(
            [""] * len(df),
            index=df.index,
        )

    if "Card Type" in df.columns:
        card_type = df["Card Type"].apply(
            _map_card_type
        )
    else:
        card_type = pd.Series(
            [""] * len(df),
            index=df.index,
        )

    raw_year = _get_dataframe_column(
        df,
        ["Year"],
    )

    # Export Year as a true numeric Excel value so chronological sorting
    # works correctly.
    year = pd.to_numeric(
        raw_year,
        errors="coerce",
    ).fillna(0)

    if (
        year
        .mod(1)
        .eq(0)
        .all()
    ):
        year = year.astype(int)

    # --------------------------------------------------------------
    # Score columns
    # --------------------------------------------------------------
    score_cols = [
        "Score_C",
        "Score_1B",
        "Score_2B",
        "Score_3B",
        "Score_SS",
        "Score_LF",
        "Score_CF",
        "Score_RF",
        "Score_DH",
        "Score_SP",
        "Score_P",
    ]

    scores = {
        column: (
            df[column]
            if column in df.columns
            else pd.Series(
                [0.0] * len(df),
                index=df.index,
            )
        )
        for column in score_cols
    }

    eligible_positions = (
        df.assign(**scores)
        .apply(
            _build_eligible_positions,
            axis=1,
        )
    )

    # --------------------------------------------------------------
    # Card ID and Variant
    # --------------------------------------------------------------
    card_id_column = None

    for candidate in [
        "Card ID",
        "CardID",
        "card_id",
    ]:
        if candidate in df.columns:
            card_id_column = candidate
            break

    if card_id_column is None:
        raise KeyError(
            "Need a 'Card ID' column."
        )

    card_id = df[card_id_column].apply(
        _normalize_card_id
    )

    if "Level" in df.columns:
        variant = df["Level"].map(normalize_variant_level).map(
            lambda level: "Yes" if level != "None" else "No"
        )
    else:
        variant_ids = _get_variant_card_ids(db_path)
        variant = card_id.map(lambda value: "Yes" if value in variant_ids else "No")

    # --------------------------------------------------------------
    # Final DataFrame
    # --------------------------------------------------------------
    clean_df = pd.DataFrame(
        {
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
        }
    )

    return (
        clean_df
        .sort_values(
            by=[
                "Card Value",
                "Last Name",
            ],
            ascending=[
                False,
                True,
            ],
            kind="mergesort",
        )
        .reset_index(drop=True)
    )


# ======================================================================
# EXPORT - DARK THEME + TITLE BAR + TIER COLORS + AUTO-FIT
# ======================================================================

def export_card_list_to_excel(
    scored_df: pd.DataFrame,
    export_path: Path = EXPORT_PATH,
    db_path: Path = DB_PATH,
):
    if scored_df is None or scored_df.empty:
        raise ValueError(
            "No scored card data available."
        )

    clean_df = prepare_cardlist_dataframe(
        scored_df,
        db_path=db_path,
    )

    if clean_df.empty:
        raise ValueError(
            "Prepared card list is empty."
        )

    export_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Row 1 = title bar
    # Row 2 = column headers
    # Row 3+ = data
    title_row = 0
    header_row = 1
    start_row = 2

    with pd.ExcelWriter(
        export_path,
        engine="xlsxwriter",
    ) as writer:
        sheet = "Card List"

        clean_df.to_excel(
            writer,
            sheet_name=sheet,
            startrow=start_row,
            startcol=0,
            index=False,
            header=False,
        )

        workbook = writer.book
        worksheet = writer.sheets[sheet]

        # ----------------------------------------------------------
        # Dark theme styles
        # ----------------------------------------------------------
        body_bg = "#1E1E1E"
        header_bg = "#263238"
        header_border = "#37474F"
        default_font_color = "#FFA726"

        title_format = workbook.add_format(
            {
                "bg_color": "#111111",
                "font_color": "#FFFFFF",
                "bold": True,
                "align": "left",
                "valign": "vcenter",
                "font_size": 14,
            }
        )

        header_format = workbook.add_format(
            {
                "bg_color": header_bg,
                "font_color": "#FFFFFF",
                "align": "center",
                "valign": "vcenter",
                "bottom": 1,
                "bottom_color": header_border,
                "bold": True,
            }
        )

        center_format = workbook.add_format(
            {
                "bg_color": body_bg,
                "font_color": default_font_color,
                "align": "center",
                "valign": "vcenter",
            }
        )

        # ----------------------------------------------------------
        # Title bar
        # ----------------------------------------------------------
        column_count = len(
            clean_df.columns
        )
        profile = "Default"
        card_count = len(clean_df)
        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M"
        )

        title_text = (
            "Perfect Teammate - Card List Export"
            "    |    "
            f"Cards: {card_count:,}"
            "    |    "
            f"Profile: {profile}"
            "    |    "
            f"Exported: {timestamp}"
        )

        worksheet.merge_range(
            title_row,
            0,
            title_row,
            column_count - 1,
            title_text,
            title_format,
        )

        worksheet.set_row(
            title_row,
            24,
        )

        # ----------------------------------------------------------
        # Header row
        # ----------------------------------------------------------
        for column_index, column_name in enumerate(
            clean_df.columns
        ):
            worksheet.write(
                header_row,
                column_index,
                column_name,
                header_format,
            )

        # ----------------------------------------------------------
        # Body formatting
        # ----------------------------------------------------------
        row_count = len(clean_df)

        for row_index in range(
            start_row,
            start_row + row_count,
        ):
            worksheet.set_row(
                row_index,
                None,
                center_format,
            )

        # ----------------------------------------------------------
        # Excel table
        # ----------------------------------------------------------
        table_range = (
            f"A{header_row + 1}:"
            f"{_excel_col_letter(column_count - 1)}"
            f"{start_row + row_count}"
        )

        worksheet.add_table(
            table_range,
            {
                "name": "CardListTable",
                "columns": [
                    {"header": column}
                    for column in clean_df.columns
                ],
                "style": None,
            },
        )

        # ----------------------------------------------------------
        # Tier colors
        # ----------------------------------------------------------
        card_value_column = (
            clean_df.columns.get_loc(
                "Card Value"
            )
        )

        card_value_letter = _excel_col_letter(
            card_value_column
        )

        excel_data_start = start_row + 1
        excel_data_end = start_row + row_count

        full_range = (
            f"A{excel_data_start}:"
            f"{_excel_col_letter(column_count - 1)}"
            f"{excel_data_end}"
        )

        numeric_card_value = (
            f"IFERROR(VALUE(${card_value_letter}"
            f"{excel_data_start}),0)"
        )

        tier_rules = [
            (
                f"={numeric_card_value}>=100",
                "#B27BFF",
            ),
            (
                f"=AND({numeric_card_value}>=90,"
                f"{numeric_card_value}<100)",
                "#389ECC",
            ),
            (
                f"=AND({numeric_card_value}>=80,"
                f"{numeric_card_value}<90)",
                "#BEBA28",
            ),
            (
                f"=AND({numeric_card_value}>=70,"
                f"{numeric_card_value}<80)",
                "#A6A6A6",
            ),
            (
                f"=AND({numeric_card_value}>=60,"
                f"{numeric_card_value}<70)",
                "#A8733E",
            ),
            (
                f"=AND({numeric_card_value}>=40,"
                f"{numeric_card_value}<60)",
                "#808080",
            ),
        ]

        for formula, font_color in tier_rules:
            tier_format = workbook.add_format(
                {
                    "font_color": font_color,
                    "align": "center",
                }
            )

            worksheet.conditional_format(
                full_range,
                {
                    "type": "formula",
                    "criteria": formula,
                    "format": tier_format,
                    "stop_if_true": True,
                },
            )

        # ----------------------------------------------------------
        # Auto-fit columns
        # ----------------------------------------------------------
        for column_index, column_name in enumerate(
            clean_df.columns
        ):
            value_lengths = [
                len(str(value))
                for value in clean_df.iloc[
                    :,
                    column_index,
                ]
            ]

            max_length = max(
                [len(str(column_name))]
                + value_lengths
            )

            worksheet.set_column(
                column_index,
                column_index,
                max_length + 3,
                center_format,
            )

        # ----------------------------------------------------------
        # Freeze panes
        # ----------------------------------------------------------
        worksheet.freeze_panes(
            start_row,
            0,
        )

    try:
        os.startfile(
            str(export_path)
        )
    except Exception:
        pass