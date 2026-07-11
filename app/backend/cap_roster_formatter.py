"""
cap_roster_formatter.py

Formats the cap roster DataFrame to match the regular roster display,
using the same helper functions and the same Position/Pitcher Role mapping.

This version is non-destructive while formatting and correctly uses the
optimizer-assigned cap roster role for two-way players.

Variant information is preserved so the cap roster results screen can
display the variant checkmark.
"""

import pandas as pd

# Borrow the same helpers used by regular roster formatting.
from app.backend.regular_roster_backend import (
    _ensure_standard_columns,
    make_position_label,
    make_bats_display,
    make_throws_display,
    make_eligible_positions,
)


def _normalize_text(value) -> str:
    """
    Convert None, NaN, and the literal text 'None' to a blank string.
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


def _is_selected_as_pitcher(row: pd.Series) -> bool:
    """
    Determine whether the cap optimizer assigned this card to a pitcher role.

    Priority:
    1. TeamRole of SP or RP
    2. SelectedAsPitcher flag
    3. Legacy IsPitcher fallback

    TeamRole is authoritative because the optimizer now treats pitcher status
    as an assigned roster role rather than relying only on the card's original
    IsPitcher classification.
    """
    team_role = _normalize_text(
        row.get("TeamRole", "")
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
                float(selected_as_pitcher)
            ) == 1
        except (TypeError, ValueError):
            selected_text = (
                str(selected_as_pitcher)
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

    # Legacy fallback for older roster outputs.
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


def _make_cap_position_label(
    row: pd.Series,
) -> str:
    """
    Build the display position label.

    The regular formatter helper is retained for normal cards. For cap-roster
    two-way cards assigned to a pitcher role, the optimizer's TeamRole takes
    priority so a listed-DH pitcher is displayed as SP or RP rather than DH.
    """
    team_role = _normalize_text(
        row.get("TeamRole", "")
    ).upper()

    if _is_selected_as_pitcher(row):
        if team_role in {
            "SP",
            "RP",
        }:
            return team_role

        # Defensive fallback for older or incomplete cap output.
        return "P"

    return make_position_label(row)


def _derive_starting_lineup(
    row: pd.Series,
) -> str:
    """
    Derive the cap results StartingLineup display.

    Pitchers:
        SP receives "SP"
        RP receives blank

    Hitters:
        Starting hitters receive their assigned LineupPos
        Bench hitters receive blank
    """
    team_role = _normalize_text(
        row.get("TeamRole", "")
    ).upper()

    if _is_selected_as_pitcher(row):
        return "SP" if team_role == "SP" else ""

    lineup_pos = _normalize_text(
        row.get("LineupPos", "")
    )

    if team_role == "STARTER":
        return lineup_pos

    # Preserve a valid assigned lineup position even if TeamRole is missing
    # in an older roster result.
    if not team_role and lineup_pos:
        return lineup_pos

    return ""


def format_cap_roster_for_ui(
    roster_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Take the raw DataFrame from roster_cap.build_cap_roster and normalize it
    so the UI display matches the regular roster display.

    Two-way behavior:
    - TeamRole and SelectedAsPitcher determine whether a selected card is
      displayed as a pitcher.
    - Primary/listed position does not override the optimizer-assigned role.
    - A listed-DH card selected as an SP displays as SP.
    - A listed-DH card selected as an RP displays as RP.
    - A two-way card selected as a hitter displays normally as a hitter.

    Variant behavior:
    - Existing variant columns are preserved without changing their values.
    - The results screen can use Level, Variant, or another supported flag.

    Output columns:
        PositionLabel
        LastName
        FirstName
        CardValue
        variant columns when present
        BatsDisplay
        ThrowsDisplay
        EligiblePositions
        StartingLineup
    """
    if roster_df is None or roster_df.empty:
        return pd.DataFrame()

    # Keep all backend columns during formatting.
    out = _ensure_standard_columns(
        roster_df
    )

    # ------------------------------------------------------------
    # POSITION LABEL
    # ------------------------------------------------------------
    out["PositionLabel"] = out.apply(
        _make_cap_position_label,
        axis=1,
    )

    # ------------------------------------------------------------
    # BATS / THROWS DISPLAY
    # ------------------------------------------------------------
    out["BatsDisplay"] = out["Bats"].apply(
        make_bats_display
    )

    out["ThrowsDisplay"] = out["Throws"].apply(
        make_throws_display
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
            .apply(_normalize_text)
        )

    # Cap optimizer assignments are authoritative.
    # Re-derive every row rather than only doing so when the entire column
    # happens to be blank.
    out["StartingLineup"] = out.apply(
        _derive_starting_lineup,
        axis=1,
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
                numeric_card_value.astype(int)
            )

    # ------------------------------------------------------------
    # FINAL UI COLUMNS
    # ------------------------------------------------------------
    base_ui_cols = [
        "PositionLabel",
        "LastName",
        "FirstName",
        "CardValue",
    ]

    variant_candidates = [
        "Level",
        "Variant",
        "VariantLevel",
        "Variant Level",
        "IsVariant",
        "Is Variant",
    ]

    preserved_variant_cols = [
        column
        for column in variant_candidates
        if column in out.columns
    ]

    remaining_ui_cols = [
        "BatsDisplay",
        "ThrowsDisplay",
        "EligiblePositions",
        "StartingLineup",
    ]

    ui_cols = (
        base_ui_cols
        + preserved_variant_cols
        + remaining_ui_cols
    )

    for column in (
        base_ui_cols
        + remaining_ui_cols
    ):
        if column not in out.columns:
            out[column] = ""

    return out[
        ui_cols
    ].copy()