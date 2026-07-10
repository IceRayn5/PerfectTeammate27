from pathlib import Path
import json
from datetime import datetime


# -----------------------------------------------------------
# Default values (used on first run or if settings.json is missing)
# -----------------------------------------------------------

DEFAULT_SETTINGS = {
    "import_path": str(
        Path.home()
        / "Documents"
        / "Out of the Park Developments"
        / "OOTP Baseball 27"
        / "online_data"
    ),
    "import_filename": "pt_card_list.csv",
    "last_import_timestamp": None,
    "total_cards_last_import": 0,
}


# -----------------------------------------------------------
# Path to settings.json
# -----------------------------------------------------------

SETTINGS_FILE = (
    Path(__file__).resolve().parent.parent / "data" / "settings.json"
)


# -----------------------------------------------------------
# Raw load/save helpers
# -----------------------------------------------------------

def load_settings() -> dict:
    """Load settings.json from disk or return default settings."""

    if not SETTINGS_FILE.exists():
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()

    updated = DEFAULT_SETTINGS.copy()
    updated.update(data)
    return updated


def save_settings(data: dict) -> None:
    """Save application settings to the local settings file."""

    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


# -----------------------------------------------------------
# Settings class used by the application
# -----------------------------------------------------------

class Settings:
    def __init__(self):
        self._data = load_settings()

    @property
    def import_path(self):
        return self._data.get("import_path")

    @import_path.setter
    def import_path(self, value):
        self._data["import_path"] = value

    @property
    def import_filename(self):
        return self._data.get("import_filename")

    @import_filename.setter
    def import_filename(self, value):
        self._data["import_filename"] = value

    @property
    def last_import_timestamp(self):
        return self._data.get("last_import_timestamp")

    @last_import_timestamp.setter
    def last_import_timestamp(self, value):
        self._data["last_import_timestamp"] = value

    @property
    def total_cards_last_import(self):
        return self._data.get("total_cards_last_import")

    @total_cards_last_import.setter
    def total_cards_last_import(self, value):
        self._data["total_cards_last_import"] = value

    def save(self):
        save_settings(self._data)

    @staticmethod
    def timestamp():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")