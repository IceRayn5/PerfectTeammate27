"""Estimated PT27 variant rating boosts, fitted to observed card previews.

Coefficients are frozen from the 12-card training sample; two held-out cards
matched 51/55 visible boosts exactly and all within one rating point.
Contact, Movement and handedness splits use the same skill approximation.
"""
import numpy as np
import pandas as pd

from app.backend.variant_entries import normalize_variant_level

# intercept, slope; round half up, rather than Python's ties-to-even.
SKILL_COEFFICIENTS = {
    "Red": (1.2066751165402014, 0.009756201299806056),
    "Yellow": (1.1501956514342093, 0.02354962741161662),
    "Green": (0.9872443771479117, 0.03749276940351836),
    "Blue": (1.0159328320119763, 0.050367484432951144),
    "Purple": (2.124243764673855, 0.06158426622205592),
}
POSITION_COEFFICIENTS = {
    "Red": (0.5144783688427756, 0.012139648147106327),
    "Yellow": (0.36069341863100507, 0.025577246096104525),
    "Green": (0.25271042458630466, 0.03953322028177163),
    "Blue": (0.14650357237577155, 0.05456211272473014),
    "Purple": (0.6536443054963966, 0.06679418454194025),
}
SUPPORTED_COLORS = tuple(SKILL_COEFFICIENTS)
SKILLS = ("Contact", "Gap", "Power", "Eye", "Avoid Ks", "BABIP",
          "Stuff", "Movement", "Control", "pHR", "pBABIP")
SPLIT_SKILLS = tuple(
    f"{'Avoid K' if stat == 'Avoid Ks' else stat} {side}"
    for stat in SKILLS for side in ("vL", "vR")
)
POSITION_RATINGS = tuple(
    f"Pos Rating {position}"
    for position in ("P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")
)
APPLIED_MARKER = "Variant Ratings Applied"


def apply_variant_ratings(df: pd.DataFrame) -> pd.DataFrame:
    """Apply one color to existing raw ratings without modifying the input.

    Zeros and missing/negative values stay unchanged, as do skill ratings of
    1 (observed no boost for a 1 Eye). Unknown legacy colors retain their level
    for roster limits but get no estimated bonus until corrected by the user.
    Never add missing rating columns or use a previously boosted pool.
    """
    if APPLIED_MARKER in df.columns:
        raise ValueError("Variant ratings were already calculated. Rescore from the original card list.")
    result = df.copy()
    levels = (result["Level"].map(normalize_variant_level)
              if "Level" in result else pd.Series("None", index=result.index))
    for columns, coefficients, minimum in (
        (SKILLS + SPLIT_SKILLS, SKILL_COEFFICIENTS, 1),
        (POSITION_RATINGS, POSITION_COEFFICIENTS, 0),
    ):
        for col in columns:
            if col not in result:
                continue
            numeric = pd.to_numeric(result[col], errors="coerce")
            for color, (intercept, slope) in coefficients.items():
                mask = levels.eq(color) & numeric.gt(minimum) & np.isfinite(numeric)
                if not mask.any():
                    continue
                base = numeric.loc[mask]
                boost = np.floor(intercept + base * slope + 0.5).astype(int)
                # Pandas 3 string extension columns reject numeric assignment.
                # Convert only an affected text column to object, preserving its
                # untouched entries and allowing actual numeric adjusted ratings.
                if (pd.api.types.is_string_dtype(result[col].dtype)
                        and not pd.api.types.is_object_dtype(result[col].dtype)):
                    result[col] = result[col].astype(object)
                result.loc[mask, col] = base + boost
    result[APPLIED_MARKER] = True
    return result
