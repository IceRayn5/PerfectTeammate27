import pandas as pd
from app.backend.roster_regular import build_regular_roster

df = pd.read_excel("data/ScoredOutput.xlsx")  # scored data

# Let's test a very simple case:
# 12 total pitchers
# minimum 5 starters
# minimum control 55
# DH = True or False (doesn't matter yet)
# variant limit = 999 for now (we'll enforce later)

roster_p = build_regular_roster(
    df=df,
    total_pitchers=12,
    min_starters=5,
    min_control=55,
    use_dh=True,
    variant_limit=999,
)

print("Selected pitchers:", len(roster_p))
print(roster_p[["Card ID", "Score_SP", "Score_P", "Control", "Variant"]].head(20).to_string(index=False))
