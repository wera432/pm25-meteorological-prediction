
import re
from io import BytesIO

import numpy as np
import pandas as pd
import requests

from config import (
    COUNTRIES,
    EEA_PARQUET_API_URL,
    POLLUTANT,
    PROCESSED_DIR,
    STATIONS,
    EEA_CLEAN_DATA,
)


# ============================================================
# HELPERS
# ============================================================

def normalize_id(value: str) -> str:
    """Normalize identifiers to make filename matching independent
    of dots, hyphens and underscores."""
    return re.sub(r"[-_.]", "", str(value)).upper()


# ============================================================
# FETCH PARQUET URLS
# ============================================================

def fetch_hourly_parquet_urls(
    country_codes: list[str],
    pollutant: str = POLLUTANT,
) -> list[str]:

    payload = {
        "countries": country_codes,
        "cities": [],
        "pollutants": [pollutant],
        "dataset": 2,  # E1a: verified data
        "aggregationType": "hour",
        "source": "API",
        "compress": True,
    }

    resp = requests.post(
        EEA_PARQUET_API_URL,
        json=payload,
        timeout=180,
    )

    resp.raise_for_status()

    urls = re.findall(r"https?://[^\s\])]+", resp.text)

    return sorted(set(urls))


# ============================================================
# DOWNLOAD AND CLEAN PARQUET
# ============================================================

def download_and_clean_parquet(
    url: str,
    station_info: dict,
) -> pd.DataFrame:

    resp = requests.get(url, timeout=180)
    resp.raise_for_status()

    df = pd.read_parquet(BytesIO(resp.content))

    # Convert timestamps
    df["Start"] = pd.to_datetime(df["Start"])
    df["End"] = pd.to_datetime(df["End"])

    # Keep only hourly intervals
    df = df[
        (df["End"] - df["Start"]) == pd.Timedelta(hours=1)
    ].copy()

    # Convert measurements to numeric
    df["Value"] = pd.to_numeric(
        df["Value"],
        errors="coerce",
    )

    # Keep only valid measurements
    validity = pd.to_numeric(
        df["Validity"],
        errors="coerce",
    )

    df.loc[validity != 1, "Value"] = np.nan

    # Add station information
    df["country"] = COUNTRIES[station_info["country"]]
    df["station_eoi"] = station_info["eoi"]
    df["station_name"] = station_info["name"]
    df["sampling_point_id"] = station_info["file_id"]

    # Sort and remove duplicate timestamps
    df = (
        df.sort_values("Start")
        .drop_duplicates(subset=["Start"], keep="last")
        .reset_index(drop=True)
    )

    return df


# ============================================================
# MAIN PIPELINE
# ============================================================

def main() -> None:

    print("1. Fetching hourly PM2.5 Parquet URLs from EEA...")

    country_codes = list(COUNTRIES.keys())

    all_urls = fetch_hourly_parquet_urls(
        country_codes,
        POLLUTANT,
    )

    print(f"Found {len(all_urls)} Parquet URLs.")

    # --------------------------------------------------------
    # Match URLs using known sampling point identifiers
    # --------------------------------------------------------

    print("\n2. Matching selected monitoring stations...")

    matched_items = []

    for station in STATIONS:

        file_id_norm = normalize_id(station["file_id"])

        matches = [
            url for url in all_urls
            if file_id_norm in normalize_id(
                url.split("/")[-1]
            )
        ]

        if len(matches) == 0:
            print(
                f"WARNING: No Parquet file found for "
                f"{station['eoi']} - {station['name']}"
            )
            continue

        if len(matches) > 1:
            raise RuntimeError(
                f"Multiple Parquet files found for "
                f"{station['eoi']}: {matches}"
            )

        matched_items.append((station, matches[0]))

        print(
            f"  {station['eoi']} - {station['name']}: "
            f"{matches[0].split('/')[-1]}"
        )

    if len(matched_items) != len(STATIONS):
        raise RuntimeError(
            "Not all selected stations were found. "
            "Check the EEA API response and station identifiers."
        )

    # --------------------------------------------------------
    # Download and clean measurements
    # --------------------------------------------------------

    print("\n3. Downloading and cleaning measurements...")

    cleaned_dfs = []

    for station, url in matched_items:

        print(
            f"\nDownloading [{station['eoi']} - "
            f"{station['name']}]..."
        )

        df_clean = download_and_clean_parquet(
            url,
            station,
        )

        # Coverage calculation
        expected = pd.date_range(
            df_clean["Start"].min(),
            df_clean["Start"].max(),
            freq="h",
        )

        valid_hrs = int(df_clean["Value"].notna().sum())

        coverage = (
            100.0 * valid_hrs / len(expected)
            if len(expected) else 0.0
        )

        print(
            f"  Range: {df_clean['Start'].min()} -> "
            f"{df_clean['Start'].max()}"
        )

        print(
            f"  Valid hours: {valid_hrs}/{len(expected)} "
            f"({coverage:.2f}%)"
        )

        print(f"  Rows: {len(df_clean)}")

        cleaned_dfs.append(df_clean)

    # --------------------------------------------------------
    # Combine and save
    # --------------------------------------------------------

    print("\n4. Combining datasets...")

    final_df = pd.concat(
        cleaned_dfs,
        ignore_index=True,
    )

    final_df = final_df.sort_values(
        ["station_eoi", "Start"]
    ).reset_index(drop=True)

    EEA_CLEAN_DATA.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    final_df.to_parquet(
        EEA_CLEAN_DATA,
        index=False,
    )

    print("\nFinished successfully!")
    print(f"Total rows: {len(final_df)}")
    print(f"Stations: {final_df['station_eoi'].nunique()}")
    print(f"Saved to: {EEA_CLEAN_DATA}")


if __name__ == "__main__":
    main()
