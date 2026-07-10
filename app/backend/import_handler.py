# app/backend/import_handler.py

from pathlib import Path
from tkinter import filedialog

import pandas as pd

from app.backend.card_pool import prepare_pool
from app.backend.import_cache import save_import_cache
from app.util.settings import Settings


def handle_import(active_profile_name: str = "Default"):
    """
    Run the full import pipeline.

    Steps:
      1. Resolve the saved import path.
      2. Ask the user to select a file when the saved path is invalid.
      3. Load the CSV or Excel file.
      4. Save a normalized local copy to data/import_raw.csv.
      5. Run scoring and card-pool preparation.
      6. Save the scored import cache to SQLite.
      7. Update local import settings.
      8. Return the scored DataFrame and a status message.
    """
    settings = Settings()

    # ----------------------------------------------------------
    # 1. Resolve user-saved import path
    # ----------------------------------------------------------

    raw_path = (
        Path(settings.import_path)
        if settings.import_path
        else None
    )

    if raw_path is None or not raw_path.exists():
        selected = filedialog.askopenfilename(
            title="Select OOTP export file",
            filetypes=[
                ("CSV files", "*.csv"),
                ("Excel files", "*.xlsx;*.xlsm"),
                ("All files", "*.*"),
            ],
        )

        if not selected:
            return None, "Import cancelled."

        file_path = Path(selected)
        settings.import_path = str(file_path)

    else:
        if raw_path.is_dir():
            file_path = raw_path / "pt_card_list.csv"
        else:
            file_path = raw_path

        if not file_path.exists():
            selected = filedialog.askopenfilename(
                title="Select OOTP export file",
                filetypes=[
                    ("CSV files", "*.csv"),
                    ("Excel files", "*.xlsx;*.xlsm"),
                    ("All files", "*.*"),
                ],
            )

            if not selected:
                return None, "Import cancelled."

            file_path = Path(selected)
            settings.import_path = str(file_path)

    # ----------------------------------------------------------
    # 2. Load raw file
    # ----------------------------------------------------------

    try:
        if file_path.suffix.lower() == ".csv":
            # PT27 exports one extra trailing blank field per row.
            # index_col=False prevents pandas from using Card Title
            # as the DataFrame index.
            raw_df = pd.read_csv(
                file_path,
                index_col=False,
            )
        else:
            raw_df = pd.read_excel(file_path)

    except Exception as exc:
        return None, f"Failed to read file:\n{exc}"

    # ----------------------------------------------------------
    # 3. Save normalized local import copy
    # ----------------------------------------------------------

    project_root = Path(__file__).resolve().parents[2]
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    stored_import = data_dir / "import_raw.csv"

    try:
        raw_df.to_csv(
            stored_import,
            index=False,
        )
    except Exception as exc:
        print(
            "Warning: failed to write import_raw.csv:",
            exc,
        )

    # ----------------------------------------------------------
    # 4. Run scoring and card-pool preparation
    # ----------------------------------------------------------

    try:
        scored_df = prepare_pool(
            stored_import,
            active_profile_name=active_profile_name,
            debug_output=False,
        )
    except Exception as exc:
        return None, f"Error during prepare_pool():\n{exc}"

    # ----------------------------------------------------------
    # 5. Save completed scored import to SQLite cache
    # ----------------------------------------------------------

    try:
        save_import_cache(scored_df)
    except Exception as exc:
        print(
            "Warning: failed to save import cache:",
            exc,
        )

    # ----------------------------------------------------------
    # 6. Update settings metadata
    # ----------------------------------------------------------

    settings.last_import_timestamp = settings.timestamp()
    settings.total_cards_last_import = len(raw_df)
    settings.save()

    # ----------------------------------------------------------
    # 7. Return success
    # ----------------------------------------------------------

    message = (
        f"Loaded {len(raw_df)} cards from:\n"
        f"{file_path}"
    )

    return scored_df, message