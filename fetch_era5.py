import calendar
import numpy as np
import pandas as pd
import xarray as xr
import cdsapi
from zipfile import ZipFile
from pathlib import Path
import xarray as xr

from pathlib import Path

from config import (
    STATIONS,
    ERA5_YEARS,
    ERA5_VARIABLES,
    ERA5_DATASET,
    RAW_ERA5_DIR,
    ERA5_OUTPUT,
)


# ============================================================
# ERA5 REQUEST SETTINGS
# ============================================================

HOURS = [f"{h:02d}:00" for h in range(24)]

MONTHS = [f"{m:02d}" for m in range(1, 13)]

DAYS = [f"{d:02d}" for d in range(1, 32)]


# ============================================================
# GRID POINT
# ============================================================

def nearest_era5_gridpoint(lat, lon):
    """
    ERA5 atmospheric grid resolution: 0.25 degrees.
    """

    grid_lat = round(lat * 4) / 4
    grid_lon = round(lon * 4) / 4

    return grid_lat, grid_lon


# ============================================================
# DOWNLOAD DATA
# ============================================================


def download_station_month(
    client,
    station,
    year,
    month,
):

    station_dir = RAW_ERA5_DIR / station["eoi"]
    station_dir.mkdir(parents=True, exist_ok=True)

    output_file = station_dir / f"era5_{year}_{month:02d}.nc"

    if output_file.exists() and output_file.stat().st_size > 0:
        print(f"Already downloaded: {output_file.name}")
        return output_file

    lat, lon = nearest_era5_gridpoint(
        station["latitude"],
        station["longitude"],
    )

    # Area format: North, West, South, East
    area = [
        lat + 0.01,
        lon - 0.01,
        lat - 0.01,
        lon + 0.01,
    ]

    # Use only valid days in this month
    days_in_month = calendar.monthrange(
        int(year),
        int(month)
    )[1]

    days = [
        f"{d:02d}"
        for d in range(1, days_in_month + 1)
    ]

    request = {
        "product_type": ["reanalysis"],
        "variable": ERA5_VARIABLES,
        "year": [str(year)],
        "month": [f"{month:02d}"],
        "day": days,
        "time": HOURS,
        "area": area,
        "data_format": "netcdf",
        "download_format": "unarchived",
    }

    print(
        f"Downloading {station['name']} | "
        f"{year}-{month:02d} | "
        f"Grid: ({lat}, {lon})"
    )

    client.retrieve(
        ERA5_DATASET,
        request,
        str(output_file),
    )

    return output_file



# ============================================================
# PROCESS NETCDF
# ============================================================

def process_netcdf(
    file_path,
    station,
    year,
):

    with ZipFile(file_path) as z:
        datasets = []

        for name in z.namelist():
            if name.endswith(".nc"):
                extracted_path = Path(file_path).parent / Path(name).name

                with z.open(name) as src, open(extracted_path, "wb") as dst:
                    dst.write(src.read())

                datasets.append(xr.open_dataset(extracted_path, engine="netcdf4"))

    ds = xr.merge(datasets)

    # Handle possible expver dimension
    if "expver" in ds.dims:
        parts = [
            ds.isel(expver=i, drop=True)
            for i in range(ds.sizes["expver"])
        ]

        combined = parts[0]

        for part in parts[1:]:
            combined = combined.combine_first(part)

        ds = combined

    # Select nearest ERA5 grid point
    ds = ds.sel(
        latitude=station["latitude"],
        longitude=station["longitude"],
        method="nearest",
    )

    # Standardize time coordinate
    if "valid_time" in ds.coords:
        ds = ds.rename({"valid_time": "time"})

    # Convert to DataFrame
    df = ds.to_dataframe().reset_index()

    # Remove unnecessary coordinate columns
    df = df.drop(
        columns=["latitude", "longitude"],
        errors="ignore",
    )

    # Handle ERA5 variable names
    rename_map = {
        "t2m": "temperature_2m_K",
        "d2m": "dewpoint_temperature_2m_K",
        "sp": "surface_pressure_Pa",
        "u10": "u_wind_10m_ms",
        "v10": "v_wind_10m_ms",
        "tp": "total_precipitation_m",
        "blh": "boundary_layer_height_m",
    }

    df = df.rename(columns=rename_map)

    required = list(rename_map.values())

    missing = [
        col for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing ERA5 variables in {file_path.name}: {missing}. "
            f"Available columns: {df.columns.tolist()}"
        )

    # Temperature: Kelvin -> Celsius
    df["temperature_2m_C"] = (
        df["temperature_2m_K"] - 273.15
    )

    df["dewpoint_temperature_2m_C"] = (
        df["dewpoint_temperature_2m_K"] - 273.15
    )

    # Relative humidity using Magnus approximation
    T = df["temperature_2m_C"]
    Td = df["dewpoint_temperature_2m_C"]

    df["relative_humidity_pct"] = (
        100 * np.exp(
            (17.625 * Td / (243.04 + Td))
            - (17.625 * T / (243.04 + T))
        )
    ).clip(0, 100)

    # Wind speed from horizontal components
    df["wind_speed_10m_ms"] = np.sqrt(
        df["u_wind_10m_ms"] ** 2
        + df["v_wind_10m_ms"] ** 2
    )

    # Precipitation: metres -> millimetres
    df["total_precipitation_mm"] = (
        df["total_precipitation_m"] * 1000
    )

    # Station information
    df["station_eoi"] = station["eoi"]
    df["station_name"] = station["name"]
    df["country"] = station["country"]

    df["latitude"] = station["latitude"]
    df["longitude"] = station["longitude"]

    df["era5_grid_latitude"] = float(
        ds["latitude"].values
    )

    df["era5_grid_longitude"] = float(
        ds["longitude"].values
    )

    df["year"] = int(year)

    # Sort chronologically
    df["time"] = pd.to_datetime(df["time"])

    df = (
        df.sort_values("time")
        .drop_duplicates(subset=["time"])
        .reset_index(drop=True)
    )

    ds.close()

    return df


# ============================================================
# MAIN PIPELINE
# ============================================================


def main():

    print("Initializing CDS API...")

    client = cdsapi.Client()

    all_dfs = []

    for station in STATIONS:

        print(
            f"\n{'=' * 60}\n"
            f"STATION: {station['name']} "
            f"({station['eoi']})\n"
            f"{'=' * 60}"
        )

        for year in ERA5_YEARS:

            for month in range(1, 13):

                file_path = download_station_month(
                    client,
                    station,
                    year,
                    month,
                )

                df = process_netcdf(
                    file_path,
                    station,
                    year,
                )

                print(
                    f"  Processed {len(df)} hourly records "
                    f"for {year}-{month:02d}"
                )

                all_dfs.append(df)

    print("\nCombining ERA5 datasets...")

    final_df = pd.concat(
        all_dfs,
        ignore_index=True,
    )

    final_df = final_df.sort_values(
        ["station_eoi", "time"]
    ).reset_index(drop=True)

    ERA5_OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    final_df.to_parquet(
        ERA5_OUTPUT,
        index=False,
    )

    print("\nERA5 DOWNLOAD COMPLETED")
    print(f"Total rows: {len(final_df)}")
    print(f"Stations: {final_df['station_eoi'].nunique()}")
    print(
        f"Time range: {final_df['time'].min()} -> "
        f"{final_df['time'].max()}"
    )
    print(f"Saved to: {ERA5_OUTPUT}")


if __name__ == "__main__":
    main()
