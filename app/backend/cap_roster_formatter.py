"""
cap_roster_formatter.py

Formats the cap roster DataFrame to match the regular roster display,
using the same helper functions and the same listed Position/Pitcher Role
mapping used by the regular roster.

The Position column always shows the card's original listed position so the
card is easy to find in OOTP. The optimizer-assigned roster role is shown
separately in the Starting Lineup column.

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

    This is used only to derive the Starting Lineup display. It does not
    replace the card's listed position in the Position column.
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
        if team_role == "SP":
            return "SP"
        # A hitter-listed two-way card assigned to relief needs an
        # explicit RP marker; its original listed position stays intact.
        label = make_position_label(row)
        if team_role == "RP" and not label.startswith(("(A)", "(B)", "(C)")):
            return "RP"
        return ""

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

    Position behavior:
    - PositionLabel always comes from the card's original listed position.
    - Pitcher cards display as (A) Starting Pitcher, (B) Relief Pitcher,
      or (C) Closer according to the regular roster helper.
    - The optimizer-assigned rotation role is shown separately in
      StartingLineup.
    - Two-way cards keep their original listed position in PositionLabel.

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
    # Match the regular roster exactly: show the card's listed position,
    # not the optimizer-assigned roster role.
    out["PositionLabel"] = out.apply(
        make_position_label,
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

    # Cap optimizer assignments remain authoritative for this separate
    # display column.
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
        ui_cols + [column for column in ("Card ID", "TeamRole", "SelectedAsPitcher")
                   if column in out.columns and column not in ui_cols]
    ].copy()