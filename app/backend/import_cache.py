# app/backend/import_cache.py

from pathlib import Path
import sqlite3
import json
import pandas as pd

# ============================================================
#  PROJECT ROOT (same method used in main_app.py)
# ============================================================
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = PROJECT_ROOT / "data" / "perfect_teammate.db"


def _connect():
    """Return a SQLite connection to the correct DB."""
    return sqlite3.connect(DB_PATH)


# ============================================================
#  SAVE IMPORT CACHE
# ============================================================
def save_import_cache(df):
    """Save scored DataFrame as JSON inside import_cache table (id=1)."""
    if df is None or df.empty:
        return

    payload = json.dumps(df.to_dict(orient="records"), ensure_ascii=False)

    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO import_cache (id, json_data)
            VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET json_data = excluded.json_data;
            """,
            (payload,),
        )
        conn.commit()


# ============================================================
#  LOAD IMPORT CACHE
# ============================================================
def load_import_cache():
    """Return cached DataFrame or None if unavailable."""
    from app.backend.collection_history import read_tracked_scored
    tracked = read_tracked_scored()
    if tracked is not None:
        return tracked
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT json_data FROM import_cache WHERE id = 1;")
        row = cur.fetchone()

    if not row or not row[0]:
        return None

    try:
        return pd.DataFrame.from_records(json.loads(row[0]))
    except Exception:
        return None
