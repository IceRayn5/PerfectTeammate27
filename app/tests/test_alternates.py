import pandas as pd

from app.backend.roster_regular import build_regular_roster
from app.backend.roster_utils import get_player_name, get_all_alternates

df = pd.read_excel("data/ScoredOutput.xlsx")

# Ensure PlayerName exists for hitters tests
df["PlayerName"] = df.apply(get_player_name, axis=1)

# Build a full regular roster
roster = build_regular_roster(
    df=df,
    total_pitchers=12,
    min_starters=5,
    min_control=55,
    use_dh=True,
    variant_limit=999,
)

# Generate alternates
alts = get_all_alternates(
    df=df,
    roster_df=roster,
    min_control=55,
    use_dh=True,
)

print("\nSP Alternates:")
print(alts["pitchers"]["SP"])


