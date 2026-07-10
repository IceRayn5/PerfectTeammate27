from dataclasses import dataclass
from typing import Optional, Set, Dict, List

import pandas as pd


# ================================================================
# Filter specification
# ================================================================

@dataclass(frozen=True)
class FilterSpec:
    """User-selected filter options."""

    owned_only: bool = False
    card_types: Set[str] = frozenset()
    levels: Set[str] = frozenset()
    year_min: Optional[int] = None
    year_max: Optional[int] = None
    player_type: Optional[str] = None


# Maps logical names to actual DataFrame column names.
DEFAULT_COLMAP: Dict[str, str] = {
    "owned": "owned",
    "card_type": "Card Type",
    "card_value": "Card Value",
    "year": "Year",
}


# ================================================================
# Internal helpers
# ================================================================

def _coerce_bool(series: pd.Series) -> pd.Series:
    """Convert 1/0 or True/False values into booleans."""

    if series.dtype == bool:
        return series

    return series.fillna(0).astype(int).astype(bool)


def _map_cardtype_names_to_codes(
    lookup_df: pd.DataFrame,
    names: Set[str],
) -> Set[int]:
    """
    Translate names such as '(G) Snapshot' into numeric card-type codes.
    """

    if not names:
        return set()

    clean_names = [
        name.strip().split(") ")[-1].lower()
        for name in names
    ]

    valid = lookup_df.dropna(
        subset=["CardTypeName", "CardTypeCode"],
    ).copy()

    valid = valid[
        valid["CardTypeName"].apply(
            lambda value: isinstance(value, str)
        )
    ]

    matched = valid[
        valid["CardTypeName"].apply(
            lambda value: any(
                name in value.lower()
                for name in clean_names
            )
        )
    ]

    return set(
        matched["CardTypeCode"].astype(int)
    )


def _get_tier_ranges(
    tier_df: pd.DataFrame,
    selected_names: Set[str],
) -> List[tuple]:
    """Build rating ranges for the selected tier names."""

    if not selected_names:
        return []

    df = tier_df.dropna(
        subset=["TierMinRating", "TierName"],
    ).copy()

    df = df[
        df["TierName"].apply(
            lambda value: isinstance(value, str)
        )
    ]

    df = (
        df.sort_values(
            "TierMinRating",
            ascending=False,
        )
        .reset_index(drop=True)
    )

    ranges = []

    for index, row in df.iterrows():
        name = row["TierName"].strip()
        low = row["TierMinRating"]

        if index == 0:
            high = 999
        else:
            high = (
                df.loc[index - 1, "TierMinRating"]
                - 1
            )

        ranges.append(
            (name, low, high)
        )

    clean_names = [
        name.strip().split(") ")[-1].lower()
        for name in selected_names
    ]

    return [
        (low, high)
        for name, low, high in ranges
        if any(
            selected_name in name.lower()
            for selected_name in clean_names
        )
    ]


# ================================================================
# Core filtering logic
# ================================================================

def filter_cards(
    df: pd.DataFrame,
    spec: FilterSpec,
    lookup_df: Optional[pd.DataFrame] = None,
    tier_df: Optional[pd.DataFrame] = None,
    colmap: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """Apply all selected filters to the DataFrame."""

    if colmap is None:
        colmap = DEFAULT_COLMAP

    result = df.copy()

    # ------------------------------------------------------------
    # Owned-only filter
    # ------------------------------------------------------------

    if spec.owned_only:
        owned_col = colmap["owned"]
        owned_mask = _coerce_bool(
            result[owned_col]
        )

        result = result.loc[owned_mask]

    # ------------------------------------------------------------
    # Card-type filter
    # ------------------------------------------------------------

    if spec.card_types and lookup_df is not None:
        type_col = colmap["card_type"]

        type_codes = _map_cardtype_names_to_codes(
            lookup_df,
            spec.card_types,
        )

        result = result[
            result[type_col].isin(type_codes)
        ]

    # ------------------------------------------------------------
    # Tier / level filter
    # ------------------------------------------------------------

    if spec.levels and tier_df is not None:
        value_col = colmap["card_value"]

        result[value_col] = (
            pd.to_numeric(
                result[value_col],
                errors="coerce",
            )
            .fillna(0)
            .astype(int)
        )

        tier_ranges = _get_tier_ranges(
            tier_df,
            spec.levels,
        )

        tier_mask = pd.Series(
            False,
            index=result.index,
        )

        for low, high in tier_ranges:
            tier_mask |= (
                (result[value_col] >= low)
                & (result[value_col] <= high)
            )

        result = result.loc[tier_mask]

    # ------------------------------------------------------------
    # Year-range filter
    # ------------------------------------------------------------

    if (
        spec.year_min is not None
        or spec.year_max is not None
    ):
        year_col = colmap["year"]

        result[year_col] = (
            pd.to_numeric(
                result[year_col],
                errors="coerce",
            )
            .fillna(0)
            .astype(int)
        )

        if spec.year_min is not None:
            result = result[
                result[year_col]
                >= spec.year_min
            ]

        if spec.year_max is not None:
            result = result[
                result[year_col]
                <= spec.year_max
            ]

    return result


# ================================================================
# Public wrapper for roster builders and UI
# ================================================================

def apply_filters(
    df: pd.DataFrame,
    spec: FilterSpec,
    lookup_tables_df: pd.DataFrame,
    tier_df: pd.DataFrame,
    colmap: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """Apply the selected filters and return the filtered DataFrame."""

    return filter_cards(
        df=df,
        spec=spec,
        lookup_df=lookup_tables_df,
        tier_df=tier_df,
        colmap=colmap,
    )