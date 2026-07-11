# app/backend/scoring.py

from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from app.backend import customization
from app.backend.variant_entries import DB_PATH


# ================================================================
# Generic helpers
# ================================================================

def _ensure_columns(df: pd.DataFrame, columns, default=0):
    """
    Ensure the dataframe contains all requested columns.
    Missing columns are added with the provided default value.
    """
    df = df.copy()

    for col in columns:
        if col not in df.columns:
            df[col] = default

    return df


def _to_numeric_series(series, default=0.0):
    return pd.to_numeric(
        series,
        errors="coerce",
    ).fillna(default)


def _normalize_text_key(series: pd.Series) -> pd.Series:
    """
    Normalize merge keys to safe strings.
    """
    return (
        series
        .fillna("")
        .astype(str)
        .str.strip()
    )


# ================================================================
# Normalization helpers
# ================================================================

def normalize_0_2500(arr):
    arr = np.asarray(
        arr,
        dtype=float,
    )

    if arr.size == 0:
        return np.array(
            [],
            dtype=float,
        )

    if np.isnan(arr).all():
        return np.round(
            np.zeros_like(arr),
            2,
        )

    mn = np.nanmin(arr)
    mx = np.nanmax(arr)

    if mx == mn:
        return np.round(
            np.zeros_like(arr),
            2,
        )

    return np.round(
        (
            (arr - mn)
            / (mx - mn)
        )
        * 2500,
        2,
    )


def normalize_masked(
    arr: np.ndarray,
    mask: np.ndarray,
) -> np.ndarray:
    arr = np.asarray(
        arr,
        dtype=float,
    )

    mask = np.asarray(
        mask,
        dtype=bool,
    )

    out = np.zeros_like(
        arr,
        dtype=float,
    )

    if (
        arr.size == 0
        or mask.size == 0
        or not mask.any()
    ):
        return out

    sub = arr[mask]

    if (
        sub.size == 0
        or np.isnan(sub).all()
    ):
        return out

    mn = np.nanmin(sub)
    mx = np.nanmax(sub)

    if mx != mn:
        out[mask] = np.round(
            (
                (sub - mn)
                / (mx - mn)
            )
            * 2500,
            2,
        )

    return out


# ================================================================
# Hitter scoring
# ================================================================

def calc_position_scores(
    df,
    modifiers_df,
    variant_bonus,
    positions,
):
    df = df.copy()

    for pos in positions:
        if pos not in modifiers_df.columns:
            df[f"Score_{pos}"] = 0.0
            continue

        stats = modifiers_df["Stat"].tolist()

        df = _ensure_columns(
            df,
            stats,
            default=0,
        )

        mods = modifiers_df[
            pos
        ].to_numpy(
            dtype=float
        )

        vals = (
            df.loc[:, stats]
            .apply(
                pd.to_numeric,
                errors="coerce",
            )
            .fillna(0)
            .to_numpy()
        )

        pa_col = f"Pos Rating {pos}"

        if pa_col not in df.columns:
            df[f"Score_{pos}"] = 0.0
            continue

        pa = _to_numeric_series(
            df[pa_col],
            default=0,
        ).to_numpy()

        raw = np.dot(
            vals,
            mods,
        )

        base = np.where(
            pa > 0,
            raw,
            0,
        )

        bonus = _to_numeric_series(
            df.get("Bonus", 0),
            default=0,
        ).to_numpy()

        score = np.where(
            (base == 0)
            | (pa == 0),
            0,
            base + bonus,
        )

        df[f"Score_{pos}"] = (
            normalize_0_2500(score)
        )

    return df


def calc_dh_score(
    df,
    modifiers_df,
    variant_bonus,
):
    df = df.copy()

    needed_stats = [
        "Contact",
        "Gap",
        "Power",
        "Eye",
        "Avoid Ks",
        "BABIP",
    ]

    dh_rows = modifiers_df[
        "Stat"
    ].isin(needed_stats)

    dh_mods_table = modifiers_df.loc[
        dh_rows
    ].copy()

    if (
        dh_mods_table.empty
        or "DH" not in dh_mods_table.columns
    ):
        df["Score_DH"] = 0.0
        return df

    stats = dh_mods_table[
        "Stat"
    ].tolist()

    df = _ensure_columns(
        df,
        stats,
        default=0,
    )

    mods = dh_mods_table[
        "DH"
    ].to_numpy(
        dtype=float
    )

    vals = (
        df.loc[:, stats]
        .apply(
            pd.to_numeric,
            errors="coerce",
        )
        .fillna(0)
        .to_numpy()
    )

    raw = np.dot(
        vals,
        mods,
    )

    bonus = _to_numeric_series(
        df.get("Bonus", 0),
        default=0,
    ).to_numpy()

    score = raw + bonus

    df["Score_DH"] = (
        normalize_0_2500(score)
    )

    return df


# ================================================================
# Pitching helpers
# ================================================================

def compute_arsenal_score(
    df: pd.DataFrame,
    arsenal_lookup: pd.DataFrame,
) -> pd.Series:
    pitch_cols = [
        "Fastball",
        "Slider",
        "Curveball",
        "Changeup",
        "Cutter",
        "Sinker",
        "Splitter",
        "Forkball",
        "Screwball",
        "Circlechange",
        "Knucklecurve",
        "Knuckleball",
    ]

    existing = [
        column
        for column in pitch_cols
        if column in df.columns
    ]

    if not existing:
        return pd.Series(
            0.0,
            index=df.index,
        )

    pitches = (
        df[existing]
        .apply(
            pd.to_numeric,
            errors="coerce",
        )
        .fillna(0)
    )

    counts = (
        pitches > 0
    ).sum(axis=1)

    def trimmed_avg(row):
        vals = row[
            row > 0
        ].values

        if len(vals) == 0:
            return 0.0

        if len(vals) > 1:
            vals = np.sort(
                vals
            )[::-1][1:]

        return (
            float(np.mean(vals))
            if len(vals) > 0
            else 0.0
        )

    avg_trimmed = pitches.apply(
        trimmed_avg,
        axis=1,
    )

    if {
        "Pitch Count",
        "Arsenal Bonus",
    }.issubset(
        arsenal_lookup.columns
    ):
        lookup = arsenal_lookup.copy()

        lookup["Pitch Count"] = (
            pd.to_numeric(
                lookup["Pitch Count"],
                errors="coerce",
            )
        )

        lookup["Arsenal Bonus"] = (
            pd.to_numeric(
                lookup["Arsenal Bonus"],
                errors="coerce",
            )
            .fillna(0)
        )

        bonus_map = dict(
            zip(
                lookup["Pitch Count"],
                lookup["Arsenal Bonus"],
            )
        )

        bonus = counts.map(
            bonus_map
        ).fillna(0.0)

    else:
        print(
            ">>> WARNING: Lookup sheet missing "
            "Pitch Count / Arsenal Bonus; "
            "arsenal bonus = 0."
        )

        bonus = pd.Series(
            0.0,
            index=df.index,
        )

    return avg_trimmed + bonus


def add_pitcher_derived_stats(
    df,
    velocity_lookup,
    arsenal_lookup,
):
    df = df.copy()

    if "Velocity" not in df.columns:
        df["Velocity"] = ""

    df["Velocity"] = (
        _normalize_text_key(
            df["Velocity"]
        )
    )

    if {
        "Velocity Range",
        "Velocity Value",
    }.issubset(
        velocity_lookup.columns
    ):
        velocity_lookup = (
            velocity_lookup.copy()
        )

        velocity_lookup = (
            velocity_lookup.loc[
                :,
                [
                    "Velocity Range",
                    "Velocity Value",
                ],
            ]
        )

        velocity_lookup[
            "Velocity Range"
        ] = _normalize_text_key(
            velocity_lookup[
                "Velocity Range"
            ]
        )

        velocity_lookup[
            "Velocity Value"
        ] = (
            pd.to_numeric(
                velocity_lookup[
                    "Velocity Value"
                ],
                errors="coerce",
            )
            .fillna(0)
        )

        velocity_lookup = (
            velocity_lookup
            .drop_duplicates(
                subset=[
                    "Velocity Range"
                ],
                keep="first",
            )
        )

        df = df.merge(
            velocity_lookup,
            left_on="Velocity",
            right_on="Velocity Range",
            how="left",
        )

        if "Velocity Range" in df.columns:
            df = df.drop(
                columns=[
                    "Velocity Range"
                ]
            )

    else:
        print(
            ">>> WARNING: Lookup sheet missing "
            "Velocity Range / Velocity Value; "
            "velocity value = 0."
        )

        df["Velocity Value"] = 0.0

    if "Velocity Value" not in df.columns:
        df["Velocity Value"] = 0.0
    else:
        df["Velocity Value"] = (
            pd.to_numeric(
                df["Velocity Value"],
                errors="coerce",
            )
            .fillna(0)
        )

    df["Arsenal Score"] = (
        compute_arsenal_score(
            df,
            arsenal_lookup,
        )
    )

    return df


def calc_starter_scores(
    df,
    pitch_mods,
    variant_bonus,
):
    df = df.copy()

    stats = pitch_mods[
        "Stat"
    ].tolist()

    df = _ensure_columns(
        df,
        stats,
        default=0,
    )

    values = (
        df.loc[:, stats]
        .apply(
            pd.to_numeric,
            errors="coerce",
        )
        .fillna(0)
        .to_numpy()
    )

    if "SP" not in pitch_mods.columns:
        df["Score_SP"] = 0.0
        return df

    sp_weights = pitch_mods[
        "SP"
    ].to_numpy(
        dtype=float
    )

    raw = np.dot(
        values,
        sp_weights,
    )

    bonus = _to_numeric_series(
        df.get("Bonus", 0),
        default=0,
    ).to_numpy()

    if "Pitcher Role" not in df.columns:
        df["Score_SP"] = 0.0
        return df

    mask = (
        _normalize_text_key(
            df["Pitcher Role"]
        )
        .eq("11")
        .to_numpy()
    )

    df["Score_SP"] = (
        normalize_masked(
            raw + bonus,
            mask,
        )
    )

    return df


def calc_all_pitcher_scores(
    df,
    pitch_mods,
    variant_bonus,
):
    df = df.copy()

    stats = pitch_mods[
        "Stat"
    ].tolist()

    df = _ensure_columns(
        df,
        stats,
        default=0,
    )

    values = (
        df.loc[:, stats]
        .apply(
            pd.to_numeric,
            errors="coerce",
        )
        .fillna(0)
        .to_numpy()
    )

    for needed_col in [
        "SP",
        "RP",
        "CL",
    ]:
        if needed_col not in pitch_mods.columns:
            df["Score_P"] = 0.0
            return df

    sp_weights = pitch_mods[
        "SP"
    ].to_numpy(
        dtype=float
    )

    rp_weights = pitch_mods[
        "RP"
    ].to_numpy(
        dtype=float
    )

    cl_weights = pitch_mods[
        "CL"
    ].to_numpy(
        dtype=float
    )

    raw_sp = np.dot(
        values,
        sp_weights,
    )

    raw_rp = np.dot(
        values,
        rp_weights,
    )

    raw_cl = np.dot(
        values,
        cl_weights,
    )

    if "Pitcher Role" not in df.columns:
        df["Score_P"] = 0.0
        return df

    pitcher_role = (
        pd.to_numeric(
            df["Pitcher Role"],
            errors="coerce",
        )
        .fillna(0)
        .astype(int)
    )

    if "Pos Rating P" not in df.columns:
        df["Pos Rating P"] = 0

    pos_rating = (
        pd.to_numeric(
            df["Pos Rating P"],
            errors="coerce",
        )
        .fillna(0)
    )

    raw = np.zeros_like(
        raw_sp
    )

    raw[
        pitcher_role == 11
    ] = raw_sp[
        pitcher_role == 11
    ]

    raw[
        pitcher_role == 12
    ] = raw_rp[
        pitcher_role == 12
    ]

    raw[
        pitcher_role == 13
    ] = raw_cl[
        pitcher_role == 13
    ]

    bonus = _to_numeric_series(
        df.get("Bonus", 0),
        default=0,
    ).to_numpy()

    df["Score_P"] = (
        normalize_masked(
            raw + bonus,
            (
                pos_rating > 0
            ).to_numpy(),
        )
    )

    return df


# ================================================================
# Main scoring logic
# ================================================================

def calculate_score(
    import_df,
    modifiers_df,
    pitch_mods,
    lookup_df,
    variant_entries,
):
    df = import_df.copy()

    # Drop old scoring / variant artifacts
    cols_to_drop = [
        "Level",
        "Variant",
        "Bonus",
        "Velocity Range",
        "Velocity Value",
        "Arsenal Score",
        "Score_C",
        "Score_1B",
        "Score_2B",
        "Score_3B",
        "Score_SS",
        "Score_LF",
        "Score_CF",
        "Score_RF",
        "Score_DH",
        "Score_Best",
        "Score_SP",
        "Score_P",
        "IsPitcher",
        "IsStarterEligible",
        "CanPlay_C",
        "CanPlay_1B",
        "CanPlay_2B",
        "CanPlay_3B",
        "CanPlay_SS",
        "CanPlay_CF",
        "CanPlay_RF",
        "CanPlay_DH",
        "EligiblePositions",
        "TotalScore",
    ]

    df = df.drop(
        columns=[
            column
            for column in cols_to_drop
            if column in df.columns
        ],
        errors="ignore",
    )

    # ------------------------------------------------------------
    # Variant bonus table
    # ------------------------------------------------------------
    if {
        "Variant",
        "Bonus",
    }.issubset(
        lookup_df.columns
    ):
        variant_bonus = (
            lookup_df.loc[
                :,
                [
                    "Variant",
                    "Bonus",
                ],
            ]
            .dropna()
            .copy()
        )

        variant_bonus["Variant"] = (
            _normalize_text_key(
                variant_bonus["Variant"]
            )
        )

        variant_bonus["Bonus"] = (
            pd.to_numeric(
                variant_bonus["Bonus"],
                errors="coerce",
            )
            .fillna(0)
        )

    else:
        variant_bonus = pd.DataFrame(
            columns=[
                "Variant",
                "Bonus",
            ]
        )

    # ------------------------------------------------------------
    # Merge SQLite variant_entries
    # ------------------------------------------------------------
    if "Card ID" not in df.columns:
        raise RuntimeError(
            "Import data is missing required column: "
            "'Card ID'"
        )

    df["Card ID"] = (
        df["Card ID"]
        .astype(str)
    )

    ve = variant_entries.copy()

    # Normalize DB column naming
    if (
        "Card ID" not in ve.columns
        and "card_id" in ve.columns
    ):
        ve["Card ID"] = (
            ve["card_id"]
        )

    if (
        "Level" not in ve.columns
        and "level" in ve.columns
    ):
        ve["Level"] = (
            ve["level"]
        )

    if {
        "Card ID",
        "Level",
    }.issubset(
        ve.columns
    ):
        ve["Card ID"] = (
            ve["Card ID"]
            .astype(str)
        )

        ve["Level"] = (
            ve["Level"]
            .fillna("None")
            .astype(str)
        )

        df = df.merge(
            ve[
                [
                    "Card ID",
                    "Level",
                ]
            ],
            on="Card ID",
            how="left",
        )

    # Ensure Level field exists and is string
    if "Level" not in df.columns:
        df["Level"] = "None"
    else:
        df["Level"] = (
            df["Level"]
            .fillna("None")
            .astype(str)
        )

    # Auto-heal: if Variant exists but Level="None", set Level=Variant
    if "Variant" in df.columns:
        df["Variant"] = (
            df["Variant"]
            .fillna("")
            .astype(str)
        )

        mask_fix = (
            (df["Variant"] != "")
            & (df["Level"] == "None")
        )

        df.loc[
            mask_fix,
            "Level",
        ] = df.loc[
            mask_fix,
            "Variant",
        ]

    else:
        df["Variant"] = ""

    # Map Level -> Bonus without merge collisions
    if not variant_bonus.empty:
        df["Level"] = (
            _normalize_text_key(
                df["Level"]
            )
        )

        bonus_map = dict(
            zip(
                variant_bonus[
                    "Variant"
                ],
                pd.to_numeric(
                    variant_bonus[
                        "Bonus"
                    ],
                    errors="coerce",
                ).fillna(0.0),
            )
        )

        df["Bonus"] = (
            df["Level"]
            .map(bonus_map)
            .fillna(0.0)
        )

    else:
        df["Bonus"] = 0.0

    # ------------------------------------------------------------
    # Hitter scoring
    # ------------------------------------------------------------
    positions = [
        "C",
        "1B",
        "2B",
        "3B",
        "SS",
        "LF",
        "CF",
        "RF",
    ]

    df = calc_position_scores(
        df,
        modifiers_df,
        variant_bonus,
        positions,
    )

    df = calc_dh_score(
        df,
        modifiers_df,
        variant_bonus,
    )

    best_score_cols = [
        f"Score_{position}"
        for position in positions
        if f"Score_{position}" in df.columns
    ]

    if best_score_cols:
        df["Score_Best"] = (
            df[
                best_score_cols
            ]
            .max(axis=1)
        )
    else:
        df["Score_Best"] = 0.0

    # ------------------------------------------------------------
    # Pitcher scoring
    # ------------------------------------------------------------
    if {
        "Velocity Range",
        "Velocity Value",
    }.issubset(
        lookup_df.columns
    ):
        velocity_lookup = (
            lookup_df.loc[
                :,
                [
                    "Velocity Range",
                    "Velocity Value",
                ],
            ]
            .dropna(
                subset=[
                    "Velocity Range"
                ]
            )
            .copy()
        )

    else:
        velocity_lookup = pd.DataFrame(
            columns=[
                "Velocity Range",
                "Velocity Value",
            ]
        )

    if {
        "Pitch Count",
        "Arsenal Bonus",
    }.issubset(
        lookup_df.columns
    ):
        arsenal_lookup = (
            lookup_df.loc[
                :,
                [
                    "Pitch Count",
                    "Arsenal Bonus",
                ],
            ]
            .dropna(
                subset=[
                    "Pitch Count"
                ]
            )
            .copy()
        )

    else:
        arsenal_lookup = pd.DataFrame(
            columns=[
                "Pitch Count",
                "Arsenal Bonus",
            ]
        )

    df = add_pitcher_derived_stats(
        df,
        velocity_lookup,
        arsenal_lookup,
    )

    df = calc_starter_scores(
        df,
        pitch_mods,
        variant_bonus,
    )

    df = calc_all_pitcher_scores(
        df,
        pitch_mods,
        variant_bonus,
    )

    return df


# ================================================================
# Public entry
# ================================================================

def run_full_scoring_pipeline(
    df_import,
    active_profile_name="Default",
):
    profile = customization.load_profile(
        active_profile_name
    )

    modifiers_df, pitch_mods = (
        customization
        .build_modifiers_dfs(
            profile
        )
    )

    project_root = (
        Path(__file__)
        .resolve()
        .parents[2]
    )

    workbook_path = (
        project_root
        / "data"
        / "Perfect Teammate.xlsm"
    )

    if not workbook_path.exists():
        raise RuntimeError(
            f"Workbook not found at "
            f"{workbook_path}"
        )

    lookup_df = pd.read_excel(
        workbook_path,
        sheet_name="Lookup Tables",
        engine="openpyxl",
    )

    # Pull variant entries from the same persistent AppData database
    # used by the Variants screen.
    with sqlite3.connect(
        DB_PATH
    ) as conn:
        try:
            variant_entries = (
                pd.read_sql_query(
                    """
                    SELECT *
                    FROM variant_entries
                    """,
                    conn,
                )
            )

        except Exception:
            variant_entries = (
                pd.DataFrame()
            )

    return calculate_score(
        df_import,
        modifiers_df,
        pitch_mods,
        lookup_df,
        variant_entries,
    )