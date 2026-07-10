import pandas as pd
from app.backend.roster_regular import build_regular_roster
from app.backend.roster_utils import get_player_name


df = pd.read_excel("data/ScoredOutput.xlsx")
# Not strictly needed here since build_regular_roster does it,
# but harmless if left in:
df["PlayerName"] = df.apply(get_player_name, axis=1)

roster = build_regular_roster(
    df=df,
    total_pitchers=12,
    min_starters=5,
    min_control=55,
    use_dh=True,
    variant_limit=26,  # effectively "no limit" in most cases
)

print("Roster size:", len(roster))
print(roster[["Card ID", "PlayerName"]].to_string(index=False))
