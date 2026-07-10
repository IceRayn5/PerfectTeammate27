import pandas as pd
from pathlib import Path

# ------------------------------------------------------------
# Locate project root and ScoredOutput.xlsx safely
# ------------------------------------------------------------
# Current file = app/backend/import_lookup.py
# project root = three parents up
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
IMPORT_PATH = PROJECT_ROOT / "data" / "ScoredOutput.xlsx"

_import_df = None


# ------------------------------------------------------------
# Load and clean ScoredOutput.xlsx
# ------------------------------------------------------------
def load_import_data(force_reload: bool = False):
    """
    Loads ScoredOutput.xlsx, cleans column headers, and caches.
    Ensures 'Card ID' is present and used as index.
    """
    global _import_df

    if _import_df is not None and not force_reload:
        return _import_df

    if not IMPORT_PATH.exists():
        raise FileNotFoundError(f"ScoredOutput.xlsx not found at:\n{IMPORT_PATH}")

    # Load sheet 0
    df = pd.read_excel(IMPORT_PATH, sheet_name=0, header=0)

    # Clean nasty Excel unicode header junk
    df.columns = [
        str(c)
        .replace("\u00A0", " ")
        .replace("\u2007", " ")
        .replace("\u202F", " ")
        .strip()
        for c in df.columns
    ]

    # Verify expected key exists
    if "Card ID" not in df.columns:
        raise ValueError(
            f"'Card ID' column not found. "
            f"Available columns:\n{df.columns.tolist()}"
        )

    # Use Card ID as canonical key
    df = df.set_index("Card ID", drop=False)

    _import_df = df
    return df


# ------------------------------------------------------------
# Lookup basics
# ------------------------------------------------------------
def get_card_name(card_id: str) -> str:
    """
    Returns 'LastName, FirstName'
    Falls back to title-based columns if needed.
    """
    df = load_import_data()

    if card_id not in df.index:
        return ""

    row = df.loc[card_id]

    last = str(row.get("LastName", "")).strip()
    first = str(row.get("FirstName", "")).strip()

    if last or first:
        return f"{last}, {first}".strip(", ")

    # Fallback card title
    for col in ["//Card Title", "Card Title", "Title"]:
        if col in df.columns:
            title = str(row.get(col, "")).strip()
            if title:
                return title

    return ""


def get_card_value(card_id: str) -> int:
    """Safely returns the card's integer value."""
    df = load_import_data()

    if card_id not in df.index:
        return 0

    try:
        return int(df.loc[card_id].get("Card Value", 0))
    except Exception:
        return 0


def get_name_and_value(card_id: str):
    return get_card_name(card_id), get_card_value(card_id)


def get_all_cards_with_names_and_values():
    df = load_import_data()

    results = []
    for card_id in df.index:
        name = get_card_name(card_id)
        value = get_card_value(card_id)
        results.append((card_id, name, value))

    return results
