import pandas as pd
from pathlib import Path


# The scoring columns required for the pool to be usable
REQUIRED_SCORE_COLS = [
    "Score_C",
    "Score_1B",
    "Score_2B",
    "Score_3B",
    "Score_SS",
    "Score_LF",
    "Score_CF",
    "Score_RF",
    "Score_DH",
    "Score_SP",
    "Score_P",
]


# ================================================================
# Load base card list (CSV or Excel)
# ================================================================

def load_card_list(path: Path) -> pd.DataFrame:
    """
    Load a scored card list from CSV or Excel.

    The file must already contain all required scoring columns.
    """
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, index_col=False)
    elif path.suffix.lower() in (".xlsx", ".xlsm"):
        df = pd.read_excel(path)
    else:
        raise ValueError(f"Unsupported file type: {path.suffix}")

    missing = [
        column
        for column in REQUIRED_SCORE_COLS
        if column not in df.columns
    ]

    if missing:
        raise ValueError(f"Missing scoring columns: {missing}")

    for column in REQUIRED_SCORE_COLS:
        df[column] = (
            pd.to_numeric(df[column], errors="coerce")
            .fillna(0)
            .astype(float)
        )

    return df


# ================================================================
# Role and position flags
# ================================================================

def add_role_flags(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add pitcher and starter-eligibility flags.
    """
    df = df.copy()

    df["Score_P"] = (
        pd.to_numeric(df.get("Score_P", 0), errors="coerce")
        .fillna(0)
    )

    df["Score_SP"] = (
        pd.to_numeric(df.get("Score_SP", 0), errors="coerce")
        .fillna(0)
    )

    df["IsPitcher"] = (
        (df["Score_P"] > 0)
        | (df["Score_SP"] > 0)
    )

    df["IsStarterEligible"] = df["Score_SP"] > 0

    return df


def add_positional_flags(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add playable-position flags and the EligiblePositions display field.
    """
    df = df.copy()

    score_columns = [
        "Score_C",
        "Score_1B",
        "Score_2B",
        "Score_3B",
        "Score_SS",
        "Score_LF",
        "Score_CF",
        "Score_RF",
        "Score_DH",
    ]

    for column in score_columns:
        df[column] = (
            pd.to_numeric(df.get(column, 0), errors="coerce")
            .fillna(0)
        )

    df["CanPlay_C"] = (df["Score_C"] > 0).astype(int)
    df["CanPlay_1B"] = (df["Score_1B"] > 0).astype(int)
    df["CanPlay_2B"] = (df["Score_2B"] > 0).astype(int)
    df["CanPlay_3B"] = (df["Score_3B"] > 0).astype(int)
    df["CanPlay_SS"] = (df["Score_SS"] > 0).astype(int)
    df["CanPlay_LF"] = (df["Score_LF"] > 0).astype(int)
    df["CanPlay_CF"] = (df["Score_CF"] > 0).astype(int)
    df["CanPlay_RF"] = (df["Score_RF"] > 0).astype(int)
    df["CanPlay_DH"] = (df["Score_DH"] > 0).astype(int)

    hitter_position_columns = [
        "CanPlay_C",
        "CanPlay_1B",
        "CanPlay_2B",
        "CanPlay_3B",
        "CanPlay_SS",
        "CanPlay_LF",
        "CanPlay_CF",
        "CanPlay_RF",
        "CanPlay_DH",
    ]

    df.loc[
        df["IsPitcher"] == 1,
        hitter_position_columns,
    ] = 0

    def eligible_positions(row) -> str:
        if row["IsPitcher"] == 1:
            return "P"

        positions = [
            column.split("_", maxsplit=1)[1]
            for column in hitter_position_columns
            if row[column] == 1
        ]

        return ", ".join(positions)

    df["EligiblePositions"] = df.apply(
        eligible_positions,
        axis=1,
    )

    return df


def add_total_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add the TotalScore field used downstream by roster preparation.
    """
    df = df.copy()

    if "Score_Best" in df.columns:
        df["Score_Best"] = (
            pd.to_numeric(df["Score_Best"], errors="coerce")
            .fillna(0)
        )

        df["TotalScore"] = df["Score_Best"]
    else:
        df["TotalScore"] = 0

    return df


# ================================================================
# Main pool-preparation pipeline
# ================================================================

def prepare_pool(
    file_path: Path,
    active_profile_name: str = "Default",
    debug_output: bool = False,
    write_outputs: bool = True,
) -> pd.DataFrame:
    """
    Load, score, prepare, and save the active card pool.

    ScoredOutput.xlsx is always written because the application uses it
    as its scored-data cache.

    The debug CSV is written only when debug_output is explicitly enabled.
    """

    # ------------------------------------------------------------
    # 1. Load source file
    # ------------------------------------------------------------

    if file_path.suffix.lower() == ".csv":
        raw_df = pd.read_csv(
            file_path,
            index_col=False,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
        )
    else:
        raw_df = pd.read_excel(
            file_path,
            dtype=str,
        )

    return prepare_raw_pool(raw_df, active_profile_name, debug_output, write_outputs)


def prepare_raw_pool(
    raw_df: pd.DataFrame,
    active_profile_name: str = "Default",
    debug_output: bool = False,
    write_outputs: bool = True,
) -> pd.DataFrame:
    """Score source data without overwriting the active cache during validation."""
    # ------------------------------------------------------------
    # 2. Run full scoring pipeline
    # ------------------------------------------------------------

    from app.backend.scoring import run_full_scoring_pipeline

    scored_df = run_full_scoring_pipeline(
        raw_df,
        active_profile_name=active_profile_name,
    )

    # ------------------------------------------------------------
    # 3. Add role, position, and total-score fields
    # ------------------------------------------------------------

    scored_df = add_role_flags(scored_df)
    scored_df = add_positional_flags(scored_df)
    scored_df = add_total_score(scored_df)

    # ------------------------------------------------------------
    # 4. Resolve output paths
    # ------------------------------------------------------------

    if not write_outputs:
        return scored_df

    project_root = Path(__file__).resolve().parents[2]
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    scored_output_path = data_dir / "ScoredOutput.xlsx"
    debug_output_path = data_dir / "debug_prepared_pool.csv"

    # ------------------------------------------------------------
    # 5. Save required and optional outputs
    # ------------------------------------------------------------

    scored_df.to_excel(
        scored_output_path,
        index=False,
    )

    if debug_output:
        scored_df.to_csv(
            debug_output_path,
            index=False,
        )

    return scored_df


# ================================================================
# Convenience wrapper for UI calls
# ================================================================

def load_pool(
    csv_path: Path,
    active_profile_name: str = "Default",
) -> pd.DataFrame:
    """
    Load and prepare a card pool without generating debug output.
    """
    return prepare_pool(
        csv_path,
        active_profile_name=active_profile_name,
        debug_output=False,
    )