import pandas as pd
from app.backend.roster_utils import get_eligible_positions

# Load the scored output
df = pd.read_excel("data/ScoredOutput.xlsx")  # first sheet is fine

# Add a new column with the Python-generated eligible positions
df["EligiblePositions"] = df.apply(get_eligible_positions, axis=1)

# Show a few sample rows so we can sanity-check
cols_to_show = [
    "Card ID",
    "Level",
    "Variant",
    "Score_Best",
    "Score_C",
    "Score_1B",
    "Score_2B",
    "Score_3B",
    "Score_SS",
    "Score_LF",
    "Score_CF",
    "Score_RF",
    "EligiblePositions",
]

print(df[cols_to_show].head(15).to_string(index=False))
