import pandas as pd
from app.filters.filters import apply_filters, FilterSpec

# 1. Load the raw import data
df = pd.read_excel("data/Perfect Teammate.xlsm", sheet_name="Import Sheet", header=1)

# 2. Load lookup tables
lookup_df = pd.read_excel("data/Perfect Teammate.xlsm", sheet_name="Lookup Tables")
tier_df   = pd.read_excel("data/Perfect Teammate.xlsm", sheet_name="Batting Modifiers")  # or correct sheet

# 3. Filter spec (no filters)
spec = FilterSpec(
    owned_only=False,
    card_types=set(),
    levels=set(),
    year_min=None,
    year_max=None,
    player_type=None,
)

# 4. Run filters
df_filtered = apply_filters(
    df=df,
    spec=spec,
    lookup_tables_df=lookup_df,
    tier_df=tier_df,
    colmap=None,
)

print("Filtered rows:", len(df_filtered))
print("Columns:", df_filtered.columns.tolist())
