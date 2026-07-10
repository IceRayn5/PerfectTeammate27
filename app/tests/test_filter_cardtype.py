# ------------------------------------------------------------
# Universal test-file header for PerfectTeammate
# Ensures tests run correctly regardless of working directory.
# ------------------------------------------------------------
import sys
from pathlib import Path

# Add project root to module search path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

# Path to the Excel workbook
EXCEL_FILE = PROJECT_ROOT / "data" / "Perfect Teammate.xlsm"
# ------------------------------------------------------------

import pandas as pd
from app.filters.filters import FilterSpec, filter_cards

# Load both sheets
import_df = pd.read_excel(EXCEL_FILE, sheet_name="Import Sheet", header=1)
lookup_df = pd.read_excel(EXCEL_FILE, sheet_name="Lookup Tables")

# Filter for only owned cards of type Snapshot or Future Legend
spec = FilterSpec(
    owned_only=True,
    card_types={"(G) Snapshot", "(F) Future Legend"},
)

filtered = filter_cards(import_df, spec, lookup_df=lookup_df, tier_df=None)

print(f"Original: {len(import_df)}")
print(f"Filtered: {len(filtered)}")
print(filtered.head())

