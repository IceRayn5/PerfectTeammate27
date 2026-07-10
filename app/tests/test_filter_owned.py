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

# Load the Import Sheet
df = pd.read_excel(EXCEL_FILE, sheet_name="Import Sheet", header=1)

# Apply the owned-only filter
spec = FilterSpec(owned_only=True)
filtered = filter_cards(df, spec)

print(f"Original: {len(df)} cards")
print(f"Filtered: {len(filtered)} cards")
print(filtered.head())
