"""
Shared Excel exporter for Perfect Teammate roster results.

Supports both Regular and Cap roster exports.

Workbook structure:
    1. Roster Entry
       - Pitchers first, sorted by card value descending
       - Hitters second, sorted by card value descending
       - Clean columns for entering a roster into OOTP

    2. Roster Details
       - Full dataframe contents for auditing

    3. Summary
       - Roster type, counts, handedness, variants
       - Cap summary values when available
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


# ---------------------------------------------------------------------------
# NORMALIZATION HELPERS
# ---------------------------------------------------------------------------

def _clean_text(value: Any) -> str:
    """
    Convert blank, None, and NaN-like values to an empty string.
    """
    if value is None:
        return ""

    text = str(value).strip()

    if text.casefold() in {
        "",
        "none",
        "nan",
        "null",
    }:
        return ""

    return text


def _safe_int(
    value: Any,
    default: int = 0,
) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _is_variant_value(value: Any) -> bool:
    """
    Return True when Level contains a real variant value.
    """
    return bool(_clean_text(value))


def _is_pitcher_position(value: Any) -> bool:
    """
    Identify pitcher rows from the formatted PositionLabel field.

    Supported examples:
        SP
        RP
        P
        (A) Starting Pitcher
        (B) Relief Pitcher
        (C) Closer
    """
    text = _clean_text(value).upper()

    if text in {
        "SP",
        "RP",
        "P",
    }:
        return True

    pitcher_terms = (
        "STARTING PITCHER",
        "RELIEF PITCHER",
        "CLOSER",
    )

    return any(
        term in text
        for term in pitcher_terms
    )


def _normalize_hand(value: Any) -> str:
    """
    Normalize OOTP hand codes and display values.
    """
    text = _clean_text(value).upper()

    if text.endswith(".0"):
        text = text[:-2]

    return {
        "1": "R",
        "2": "L",
        "3": "S",
        "R": "R",
        "L": "L",
        "S": "S",
    }.get(text, text)


def _first_existing_value(
    row: pd.Series,
    *column_names: str,
) -> Any:
    """
    Return the first existing column value from a row.
    """
    for column_name in column_names:
        if column_name in row.index:
            return row.get(column_name)

    return ""


# ---------------------------------------------------------------------------
# DATAFRAME PREPARATION
# ---------------------------------------------------------------------------

def _prepare_roster_entry(
    roster_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Build the user-facing OOTP roster-entry table.
    """
    if roster_df is None or roster_df.empty:
        return pd.DataFrame(
            columns=[
                "Group",
                "Role / Position",
                "Player",
                "Card Value",
                "Card ID",
                "Variant",
                "Lineup Position",
                "Bats",
                "Throws",
                "Eligible Positions",
            ]
        )

    rows = []

    for _, row in roster_df.iterrows():
        position = _clean_text(
            _first_existing_value(
                row,
                "PositionLabel",
                "TeamRole",
                "Position",
            )
        )

        first_name = _clean_text(
            _first_existing_value(
                row,
                "FirstName",
                "First Name",
            )
        )

        last_name = _clean_text(
            _first_existing_value(
                row,
                "LastName",
                "Last Name",
            )
        )

        player_name = " ".join(
            part
            for part in [
                first_name,
                last_name,
            ]
            if part
        ).strip()

        card_value = _safe_int(
            _first_existing_value(
                row,
                "CardValue",
                "Card Value",
            )
        )

        card_id = _clean_text(
            _first_existing_value(
                row,
                "Card ID",
                "CardID",
            )
        )

        level = _clean_text(
            _first_existing_value(
                row,
                "Level",
                "Variant",
            )
        )

        variant_display = (
            level
            if level
            else ""
        )

        lineup_position = _clean_text(
            _first_existing_value(
                row,
                "StartingLineup",
                "LineupPos",
                "Starting Lineup",
            )
        )

        bats = _normalize_hand(
            _first_existing_value(
                row,
                "BatsDisplay",
                "Bats",
            )
        )

        throws = _normalize_hand(
            _first_existing_value(
                row,
                "ThrowsDisplay",
                "Throws",
            )
        )

        eligible_positions = _clean_text(
            _first_existing_value(
                row,
                "EligiblePositions",
                "Eligible Positions",
            )
        )

        team_role = _clean_text(row.get("TeamRole")).upper()
        is_pitcher = (
            team_role in {"SP", "RP"} if team_role
            else _is_pitcher_position(position)
        )
        group = "Pitchers" if is_pitcher else "Hitters"

        rows.append(
            {
                "Group": group,
                "Role / Position": position,
                "Player": player_name,
                "Card Value": card_value,
                "Card ID": card_id,
                "Variant": variant_display,
                "Lineup Position": lineup_position,
                "Bats": bats,
                "Throws": throws,
                "Eligible Positions": eligible_positions,
            }
        )

    out = pd.DataFrame(rows)

    out["_GroupSort"] = out["Group"].map(
        {
            "Pitchers": 0,
            "Hitters": 1,
        }
    ).fillna(9)

    out = (
        out.sort_values(
            by=[
                "_GroupSort",
                "Card Value",
                "Player",
            ],
            ascending=[
                True,
                False,
                True,
            ],
        )
        .drop(columns=["_GroupSort"])
        .reset_index(drop=True)
    )

    return out


def _build_summary_data(
    roster_df: pd.DataFrame,
    roster_type: str,
    summary: Optional[Dict[str, Any]],
) -> list[tuple[str, Any]]:
    """
    Build summary key/value rows for the Summary worksheet.
    """
    summary = summary or {}

    roster_count = (
        len(roster_df)
        if roster_df is not None
        else 0
    )

    pitcher_count = 0
    hitter_count = 0
    variant_count = 0
    left_pitcher_count = 0
    ls_hitter_count = 0

    if roster_df is not None and not roster_df.empty:
        for _, row in roster_df.iterrows():
            position = _first_existing_value(
                row,
                "PositionLabel",
                "TeamRole",
                "Position",
            )

            team_role = _clean_text(row.get("TeamRole")).upper()
            is_pitcher = (
                team_role in {"SP", "RP"} if team_role
                else _is_pitcher_position(position)
            )

            if is_pitcher:
                pitcher_count += 1

                throws = _normalize_hand(
                    _first_existing_value(
                        row,
                        "ThrowsDisplay",
                        "Throws",
                    )
                )

                if throws == "L":
                    left_pitcher_count += 1

            else:
                hitter_count += 1

                bats = _normalize_hand(
                    _first_existing_value(
                        row,
                        "BatsDisplay",
                        "Bats",
                    )
                )

                if bats in {"L", "S"}:
                    ls_hitter_count += 1

            level = _first_existing_value(
                row,
                "Level",
                "Variant",
            )

            if _is_variant_value(level):
                variant_count += 1

    values: list[tuple[str, Any]] = [
        ("Roster Type", roster_type),
        ("Roster Size", roster_count),
        ("Pitchers", summary.get("num_pitchers", pitcher_count)),
        ("Hitters", hitter_count),
        ("Variants", summary.get("num_variants", variant_count)),
        (
            "Left-Handed Pitchers",
            summary.get(
                "num_left_pitchers",
                left_pitcher_count,
            ),
        ),
        (
            "Left/Switch Hitters",
            summary.get(
                "num_ls_hitters",
                ls_hitter_count,
            ),
        ),
    ]

    if summary:
        optional_summary_fields = [
            ("Team Score", "total_score"),
            ("Total Salary", "total_value"),
            ("Salary Cap", "cap"),
            ("Cap Used %", "cap_used_pct"),
            ("Starting Pitchers", "num_SP"),
            ("Relief Pitchers", "num_RP"),
            ("Variant Limit", "variant_limit"),
            (
                "Minimum L/S Hitters",
                "minimum_ls_hitters",
            ),
            (
                "Minimum Left-Handed Pitchers",
                "minimum_left_pitchers",
            ),
            (
                "Two-Way Value %",
                "two_way_value_percent",
            ),
            ("Strictness", "strictness"),
        ]

        for label, key in optional_summary_fields:
            if key in summary:
                values.append(
                    (
                        label,
                        summary.get(key),
                    )
                )

        role_salary = summary.get(
            "role_salary"
        )

        if isinstance(role_salary, dict):
            values.extend(
                [
                    (
                        "Lineup Salary",
                        role_salary.get("hitters", 0),
                    ),
                    (
                        "SP Salary",
                        role_salary.get("SP", 0),
                    ),
                    (
                        "RP Salary",
                        role_salary.get("RP", 0),
                    ),
                    (
                        "Bench Salary",
                        role_salary.get("bench", 0),
                    ),
                ]
            )

    return values


# ---------------------------------------------------------------------------
# EXCEL FORMATTING
# ---------------------------------------------------------------------------

def _write_dataframe_sheet(
    workbook: Workbook,
    sheet_name: str,
    df: pd.DataFrame,
) -> None:
    """
    Write a dataframe to a styled worksheet.
    """
    worksheet = workbook.create_sheet(
        title=sheet_name
    )

    if df is None:
        df = pd.DataFrame()

    headers = list(df.columns)

    for column_index, header in enumerate(
        headers,
        start=1,
    ):
        cell = worksheet.cell(
            row=1,
            column=column_index,
            value=header,
        )

        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="1F4E78",
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    for row_index, row_values in enumerate(
        df.itertuples(
            index=False,
            name=None,
        ),
        start=2,
    ):
        for column_index, value in enumerate(
            row_values,
            start=1,
        ):
            if pd.isna(value):
                value = ""

            worksheet.cell(
                row=row_index,
                column=column_index,
                value=value,
            )

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = (
        worksheet.dimensions
    )

    for column_index, header in enumerate(
        headers,
        start=1,
    ):
        max_length = len(str(header))

        for row_index in range(
            2,
            worksheet.max_row + 1,
        ):
            value = worksheet.cell(
                row=row_index,
                column=column_index,
            ).value

            max_length = max(
                max_length,
                len(str(value or "")),
            )

        worksheet.column_dimensions[
            get_column_letter(column_index)
        ].width = min(
            max_length + 2,
            45,
        )


def _write_summary_sheet(
    workbook: Workbook,
    summary_rows: list[tuple[str, Any]],
) -> None:
    """
    Write summary key/value data.
    """
    worksheet = workbook.create_sheet(
        title="Summary"
    )

    worksheet["A1"] = "Perfect Teammate Roster Export"
    worksheet["A1"].font = Font(
        size=16,
        bold=True,
    )

    worksheet.merge_cells(
        "A1:B1"
    )

    worksheet["A1"].alignment = Alignment(
        horizontal="center"
    )

    worksheet["A3"] = "Item"
    worksheet["B3"] = "Value"

    for cell in (
        worksheet["A3"],
        worksheet["B3"],
    ):
        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="1F4E78",
        )

    for row_index, (
        label,
        value,
    ) in enumerate(
        summary_rows,
        start=4,
    ):
        worksheet.cell(
            row=row_index,
            column=1,
            value=label,
        )

        worksheet.cell(
            row=row_index,
            column=2,
            value=value,
        )

    worksheet.column_dimensions["A"].width = 32
    worksheet.column_dimensions["B"].width = 24
    worksheet.freeze_panes = "A4"


# ---------------------------------------------------------------------------
# PUBLIC EXPORT FUNCTION
# ---------------------------------------------------------------------------

def export_roster_to_excel(
    roster_df: pd.DataFrame,
    output_path: str | Path,
    *,
    roster_type: str = "Regular",
    alternates_df: Optional[pd.DataFrame] = None,
    summary: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Export a Perfect Teammate roster to an Excel workbook.

    Parameters
    ----------
    roster_df:
        Final roster dataframe from either results screen.

    output_path:
        Destination .xlsx path.

    roster_type:
        "Regular" or "Cap".

    alternates_df:
        Optional Regular roster alternates dataframe.

    summary:
        Optional Cap roster summary dictionary.

    Returns
    -------
    pathlib.Path
        The completed workbook path.
    """
    if roster_df is None or roster_df.empty:
        raise ValueError(
            "No roster is available to export."
        )

    path = Path(output_path)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    workbook = Workbook()

    default_sheet = workbook.active
    workbook.remove(default_sheet)

    roster_entry_df = _prepare_roster_entry(
        roster_df
    )

    _write_dataframe_sheet(
        workbook,
        "Roster Entry",
        roster_entry_df,
    )

    _write_dataframe_sheet(
        workbook,
        "Roster Details",
        roster_df.copy(),
    )

    if (
        alternates_df is not None
        and not alternates_df.empty
    ):
        alternates_entry_df = (
            _prepare_roster_entry(
                alternates_df
            )
        )

        _write_dataframe_sheet(
            workbook,
            "Alternates",
            alternates_entry_df,
        )

    summary_rows = _build_summary_data(
        roster_df=roster_df,
        roster_type=roster_type,
        summary=summary,
    )

    _write_summary_sheet(
        workbook,
        summary_rows,
    )

    workbook.save(path)

    return path