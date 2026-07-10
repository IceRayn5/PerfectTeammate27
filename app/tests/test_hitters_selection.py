import pandas as pd
from app.backend.roster_regular import select_starting_lineup
from app.backend.roster_utils import get_player_name

df = pd.read_excel("data/ScoredOutput.xlsx")

# REQUIRED for hitter selection
df["PlayerName"] = df.apply(get_player_name, axis=1)

lineup = select_starting_lineup(
    df=df,
    used_ids=set(),
    used_players=set(),
    variant_limit=999,
    current_variants=[],
    use_dh=True,
)

print("Selected hitters:", len(lineup))
print(lineup[["Card ID", "PlayerName"]].head(20).to_string(index=False))



