from pathlib import Path

import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

# ERA5_FILE = Path("data/processed/era5_hourly.parquet")
EEA_FILE = Path("data/processed/eea_pm25_clean.parquet")
ERA5_FILE = Path("data/processed/era5_hourly.parquet")
OUTPUT_DIR = Path("data/processed")

OUTPUT_FILE = OUTPUT_DIR / "ml_dataset.parquet"

STATIONS = {
    "AT0ILL1": "Illmitz",
    "CZ0JKOS": "Kosetice",
    "DEUB005": "Waldhof",
    "PL0150A": "Borsukowizna",
}

# Used only if station_eoi is missing from EEA files
# and the station code cannot be inferred from the file path.
SAMPLINGPOINT_TO_EOI = {
    "SPO.10.ILL1.64670.6001.2": "AT0ILL1",
    # Add the sampling point IDs for the other stations
    # if they cannot be inferred from their directory names.
}


# ============================================================
# LOAD EEA DATA
# ============================================================

def identify_station(df, file_path):

    # First: use an existing station identifier
    if "station_eoi" in df.columns:
        return df["station_eoi"].astype(str)

    # Second: infer station from directory/file path
    for part in file_path.parts:
        if part in STATIONS:
            return pd.Series(part, index=df.index)

    # Third: infer station from sampling point
    if "Samplingpoint" in df.columns:
        result = df["Samplingpoint"].map(SAMPLINGPOINT_TO_EOI)

        if result.notna().all():
            return result

    raise ValueError(
        f"Cannot identify station in {file_path}. "
        "Add station_eoi to the data or configure "
        "SAMPLINGPOINT_TO_EOI."
    )


def load_eea_data():

    print("\nLoading cleaned EEA data...")

    pm25 = pd.read_parquet(EEA_FILE)

    print("EEA shape:", pm25.shape)

    # Rename columns
    pm25 = pm25.rename(columns={
        "Start": "time",
        "Value": "pm25_ug_m3",
    })

    # Convert timestamps to UTC
    pm25["time"] = pd.to_datetime(
        pm25["time"],
        utc=True,
        errors="coerce"
    ).dt.tz_localize(None)

    # Keep only 2020 and 2021
    pm25 = pm25[
        (pm25["time"] >= "2020-01-01") &
        (pm25["time"] < "2022-01-01")
    ].copy()

    # Convert PM2.5 values to numeric
    pm25["pm25_ug_m3"] = pd.to_numeric(
        pm25["pm25_ug_m3"],
        errors="coerce"
    )

    # Remove invalid observations
    pm25 = pm25.dropna(
        subset=["time", "station_eoi", "pm25_ug_m3"]
    )

    # Keep only necessary columns
    pm25 = pm25[
        ["time", "station_eoi", "station_name", "country",
         "pm25_ug_m3"]
    ]

    print("Cleaned EEA shape:", pm25.shape)
    print("Stations:", pm25["station_eoi"].unique())

    return pm25

# ============================================================
# LOAD ERA5 DATA
# ============================================================

def load_era5_data():

    print("\nLoading ERA5 data...")

    era5 = pd.read_parquet(ERA5_FILE)

    era5["time"] = pd.to_datetime(
        era5["time"], utc=True
    ).dt.tz_localize(None)

    era5["station_eoi"] = era5["station_eoi"].astype(str)

    # Keep only our stations
    era5 = era5[
        era5["station_eoi"].isin(STATIONS)
    ].copy()

    print("ERA5 shape:", era5.shape)

    # Check uniqueness
    duplicates = era5.duplicated(
        subset=["station_eoi", "time"]
    ).sum()

    if duplicates:
        raise ValueError(
            f"ERA5 contains {duplicates} duplicate station-hour rows. "
            "Investigate before merging."
        )

    return era5


# ============================================================
# MERGE DATASETS
# ============================================================

def merge_datasets(pm25, era5):

    print("\nMerging EEA and ERA5...")

    # Keep ERA5 features and avoid duplicate metadata columns
    metadata = [
        "station_name",
        "country",
        "latitude",
        "longitude",
        "grid_latitude",
        "grid_longitude",
    ]

    metadata = [
        col for col in metadata if col in era5.columns
    ]

    era5_features = [
        col for col in era5.columns
        if col not in ["station_eoi", "time"]
        and col not in metadata
    ]

    era5 = era5[
        ["time", "station_eoi"] + metadata + era5_features
    ]

    # Left join: retain PM2.5 observations
    merged = pm25.merge(
        era5,
        on=["station_eoi", "time"],
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    # Report matching
    matched = (merged["_merge"] == "both").sum()
    unmatched = (merged["_merge"] == "left_only").sum()

    print(f"Matched observations: {matched}")
    print(f"Unmatched observations: {unmatched}")
    print(f"ERA5 coverage: {matched / len(merged) * 100:.2f}%")

    merged = merged.drop(columns="_merge")

    # Add readable station name if it is not already present
    if "station_name" not in merged.columns:
        merged["station_name"] = merged["station_eoi"].map(STATIONS)

    # Sort chronologically
    merged = merged.sort_values(
        ["station_eoi", "time"]
    ).reset_index(drop=True)

    return merged


# ============================================================
# MAIN
# ============================================================

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    pm25 = load_eea_data()
    era5 = load_era5_data()

    print("\nPM2.5 shape:", pm25.shape)
    print("ERA5 shape:", era5.shape)

    merged = merge_datasets(pm25, era5)

    # Save
    merged.to_parquet(OUTPUT_FILE, index=False)

    print("\n" + "=" * 55)
    print("FINAL DATASET")
    print("=" * 55)

    print("Shape:", merged.shape)
    print("Stations:", merged["station_eoi"].nunique())
    print("Date range:", merged["time"].min(), "to", merged["time"].max())

    print("\nObservations per station:")
    print(merged.groupby("station_name").size())

    print("\nMissing values:")
    print(merged.isna().sum())

    print("\nColumns:")
    print(merged.columns.tolist())

    print("\nSaved to:", OUTPUT_FILE)


if __name__ == "__main__":
    main()