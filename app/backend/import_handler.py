"""Validate and score a source before atomically publishing a tracked import."""
from datetime import datetime
from pathlib import Path
from tkinter import filedialog
import os
import tempfile

from app.backend.card_pool import prepare_raw_pool
from app.backend.collection_history import read_source, commit_import, summary_text
from app.util.settings import Settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _legacy_exports(raw, scored):
    """Maintain legacy files for external/manual use, never as tracked truth.

    The persistent DB is already committed. A blocked compatibility write
    (e.g. an open Excel file) does not invalidate the authoritative collection.
    """
    data = PROJECT_ROOT / "data"
    data.mkdir(parents=True, exist_ok=True)
    warnings = []
    for name, frame, excel in (("import_raw.csv", raw, False), ("ScoredOutput.xlsx", scored, True)):
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=data, suffix=Path(name).suffix, delete=False) as handle:
                temp = Path(handle.name)
            if excel:
                frame.to_excel(temp, index=False)
            else:
                frame.to_csv(temp, index=False)
            os.replace(temp, data / name)
        except Exception as exc:
            warnings.append(f"Could not refresh {name}: {exc}")
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
    return warnings


def handle_import(active_profile_name="Default"):
    settings = Settings()
    raw_path = Path(settings.import_path) if settings.import_path else None
    file_path = raw_path / "pt_card_list.csv" if raw_path and raw_path.is_dir() else raw_path
    if file_path is None or not file_path.is_file():
        selected = filedialog.askopenfilename(
            title="Select OOTP export file",
            filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx *.xlsm"), ("All files", "*.*")],
        )
        if not selected:
            return None, "Import cancelled."
        file_path = Path(selected)
    try:
        file_path = file_path.resolve()
        stat_before = file_path.stat()
        raw, cards = read_source(file_path)
        stat_after = file_path.stat()
        if (stat_before.st_mtime_ns, stat_before.st_size) != (stat_after.st_mtime_ns, stat_after.st_size):
            raise ValueError("The source file changed while it was being read. Please retry.")
        modified = datetime.fromtimestamp(stat_after.st_mtime).astimezone().isoformat(timespec="seconds")
        scored = prepare_raw_pool(raw.copy(), active_profile_name=active_profile_name, write_outputs=False)
        if scored is None or scored.empty:
            raise ValueError("Scoring returned no cards.")
        state = commit_import(raw, cards, scored, file_path, modified)
    except Exception as exc:
        return None, f"Import failed. Previous collection was retained.\n{exc}"

    warnings = []
    try:
        warnings.extend(_legacy_exports(raw, scored))
    except Exception as exc:
        warnings.append(f"Could not refresh compatibility files: {exc}")
    try:
        settings.import_path = str(file_path) if raw_path is None or not raw_path.is_dir() or file_path != raw_path / "pt_card_list.csv" else str(raw_path)
        settings.last_import_timestamp = state["latest"]["timestamp"]
        settings.total_cards_last_import = state["catalog_count"]
        settings.save()
    except Exception as exc:
        warnings.append(f"Could not update import preferences: {exc}")
    message = (f"Imported {state['catalog_count']:,} catalog cards from {file_path.name}.\n"
               f"Owned: {state['owned_count']:,} of {state['catalog_count']:,}\n"
               f"{summary_text(state['latest'])}")
    if state["latest"]["notices"]:
        message += f"\nSaved override notices: {len(state['latest']['notices'])}"
    if warnings:
        message += "\n\nCollection saved. Compatibility warnings:\n" + "\n".join(warnings)
    return scored, message
