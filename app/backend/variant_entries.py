# app/backend/variant_entries.py

import os
import shutil
import sqlite3
from pathlib import Path
from datetime import datetime


# --------------------------------------------------------
# PERSISTENT USER DATA LOCATION
# --------------------------------------------------------
# Old behavior:
#   project_root / data / perfect_teammate.db
#
# New behavior:
#   C:\Users\<user>\AppData\Local\PerfectTeammate27\perfect_teammate.db
#
# This keeps user-entered variant data from being wiped when the code folder
# is replaced during updates.

APP_NAME = "PerfectTeammate27"
DB_FILENAME = "perfect_teammate.db"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OLD_DB_PATH = PROJECT_ROOT / "data" / DB_FILENAME


def _get_app_data_dir() -> Path:
    """
    Return the persistent per-user data directory.

    On Windows, prefer LOCALAPPDATA:
        C:\\Users\\<user>\\AppData\\Local\\PerfectTeammate27

    Fallback is still inside the user's home folder, not the project folder.
    """
    local_app_data = os.environ.get("LOCALAPPDATA")

    if local_app_data:
        app_data_dir = Path(local_app_data) / APP_NAME
    else:
        app_data_dir = Path.home() / "AppData" / "Local" / APP_NAME

    app_data_dir.mkdir(parents=True, exist_ok=True)
    return app_data_dir


APP_DATA_DIR = _get_app_data_dir()
DB_PATH = APP_DATA_DIR / DB_FILENAME


def _migrate_old_db_if_needed():
    """
    One-time migration from the old project-folder DB location to AppData.

    This only copies the old DB if:
      1. the new AppData DB does not already exist
      2. the old project-folder DB does exist

    It does NOT overwrite an existing AppData DB.
    """
    if not DB_PATH.exists() and OLD_DB_PATH.exists():
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(OLD_DB_PATH, DB_PATH)


def _connect():
    """Internal helper to connect to the SQLite DB."""
    _migrate_old_db_if_needed()
    return sqlite3.connect(str(DB_PATH))


# --------------------------------------------------------
# SCHEMA SAFETY
# --------------------------------------------------------
def _ensure_schema():
    """
    Ensure variant_entries has the expected schema:

        card_id   TEXT PRIMARY KEY
        name      TEXT
        variant   TEXT
        level     TEXT
        timestamp TEXT

    Important:
    This version does NOT drop the table if columns differ.
    Dropping the table is exactly the kind of nonsense that makes saved
    variants vanish during updates.
    """
    with _connect() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS variant_entries (
                card_id   TEXT PRIMARY KEY,
                name      TEXT,
                variant   TEXT,
                level     TEXT,
                timestamp TEXT
            );
            """
        )

        cur.execute("PRAGMA table_info(variant_entries);")
        cols = [c[1] for c in cur.fetchall()]

        if "card_id" not in cols:
            raise RuntimeError(
                "variant_entries table exists but is missing card_id. "
                "Refusing to reset the table automatically."
            )

        missing_columns = {
            "name": "TEXT",
            "variant": "TEXT",
            "level": "TEXT",
            "timestamp": "TEXT",
        }

        for col_name, col_type in missing_columns.items():
            if col_name not in cols:
                cur.execute(
                    f"ALTER TABLE variant_entries ADD COLUMN {col_name} {col_type};"
                )

        conn.commit()


# --------------------------------------------------------
# CORE CRUD
# --------------------------------------------------------
def get_all_variant_entries():
    """
    Return a list of dicts:
        {
          "card_id": "...",
          "name": "...",
          "variant": "...",
          "level": "...",
          "timestamp": "..."
        }
    """
    _ensure_schema()

    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT card_id, name, variant, level, timestamp
            FROM variant_entries
            ORDER BY card_id;
            """
        )
        return [dict(row) for row in cur.fetchall()]


def get_variant_for_card(card_id: str):
    """
    Return (variant, level) tuple for a card_id, or (None, None) if not found.
    """
    _ensure_schema()

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT variant, level
            FROM variant_entries
            WHERE card_id = ?;
            """,
            (str(card_id),),
        )
        row = cur.fetchone()

    if not row:
        return None, None

    return row[0], row[1]


def add_or_update_variant(card_id: str, name: str, variant: str, level: str):
    """
    Core upsert function. Always forces level to mirror variant.

    Variant "" or "None" -> level "None"
    """
    _ensure_schema()

    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    final_variant = variant or ""
    if final_variant == "None":
        final_variant = ""

    final_level = final_variant if final_variant else "None"

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO variant_entries (card_id, name, variant, level, timestamp)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(card_id) DO UPDATE SET
                name      = COALESCE(NULLIF(excluded.name, ''), variant_entries.name),
                variant   = excluded.variant,
                level     = excluded.level,
                timestamp = excluded.timestamp;
            """,
            (str(card_id), name, final_variant, final_level, ts),
        )
        conn.commit()


def delete_variant_entry(card_id: str):
    _ensure_schema()

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM variant_entries
            WHERE card_id = ?;
            """,
            (str(card_id),),
        )
        conn.commit()


def normalize_variant_level(value) -> str:
    """Canonicalize stored level text without inferring numeric/color mappings."""
    text = str(value).strip()
    if text.casefold() in {"", "none", "nan", "null", "<na>", "0", "0.0", "false", "no", "normal", "standard"}:
        return "None"
    if text.casefold() in {"red", "orange", "yellow", "green", "blue", "purple"}:
        return text.title()
    return text


def card_has_variant(card_id: str) -> bool:
    variant, level = get_variant_for_card(card_id)
    return (
        normalize_variant_level(level) != "None"
        or normalize_variant_level(variant) != "None"
    )


# --------------------------------------------------------
# BACKWARD-COMPATIBILITY WRAPPERS
# --------------------------------------------------------
def add_variant_entry(card_id: str, variant: str, level: str = None, name: str = ""):
    """
    Legacy-style add. Now forces level to match variant.
    """
    final_variant = variant or ""
    if final_variant == "None":
        final_variant = ""

    final_level = final_variant if final_variant else "None"

    add_or_update_variant(
        card_id=str(card_id),
        name=name or "",
        variant=final_variant,
        level=final_level,
    )


def update_variant_entry(card_id: str, variant: str, level: str = None, name: str = ""):
    """
    Legacy-style update. Always forces level = variant or "None".
    """
    final_variant = variant or ""
    if final_variant == "None":
        final_variant = ""

    final_level = final_variant if final_variant else "None"

    add_or_update_variant(
        card_id=str(card_id),
        name=name or "",
        variant=final_variant,
        level=final_level,
    )


