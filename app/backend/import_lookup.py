import pandas as pd
from pathlib import Path


# ------------------------------------------------------------
# Locate project root and ScoredOutput.xlsx safely
# ------------------------------------------------------------
# Current file:
#   app/backend/import_lookup.py
#
# Project root:
#   three parents up
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
IMPORT_PATH = PROJECT_ROOT / "data" / "ScoredOutput.xlsx"

RAW_IMPORT_PATH = PROJECT_ROOT / "data" / "import_raw.csv"
_import_df = None
_import_signature = None


def normalize_card_id(value):
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text


def _name_part(row, *columns):
    for column in columns:
        value = row.get(column, "")
        if pd.notna(value) and str(value).strip():
            return str(value).strip()
    return ""


def _empty_import_df() -> pd.DataFrame:
    """
    Return an empty import DataFrame with the expected Card ID index.

    This allows the application to open before the user has imported and
    scored a card list.
    """
    df = pd.DataFrame(columns=["Card ID"])
    return df.set_index("Card ID", drop=False)


# ------------------------------------------------------------
# Load and clean ScoredOutput.xlsx
# ------------------------------------------------------------
def load_import_data(force_reload: bool = False) -> pd.DataFrame:
    """
    Read the stored raw card list when present, otherwise ScoredOutput.xlsx.
    Cache only while the source file fingerprint is unchanged. Lookup does
    not depend on the active modifier profile or the last scoring refresh.
    """
    global _import_df, _import_signature

    from app.backend.collection_history import collection_revision, read_tracked_raw
    revision = collection_revision()
    if revision is not None:
        signature = ("tracked", revision)
        if _import_df is not None and not force_reload and signature == _import_signature:
            return _import_df
        df = read_tracked_raw()
        df["Card ID"] = df["Card ID"].map(normalize_card_id)
        _import_signature = signature
        _import_df = df.set_index("Card ID", drop=False)
        return _import_df

    path = RAW_IMPORT_PATH if RAW_IMPORT_PATH.exists() else IMPORT_PATH
    try:
        stat = path.stat()
        signature = (path, stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns)
    except FileNotFoundError:
        _import_df = _empty_import_df()
        _import_signature = None
        return _import_df

    if _import_df is not None and not force_reload and signature == _import_signature:
        return _import_df

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, index_col=False, dtype={"Card ID": str})
    else:
        df = pd.read_excel(path, sheet_name=0, header=0)

    # Clean Excel and Unicode header artifacts.
    df.columns = [
        str(column)
        .replace("\u00A0", " ")
        .replace("\u2007", " ")
        .replace("\u202F", " ")
        .strip()
        for column in df.columns
    ]

    if "Card ID" not in df.columns:
        raise ValueError(
            "'Card ID' column not found. "
            f"Available columns:\n{df.columns.tolist()}"
        )

    # Use text Card IDs consistently for integer, Excel-float and text callers.
    df["Card ID"] = df["Card ID"].map(normalize_card_id)
    df = df.drop_duplicates(subset=["Card ID"], keep="first")
    _import_signature = signature
    # Use Card ID as the canonical lookup key.
    df = df.set_index(
        "Card ID",
        drop=False,
    )

    _import_df = df
    return df


# ------------------------------------------------------------
# Lookup basics
# ------------------------------------------------------------
def get_card_name(card_id: str) -> str:
    """
    Return the card name in 'LastName, FirstName' format.

    Falls back to card-title columns when first and last names are
    unavailable. Returns a blank string when no import data exists.
    """
    df = load_import_data()
    card_id = normalize_card_id(card_id)

    if df.empty or card_id not in df.index:
        return ""

    row = df.loc[card_id]

    return _card_name_from_row(row)


def _card_name_from_row(row):
    last = _name_part(row, "LastName", "Last Name")
    first = _name_part(row, "FirstName", "First Name")

    if last or first:
        return f"{last}, {first}".strip(", ")

    for column in [
        "//Card Title",
        "Card Title",
        "Title",
    ]:
        if column in row.index:
            title = _name_part(row, column)

            if title:
                return title

    return ""


def get_card_value(card_id: str) -> int:
    """
    Return the card's integer value.

    Returns zero when no import data exists or the card cannot be found.
    """
    df = load_import_data()
    card_id = normalize_card_id(card_id)

    if df.empty or card_id not in df.index:
        return 0

    try:
        return int(
            df.loc[card_id].get(
                "Card Value",
                0,
            )
        )
    except (TypeError, ValueError):
        return 0


def get_card_type(card_id: str) -> str:
    """
    Return the card's human-readable card type.

    The imported card list stores Card Type as a numeric code.
    """
    df = load_import_data()
    card_id = normalize_card_id(card_id)

    if df.empty or card_id not in df.index:
        return ""

    raw_type = df.loc[card_id].get(
        "Card Type",
        "",
    )

    try:
        type_number = int(float(raw_type))
    except (TypeError, ValueError):
        return str(raw_type).strip()

    type_map = {
        1: "MLB Live Card",
        2: "Negro League Star",
        3: "Rookie Sensation",
        4: "All-Time Legend",
        5: "Historical All-Star",
        6: "Future Legend",
        7: "Snapshot",
        8: "Unsung Heroes",
        9: "Hardware Heroes",
        10: "Veteran Presence",
    }

    return type_map.get(
        type_number,
        str(type_number),
    )


def get_card_year(card_id: str) -> str:
    """
    Return the card's year as display text.
    """
    df = load_import_data()
    card_id = normalize_card_id(card_id)

    if df.empty or card_id not in df.index:
        return ""

    raw_year = df.loc[card_id].get(
        "Year",
        "",
    )

    try:
        return str(int(float(raw_year)))
    except (TypeError, ValueError):
        return str(raw_year).strip()


def get_card_search_display(card_id: str) -> str:
    """
    Return the standard display string used by searchable card selectors.

    Format:
      Card ID – Player Name – Card Value – Card Type – Year
    """
    name = get_card_name(card_id)
    value = get_card_value(card_id)
    card_type = get_card_type(card_id)
    year = get_card_year(card_id)

    return (
        f"{card_id} – "
        f"{name} – "
        f"{value} – "
        f"{card_type} – "
        f"{year}"
    )


def get_name_and_value(card_id: str):
    """Return the card's name and value."""
    return (
        get_card_name(card_id),
        get_card_value(card_id),
    )


def get_all_cards_with_names_and_values():
    """
    Return all imported cards as Card ID, name, and value tuples.

    Returns an empty list when no scored import exists yet.
    """
    df = load_import_data()

    if df.empty:
        return []

    results = []

    for card_id in df.index:
        results.append(
            (
                card_id,
                get_card_name(card_id),
                get_card_value(card_id),
            )
        )

    return results

def search_card_choices(term: str) -> dict[str, str]:
    """Return display labels mapped to card IDs from one import snapshot."""
    term = term.strip().casefold()
    if not term:
        return {}
    matches = {}
    for cid, row in load_import_data().iterrows():
        name = _card_name_from_row(row)
        first_last = " ".join(reversed(name.split(", ")))
        if term not in name.casefold() and term not in first_last.casefold() and term not in cid:
            continue
        try:
            value = int(float(row.get("Card Value", 0)))
        except (ValueError, TypeError):
            value = 0
        matches[f"{cid} – {name} – {value}"] = cid
    return matches
