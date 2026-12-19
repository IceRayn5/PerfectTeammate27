"""Shared numeric Card Value eligibility for the three roster builders."""

import re
from typing import Any, Mapping, Optional, Tuple

import numpy as np
import pandas as pd


def parse_card_value_limits(config: Mapping[str, Any]) -> Tuple[Optional[int], Optional[int]]:
    """Blank means unbounded; reject invalid input rather than clamping."""
    def parse(key: str, label: str) -> Optional[int]:
        raw = config.get(key)
        text = "" if raw is None else str(raw).strip()
        if not text:
            return None
        if not re.fullmatch(r"[0-9]+", text):
            raise ValueError(f"{label} must be a whole number or blank.")
        try:
            return int(text)
        except ValueError as exc:
            raise ValueError(f"{label} is not a valid whole number.") from exc

    minimum = parse("min_card_value", "Minimum Card Value")
    maximum = parse("max_card_value", "Maximum Card Value")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("Minimum Card Value cannot exceed Maximum Card Value.")
    return minimum, maximum


def _base_values(df: pd.DataFrame) -> pd.Series:
    # Prefer the original export column over a display alias.
    for column in ("Card Value", "CardValue"):
        if column in df.columns:
            return pd.to_numeric(df[column], errors="coerce")
    raise ValueError("Numeric card-value limits require the base Card Value column.")


def numeric_card_value_mask(df: pd.DataFrame, minimum: Optional[int],
                            maximum: Optional[int]) -> pd.Series:
    if minimum is None and maximum is None:
        return pd.Series(True, index=df.index)
    values = _base_values(df)
    mask = values.notna() & np.isfinite(values)
    if minimum is not None:
        mask &= values.ge(minimum)
    if maximum is not None:
        mask &= values.le(maximum)
    return mask.fillna(False)


def _card_id_key(value: Any) -> str:
    """Match the existing roster builders' Card ID normalization."""
    text = "" if value is None else str(value).strip()
    if text.endswith(".0") and text[:-2].lstrip("-").isdigit():
        return text[:-2]
    return text


def _violation(value: Any, minimum: Optional[int], maximum: Optional[int]) -> str:
    if pd.isna(value) or not np.isfinite(value):
        return "has no valid base Card Value"
    if minimum is not None and value < minimum:
        return f"has Card Value {value:g}, below Minimum Card Value {minimum}"
    if maximum is not None and value > maximum:
        return f"has Card Value {value:g}, above Maximum Card Value {maximum}"
    return ""


def _card_description(row: pd.Series) -> str:
    title = str(row.get("//Card Title", row.get("Card Title", ""))).strip()
    if not title:
        title = f"{row.get('FirstName', '')} {row.get('LastName', '')}".strip()
    card_id = row.get("Card ID", "?")
    return f"{title} (Card ID {card_id})" if title else f"Card ID {card_id}"


def validate_forced_card_values(df: pd.DataFrame, force_include_card_ids,
                                minimum: Optional[int], maximum: Optional[int]) -> None:
    """Check before other filters can hide a forced card's base value."""
    if (minimum is None and maximum is None) or not force_include_card_ids:
        return
    if "Card ID" not in df.columns:
        return  # Existing Force Include handling reports missing IDs.
    requested = {_card_id_key(card_id) for card_id in force_include_card_ids}
    requested.discard("")
    forced = df.loc[df["Card ID"].map(_card_id_key).isin(requested)]
    bad = forced.loc[~numeric_card_value_mask(forced, minimum, maximum)]
    if not bad.empty:
        row, value = bad.iloc[0], _base_values(bad).iloc[0]
        raise ValueError(f"Force Include card {_card_description(row)} "
                         f"{_violation(value, minimum, maximum)}.")


def validate_roster_card_values(roster: pd.DataFrame, config: Mapping[str, Any]) -> None:
    """Final guard after optimizer/repair passes, before formatting/export."""
    minimum, maximum = parse_card_value_limits(config)
    if (minimum is None and maximum is None) or roster.empty:
        return
    bad = roster.loc[~numeric_card_value_mask(roster, minimum, maximum)]
    if not bad.empty:
        row, value = bad.iloc[0], _base_values(bad).iloc[0]
        raise ValueError(f"Final roster card {_card_description(row)} "
                         f"{_violation(value, minimum, maximum)}.")
