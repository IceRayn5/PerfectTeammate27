import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List

# ------------------------------------------------------------
# Database path: project_root / data / perfect_teammate.db
# ------------------------------------------------------------
# Current file: app/backend/profiles.py
# project_root = parents[2]
DB_PATH = Path(__file__).resolve().parents[2] / "data" / "perfect_teammate.db"


def _connect():
    """Internal helper for opening a SQLite connection."""
    return sqlite3.connect(DB_PATH)


# ============================================================
# PROFILE OPERATIONS
# ============================================================

def save_profile(profile_name: str, data: dict) -> None:
    """
    Save a new profile or update an existing one.
    `data` is a dict such as:
        { "Batting": {...}, "Pitching": {...} }
    """
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    payload = json.dumps(data, ensure_ascii=False, indent=2)

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO profiles (
                profile_name, created_at, updated_at, modifiers_json
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(profile_name) DO UPDATE SET
                updated_at = excluded.updated_at,
                modifiers_json = excluded.modifiers_json
        """, (profile_name, now, now, payload))
        conn.commit()


def load_profile(profile_name: str) -> Optional[dict]:
    """Return the decoded profile data, or None if it does not exist."""
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT modifiers_json FROM profiles WHERE profile_name = ?",
            (profile_name,)
        )
        row = cur.fetchone()

    if not row or row[0] is None:
        return None

    try:
        return json.loads(row[0])
    except Exception:
        return None


def delete_profile(profile_name: str) -> bool:
    """Delete a profile. Returns True if deleted, False if not found."""
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM profiles WHERE profile_name = ?",
            (profile_name,)
        )
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted


def list_profiles() -> List[str]:
    """Return a list of all saved profile names."""
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT profile_name FROM profiles ORDER BY profile_name COLLATE NOCASE"
        )
        rows = cur.fetchall()

    return [r[0] for r in rows] if rows else []


# ============================================================
# DEFAULT PROFILE SUPPORT
# ============================================================

def save_default_profile(batting_df, pitching_df) -> None:
    """
    Save a 'Default' profile generated from the modifier DataFrames.
    """
    data = {
        "Batting": batting_df.to_dict(orient="list"),
        "Pitching": pitching_df.to_dict(orient="list"),
    }
    save_profile("Default", data)
