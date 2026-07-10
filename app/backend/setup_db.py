# app/backend/setup_db.py

import sqlite3
from pathlib import Path


# Project-local database used for import cache and application tables.
DB_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "perfect_teammate.db"
)


def main() -> None:
    """Create the project database and required tables if needed."""

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()

        # ---------------------------------------------------------
        # TABLE: profiles
        # ---------------------------------------------------------
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                profile_name   TEXT PRIMARY KEY,
                created_at     TEXT,
                updated_at     TEXT,
                modifiers_json TEXT
            );
            """
        )

        # ---------------------------------------------------------
        # TABLE: settings
        # ---------------------------------------------------------
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )

        # ---------------------------------------------------------
        # TABLE: import_cache
        # ---------------------------------------------------------
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS import_cache (
                id        INTEGER PRIMARY KEY CHECK(id = 1),
                json_data TEXT
            );
            """
        )

        # ---------------------------------------------------------
        # TABLE: variant_entries
        # ---------------------------------------------------------
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS variant_entries (
                "Card ID" TEXT PRIMARY KEY,
                "Level"   TEXT
            );
            """
        )

        conn.commit()