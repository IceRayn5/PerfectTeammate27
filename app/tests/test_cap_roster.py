from pathlib import Path
from app.backend.card_pool import prepare_pool
from app.backend.roster_cap import CapRosterConfig, build_cap_roster, validate_cap_roster

csv_path = Path("data/ScoredOutput.xlsx")
pool_df = prepare_pool(csv_path)

config = CapRosterConfig(
    cap=1500,
    min_salary=40,
    roster_size=26,
    num_pitchers=12,
    num_starters=4,
    use_dh=True,
    pct_hitters=0.50,
    pct_sp=0.25,
    pct_rp=0.15,
    pct_bench=0.10,
    strictness="balanced",
    score_col="TotalScore",
    value_col="Card Value",
    is_pitcher_col="IsPitcher",
    is_starter_elig_col="IsStarterEligible",
)

roster_df, summary = build_cap_roster(pool_df, config)
validation = validate_cap_roster(roster_df, config)

print(summary)
print(validation)


