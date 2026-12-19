"""Private per-profile builder configuration, independent of modifier CSV."""
import json
from app.backend import customization

BUILDERS = ("Regular", "Cap", "Slot")


def ensure_schema(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS roster_builder_settings (
            profile_name TEXT NOT NULL,
            builder TEXT NOT NULL,
            settings_json TEXT NOT NULL,
            PRIMARY KEY (profile_name, builder)
        )
    """)


def is_saved_profile(name):
    return bool(name and name != "Default" and name in customization.list_profiles())


def load_settings(name, builder):
    if builder not in BUILDERS:
        raise ValueError("Unknown roster builder.")
    if not is_saved_profile(name):
        return None
    with customization._connect() as conn:
        ensure_schema(conn)
        row = conn.execute(
            "SELECT settings_json FROM roster_builder_settings WHERE profile_name=? AND builder=?",
            (name, builder),
        ).fetchone()
    if row is None:
        return None
    data = json.loads(row[0])
    if not isinstance(data, dict):
        raise ValueError("Invalid stored roster settings; existing data was not changed.")
    return data


def save_settings(name, setups):
    """Save only explicitly supplied builders, in one transaction."""
    if not name or name == "Default":
        raise ValueError("Save a named modifier profile first.")
    if not setups or any(builder not in BUILDERS for builder in setups):
        raise ValueError("Unknown or missing roster builder.")
    customization._ensure_profiles_schema()
    with customization._connect() as conn:
        ensure_schema(conn)
        # Lock before checking identity so a concurrent delete cannot orphan settings.
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM profiles WHERE profile_name=?", (name,)).fetchone():
            raise ValueError("Modifier profile no longer exists.")
        for builder, data in setups.items():
            if data is None:  # Explicit save of exact standard defaults clears this builder only.
                conn.execute("DELETE FROM roster_builder_settings WHERE profile_name=? AND builder=?",
                             (name, builder))
                continue
            conn.execute("""
                INSERT INTO roster_builder_settings VALUES (?, ?, ?)
                ON CONFLICT(profile_name, builder) DO UPDATE SET settings_json=excluded.settings_json
            """, (name, builder, json.dumps(data, allow_nan=False)))
