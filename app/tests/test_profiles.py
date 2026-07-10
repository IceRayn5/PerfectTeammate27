# ------------------------------------------------------------
# Universal test-file header for PerfectTeammate
# Ensures tests run correctly regardless of working directory.
# ------------------------------------------------------------
import sys
from pathlib import Path

# Add project root to module search path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
# ------------------------------------------------------------

from app.profiles.profile_manager import (
    list_profiles,
    load_profile,
    save_profile,
    delete_profile,
)

# ------------------------------------------------------------
# Test logic
# ------------------------------------------------------------

print("BEFORE:")
list_profiles()

print("\nLoading Default profile...")
data = load_profile("Default")

if data:
    print("\nSaving a copy as 'Test Copy'...")
    save_profile("Test Copy", data)
else:
    print("Default profile missing or empty.")

print("\nAFTER SAVE:")
list_profiles()

print("\nDeleting 'Test Copy'...")
delete_profile("Test Copy")

print("\nFINAL STATE:")
list_profiles()

