# app/backend/customization.py

import os
import shutil
import sqlite3
import json
from datetime import datetime
from pathlib import Path

import pandas as pd


# ------------------------------------------------------------
# PERSISTENT USER DATA LOCATION
# ------------------------------------------------------------
# Old behavior:
#   project_root / data / perfect_teammate.db
#
# New behavior:
#   C:\Users\<user>\AppData\Local\PerfectTeammate27\perfect_teammate.db
#
# This keeps custom modifier profiles from being wiped when the code folder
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
    _migrate_old_db_if_needed()
    return sqlite3.connect(str(DB_PATH))


# ------------------------------------------------------------
# SCHEMA SAFETY
# ------------------------------------------------------------
def _ensure_profiles_schema():
    """
    Ensure the profiles table exists.

    Expected schema:
        profile_name   TEXT PRIMARY KEY
        created_at     TEXT
        updated_at     TEXT
        modifiers_json TEXT
    """
    with _connect() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                profile_name   TEXT PRIMARY KEY,
                created_at     TEXT,
                updated_at     TEXT,
                modifiers_json TEXT
            );
            """
        )

        cur.execute("PRAGMA table_info(profiles);")
        cols = [c[1] for c in cur.fetchall()]

        required_columns = {
            "created_at": "TEXT",
            "updated_at": "TEXT",
            "modifiers_json": "TEXT",
        }

        if "profile_name" not in cols:
            raise RuntimeError(
                "profiles table exists but is missing profile_name. "
                "Refusing to reset modifier profiles automatically."
            )

        for col_name, col_type in required_columns.items():
            if col_name not in cols:
                cur.execute(
                    f"ALTER TABLE profiles ADD COLUMN {col_name} {col_type};"
                )

        conn.commit()


# ------------------------------------------------------------
# LIST PROFILES
# ------------------------------------------------------------
def list_profiles():
    _ensure_profiles_schema()

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT profile_name FROM profiles ORDER BY profile_name;")
        rows = cur.fetchall()

    names = [r[0] for r in rows] if rows else []

    if "Default" not in names:
        names.insert(0, "Default")

    return names


# ------------------------------------------------------------
# LOAD PROFILE
# ------------------------------------------------------------
def load_profile(profile_name):
    _ensure_profiles_schema()

    if not profile_name:
        return load_default_profile()

    if profile_name == "Default":
        return load_default_profile()

    with _connect() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            SELECT modifiers_json
            FROM profiles
            WHERE profile_name = ?;
            """,
            (profile_name,),
        )
        row = cur.fetchone()

    if row and row[0]:
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return load_default_profile()

    return load_default_profile()


# ------------------------------------------------------------
# SAVE PROFILE
# ------------------------------------------------------------
def save_profile(profile_name, data):
    _ensure_profiles_schema()

    name = (profile_name or "").strip()
    if not name:
        raise ValueError("Profile name cannot be blank.")

    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    payload = json.dumps(data, ensure_ascii=False, indent=2)

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO profiles (profile_name, created_at, updated_at, modifiers_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(profile_name) DO UPDATE SET
                updated_at     = excluded.updated_at,
                modifiers_json = excluded.modifiers_json;
            """,
            (name, now, now, payload),
        )
        conn.commit()


def delete_profile(profile_name: str):
    _ensure_profiles_schema()
    name = (profile_name or "").strip()
    if not name or name == "Default":
        return
    from app.backend.builder_settings import ensure_schema
    with _connect() as conn:
        ensure_schema(conn)
        conn.execute("DELETE FROM roster_builder_settings WHERE profile_name=?", (name,))
        conn.execute("DELETE FROM profiles WHERE profile_name=?", (name,))


def rename_profile(old_name, new_name):
    """Move the named profile and all of its saved builder setups atomically."""
    _ensure_profiles_schema()
    new_name = (new_name or "").strip()
    if old_name == "Default" or not new_name or new_name == "Default":
        raise ValueError("Select a named profile and supply a new, non-Default name.")
    if old_name == new_name:
        return
    from app.backend.builder_settings import ensure_schema
    with _connect() as conn:
        ensure_schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM profiles WHERE profile_name=?", (new_name,)).fetchone():
            raise ValueError(f"Profile '{new_name}' already exists.")
        cur = conn.execute("UPDATE profiles SET profile_name=? WHERE profile_name=?", (new_name, old_name))
        if not cur.rowcount:
            raise ValueError("Profile no longer exists.")
        conn.execute("UPDATE roster_builder_settings SET profile_name=? WHERE profile_name=?", (new_name, old_name))


# ------------------------------------------------------------
# DEFAULT PROFILE
# ------------------------------------------------------------
def get_default_profile():
    return "Default"


def load_default_profile():
    from app.backend.customization_defaults import DEFAULT_PROFILE
    return DEFAULT_PROFILE


# ------------------------------------------------------------
# BUILD DATAFRAMES FOR SCORING
# ------------------------------------------------------------
def build_modifiers_dfs(profile: dict):
    """
    Convert JSON -> clean, complete DataFrames for scoring.

    Guarantees:
      - all positions exist for each stat
      - no missing keys
      - no strings sneaking through
      - numeric values only
    """

    # Full set of batting/fielding positions the scorer expects
    BF_POSITIONS = ["1B", "2B", "3B", "SS", "LF", "CF", "RF", "C", "DH"]

    # Batting/fielding sections
    batting_sections = [
        "Batting",
        "Defense - Infield",
        "Defense - Outfield",
        "Defense - Catcher",
        "Speed",
    ]

    bf_rows = []

    for section in batting_sections:
        stat_map = profile.get(section, {})

        for stat_name, raw_pos_dict in stat_map.items():
            pos_dict = raw_pos_dict if isinstance(raw_pos_dict, dict) else {}

            row = {"Stat": stat_name}

            for pos in BF_POSITIONS:
                val = pos_dict.get(pos, 0.0)

                try:
                    row[pos] = float(val)
                except Exception:
                    row[pos] = 0.0

            bf_rows.append(row)

    modifiers_df = pd.DataFrame(
        bf_rows,
        columns=["Stat"] + BF_POSITIONS,
    )

    # Pitching
    pitch_sections = profile.get("Pitching", {})
    pitch_rows = []

    for stat_name, raw_roles in pitch_sections.items():
        role_dict = raw_roles if isinstance(raw_roles, dict) else {}

        def safe_float(x):
            try:
                return float(x)
            except Exception:
                return 0.0

        pitch_rows.append(
            {
                "Stat": stat_name,
                "SP": safe_float(role_dict.get("SP", 0.0)),
                "RP": safe_float(role_dict.get("RP", 0.0)),
                "CL": safe_float(role_dict.get("CL", 0.0)),
            }
        )

    pitch_mods_df = pd.DataFrame(
        pitch_rows,
        columns=["Stat", "SP", "RP", "CL"],
    )

    return modifiers_df, pitch_mods_df


