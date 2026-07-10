"""
slot_roster_formatter.py

Formats the Slot Roster DataFrame to match the existing roster displays.

This version preserves all backend columns during formatting, correctly uses
the optimizer-assigned role for two-way players, and includes the SlotTier
column required by the Slot Roster results screen.
"""

import pandas as pd

from app.backend.regular_roster_backend import (
    _ensure_standard_columns,
    make_position_label,
    make_bats_display,
    make_throws_display,
    make_eligible_positions,
)


def _normalize_text(value) -> str:
    """
    Convert None, NaN, and blank-like text to a clean empty string.
    """
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass

    text = str(value).strip()

    if text.lower() in {
        "",
        "none",
        "nan",
        "null",
    }:
        return ""

    return text


def _is_selected_as_pitcher(
    row: pd.Series,
) -> bool:
    """
    Determine whether the Slot optimizer assigned this card
    to a pitcher role.

    Priority:
    1. TeamRole of SP or RP
    2. SelectedAsPitcher flag
    3. Legacy IsPitcher fallback
    """
    team_role = _normalize_text(
        row.get(
            "TeamRole",
            "",
        )
    ).upper()

    if team_role in {
        "SP",
        "RP",
    }:
        return True

    selected_as_pitcher = row.get(
        "SelectedAsPitcher",
        None,
    )

    if selected_as_pitcher is not None:
        try:
            return int(
                float(
                    selected_as_pitcher
                )
            ) == 1

        except (TypeError, ValueError):
            selected_text = (
                str(
                    selected_as_pitcher
                )
                .strip()
                .lower()
            )

            if selected_text in {
                "true",
                "yes",
                "y",
            }:
                return True

            if selected_text in {
                "false",
                "no",
                "n",
                "",
            }:
                return False

    try:
        return int(
            float(
                row.get(
                    "IsPitcher",
                    0,
                )
            )
        ) == 1

    except (TypeError, ValueError):
        return False


def _make_slot_position_label(
    row: pd.Series,
) -> str:
    """
    Build the display position label.

    Optimizer-assigned pitcher roles take priority over the card's
    listed position so two-way players display correctly.
    """
    team_role = _normalize_text(
        row.get(
            "TeamRole",
            "",
        )
    ).upper()

    if _is_selected_as_pitcher(row):
        if team_role in {
            "SP",
            "RP",
        }:
            return team_role

        return "P"

    return make_position_label(
        row
    )


def _derive_starting_lineup(
    row: pd.Series,
) -> str:
    """
    Derive the StartingLineup display value.

    Pitchers:
        SP receives "SP"
        RP receives blank

    Hitters:
        Starting hitters receive their assigned LineupPos
        Bench hitters receive blank
    """
    team_role = _normalize_text(
        row.get(
            "TeamRole",
            "",
        )
    ).upper()

    if _is_selected_as_pitcher(row):
        return (
            "SP"
            if team_role == "SP"
            else ""
        )

    lineup_position = _normalize_text(
        row.get(
            "LineupPos",
            "",
        )
    )

    if team_role == "STARTER":
        return lineup_position

    if not team_role and lineup_position:
        return lineup_position

    return ""


def format_slot_roster_for_ui(
    roster_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Convert the raw Slot Roster optimizer output into the exact
    columns expected by SlotRosterResultsFrame.

    Output columns:
        PositionLabel
        LastName
        FirstName
        CardValue
        SlotTier
        Level
        BatsDisplay
        ThrowsDisplay
        EligiblePositions
        StartingLineup
    """
    if (
        roster_df is None
        or roster_df.empty
    ):
        return pd.DataFrame()

    out = _ensure_standard_columns(
        roster_df
    )

    # ------------------------------------------------------------
    # POSITION LABEL
    # ------------------------------------------------------------
    out["PositionLabel"] = out.apply(
        _make_slot_position_label,
        axis=1,
    )

    # ------------------------------------------------------------
    # BATS / THROWS DISPLAY
    # ------------------------------------------------------------
    out["BatsDisplay"] = (
        out["Bats"]
        .apply(
            make_bats_display
        )
    )

    out["ThrowsDisplay"] = (
        out["Throws"]
        .apply(
            make_throws_display
        )
    )

    # ------------------------------------------------------------
    # ELIGIBLE POSITIONS
    # ------------------------------------------------------------
    out["EligiblePositions"] = out.apply(
        make_eligible_positions,
        axis=1,
    )

    # ------------------------------------------------------------
    # STARTING LINEUP
    # ------------------------------------------------------------
    if "StartingLineup" not in out.columns:
        out["StartingLineup"] = ""
    else:
        out["StartingLineup"] = (
            out["StartingLineup"]
            .fillna("")
            .apply(
                _normalize_text
            )
        )

    out["StartingLineup"] = out.apply(
        _derive_starting_lineup,
        axis=1,
    )

    # ------------------------------------------------------------
    # SLOT TIER
    # ------------------------------------------------------------
    if "SlotTier" not in out.columns:
        out["SlotTier"] = ""
    else:
        out["SlotTier"] = (
            out["SlotTier"]
            .fillna("")
            .apply(
                _normalize_text
            )
        )

    # ------------------------------------------------------------
    # VARIANT LEVEL
    # ------------------------------------------------------------
    if "Level" not in out.columns:
        out["Level"] = "None"
    else:
        out["Level"] = (
            out["Level"]
            .fillna("None")
            .astype(str)
        )

    # ------------------------------------------------------------
    # CARD VALUE
    # ------------------------------------------------------------
    if "CardValue" in out.columns:
        numeric_card_value = pd.to_numeric(
            out["CardValue"],
            errors="coerce",
        )

        if numeric_card_value.notna().all():
            out["CardValue"] = (
                numeric_card_value
                .astype(int)
            )

    # ------------------------------------------------------------
    # FINAL UI COLUMNS
    # ------------------------------------------------------------
    ui_columns = [
        "PositionLabel",
        "LastName",
        "FirstName",
        "CardValue",
        "SlotTier",
        "Level",
        "BatsDisplay",
        "ThrowsDisplay",
        "EligiblePositions",
        "StartingLineup",
    ]

    for column in ui_columns:
        if column not in out.columns:
            out[column] = ""

    return out[
        ui_columns
    ].copy()