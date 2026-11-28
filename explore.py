from IPython.display import display
import pandas as pd

# ============================================================
# LOAD DATA
# ============================================================

EEA_FILE = "data/processed/eea_pm25_clean.parquet"
ERA5_FILE = "data/processed/era5_hourly.parquet"
ML_FILE = "data/processed/ml_dataset.parquet"

eea = pd.read_parquet(EEA_FILE)
era5 = pd.read_parquet(ERA5_FILE)
ml = pd.read_parquet(ML_FILE)

# Normalize timestamps
eea["time"] = pd.to_datetime(
    eea["Start"], utc=True, errors="coerce"
).dt.tz_localize(None)

era5["time"] = pd.to_datetime(
    era5["time"], utc=True, errors="coerce"
).dt.tz_localize(None)

ml["time"] = pd.to_datetime(
    ml["time"], errors="coerce"
)

# ============================================================
# BASIC INFORMATION
# ============================================================

for name, df in [
    ("EEA", eea),
    ("ERA5", era5),
    ("MERGED ML DATASET", ml)
]:
    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    print("Shape:", df.shape)
    print("\nColumns:")
    print(df.columns.tolist())

    print("\nDate range:")
    print(df["time"].min(), "->", df["time"].max())

    print("\nObservations per station:")
    print(df.groupby("station_eoi").size())

# ============================================================
# ERA5 COVERAGE
# ============================================================

print("\n" + "=" * 60)
print("ERA5 COVERAGE BY STATION")
print("=" * 60)

for station, group in era5.groupby("station_eoi"):

    print(f"\n{station}")

    print("Rows:", len(group))
    print("Date range:", group["time"].min(), "->", group["time"].max())
    print("Unique timestamps:", group["time"].nunique())

# ============================================================
# EEA VS ERA5 MATCHING
# ============================================================

print("\n" + "=" * 60)
print("EEA - ERA5 MATCHING")
print("=" * 60)

eea_keys = (
    eea[["station_eoi", "time"]]
    .dropna()
    .drop_duplicates()
)

era5_keys = (
    era5[["station_eoi", "time"]]
    .dropna()
    .drop_duplicates()
)

matched = eea_keys.merge(
    era5_keys,
    on=["station_eoi", "time"],
    how="inner"
)

for station in sorted(eea_keys["station_eoi"].unique()):

    eea_count = (
        eea_keys["station_eoi"] == station
    ).sum()

    era5_count = (
        era5_keys["station_eoi"] == station
    ).sum()

    matched_count = (
        matched["station_eoi"] == station
    ).sum()

    coverage = (
        matched_count / eea_count * 100
        if eea_count else 0
    )

    print(f"\n{station}")
    print("EEA unique hours:", eea_count)
    print("ERA5 unique hours:", era5_count)
    print("Matched hours:", matched_count)
    print(f"Coverage: {coverage:.2f}%")

# ============================================================
# DUPLICATES
# ============================================================

print("\n" + "=" * 60)
print("DUPLICATES")
print("=" * 60)

for name, df in [("EEA", eea), ("ERA5", era5), ("ML", ml)]:

    duplicates = df.duplicated(
        subset=["station_eoi", "time"]
    ).sum()

    print(f"{name}: {duplicates} duplicate station-hour rows")

# ============================================================
# MISSING VALUES
# ============================================================

print("\n" + "=" * 60)
print("MISSING VALUES IN ML DATASET")
print("=" * 60)

missing = ml.isna().sum()

print(
    pd.DataFrame({
        "missing": missing,
        "missing_pct": (missing / len(ml) * 100).round(2)
    }).sort_values("missing_pct", ascending=False)
)

df = pd.read_parquet("data/processed/ml_dataset.parquet")

display(df)

# First 20 rows
display(df.head(20))

# Random 20 rows
display(df.sample(20))

# DataFrame dimensions
print(df.shape)

# Column names and data types
df.info()

# First observations for one station
display(df[df["station_eoi"] == "AT0ILL1"].head(20))
