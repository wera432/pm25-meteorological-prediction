import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = Path(os.environ.get("PM25_DATA_DIR", BASE_DIR / "data"))
RAW_EEA_DIR = DATA_DIR / "raw" / "eea"
RAW_ERA5_DIR = DATA_DIR / "raw" / "era5"
PROCESSED_DIR = DATA_DIR / "processed"
EEA_CLEAN_DATA = PROCESSED_DIR / "eea_pm25_clean.parquet"
ERA5_OUTPUT = PROCESSED_DIR / "era5_hourly.parquet"

for folder in (RAW_EEA_DIR, RAW_ERA5_DIR, PROCESSED_DIR):
    folder.mkdir(parents=True, exist_ok=True)

COUNTRIES = {
    "AT": "Austria",
    "CZ": "Czechia",
    "DE": "Germany",
    "PL": "Poland",
}



STATIONS = [
    # {
    #     "country": "AT",
    #     "eoi": "AT0ILL1",
    #     "name": "Illmitz",
    #     "file_id": "SPO.10.ILL1.64670.6001.2",
    #     "latitude": 47.76972,
    #     "longitude": 16.76583,
    # },
    {
        "country": "CZ",
        "eoi": "CZ0JKOS",
        "name": "Kosetice",
        "file_id": "SPO.CZ_JKOSA_PM2_5_867316",
        "latitude": 49.57339,
        "longitude": 15.08028,
    },
    # {
    #     "country": "DE",
    #     "eoi": "DEUB005",
    #     "name": "Waldhof",
    #     "file_id": "SPO.DE_DEUB005_PM2_dataGroup1",
    #     "latitude": 52.80088,
    #     "longitude": 10.75613,
    # },
    # {
    #     "country": "PL",
    #     "eoi": "PL0150A",
    #     "name": "Borsukowizna",
    #     "file_id": "SPO_PL0150A_6001_001",
    #     "latitude": 53.21549,
    #     "longitude": 23.64215,
    # },
]


ERA5_VARIABLES = [
    "2m_dewpoint_temperature",
    "2m_temperature",
    "surface_pressure",
    "10m_v_component_of_wind",
    "10m_u_component_of_wind",
    "total_precipitation",
    "boundary_layer_height",
]


POLLUTANT = "PM2.5"
EEA_METADATA_URL = (
    "https://discomap.eea.europa.eu/App/AQViewer/download"
    "?fqn=Airquality_Dissem.b2g.measurements&f=csv"
)
EEA_PARQUET_API_URL = (
    "https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile/urls"
)

ERA5_YEARS = [ "2021"]
BBOX_NWE_S = [55.0, 8.0, 47.0, 25.0]
ERA5_DATASET = "reanalysis-era5-single-levels"
