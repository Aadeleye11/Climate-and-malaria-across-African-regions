"""Fetch monthly climate for each district point from the NASA POWER API, with caching.

API docs: https://power.larc.nasa.gov/docs/services/api/temporal/monthly/
No key needed. One request per district (30 total); each response is cached as JSON in
data/raw/power/{district_slug}.json, so the API is never called twice for the same district.

Facts about the response (checked by inspecting a real response, see notebook 01 section 3):
- PRECTOTCORR is in mm/day -> converted to monthly total mm (x days in month).
- T2M, T2M_MIN, T2M_MAX in deg C; RH2M in %.
- Keys look like '201204' (YYYYMM); '201213' is an annual value we drop (we compute annual ourselves).
- Missing values are -999 (header 'fill_value').
- The response's geometry includes an elevation (m) for the point.
"""

import calendar
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src import config

POWER_URL: str = "https://power.larc.nasa.gov/api/temporal/monthly/point"
POWER_PARAMETERS: dict[str, str] = {
    "PRECTOTCORR": "rain_mm",  # converted from mm/day to monthly total
    "T2M": "t2m",
    "T2M_MIN": "t2m_min",
    "T2M_MAX": "t2m_max",
    "RH2M": "rh2m",
}


def slugify(name: str) -> str:
    """Make a safe file name from a district name, e.g. 'Nyarugenge' -> 'nyarugenge'."""
    return "".join(ch if ch.isalnum() else "_" for ch in name.strip().lower())


def cache_path(district: str) -> Path:
    """Cache path for one district's raw POWER response."""
    return config.RAW_POWER_DIR / f"{slugify(district)}.json"


def fetch_point(
    district: str,
    lat: float,
    lon: float,
    start_year: int = config.CLIMATE_FIRST_YEAR,
    end_year: int = config.CLIMATE_LAST_YEAR,
    timeout: int = 60,
    retries: int = 3,
) -> dict:
    """Return the POWER monthly response for one point, from cache if available.

    Retries up to `retries` times with exponential backoff (2 s, 4 s, ...) on network or server
    errors, and logs each failure clearly. Raises after the last attempt.
    """
    path = cache_path(district)
    if path.exists():
        return json.loads(path.read_text())

    params = {
        "parameters": ",".join(POWER_PARAMETERS),
        "community": "AG",
        "longitude": round(lon, 6),
        "latitude": round(lat, 6),
        "start": start_year,
        "end": end_year,
        "format": "JSON",
    }
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(POWER_URL, params=params, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            break
        except (requests.RequestException, ValueError) as error:
            print(f"[retry {attempt}/{retries}] {district}: {error}")
            if attempt == retries:
                raise
            time.sleep(2**attempt)

    config.RAW_POWER_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return data


def fetch_all(points: pd.DataFrame, pause_seconds: float = 1.0) -> dict[str, dict]:
    """Fetch (or load from cache) every district in `points` (columns district, lat, lon).

    Sleeps `pause_seconds` between real API calls (not between cache hits) to be polite.
    """
    responses = {}
    n_downloaded = 0
    for row in points.itertuples():
        cached = cache_path(row.district).exists()
        responses[row.district] = fetch_point(row.district, row.lat, row.lon)
        if not cached:
            n_downloaded += 1
            time.sleep(pause_seconds)
    print(f"{len(responses)} districts: {n_downloaded} downloaded, {len(responses) - n_downloaded} from cache")
    return responses


def check_units(response: dict) -> None:
    """Assert the units are what the conversion code assumes. Stops if NASA ever changes them."""
    expected = {"PRECTOTCORR": "mm/day", "T2M": "C", "T2M_MIN": "C", "T2M_MAX": "C", "RH2M": "%"}
    actual = {name: response["parameters"][name]["units"] for name in expected}
    assert actual == expected, f"Unexpected units: {actual}"


def response_to_monthly(district: str, response: dict) -> pd.DataFrame:
    """Turn one POWER response into a tidy monthly table.

    - Drops the '13th month' annual keys.
    - Converts -999 to NaN.
    - Converts rainfall from mm/day to monthly total mm (x days in that month, leap years included).

    Returns:
        Columns: district, year, month, rain_mm, t2m, t2m_min, t2m_max, rh2m
    """
    check_units(response)
    fill_value = response["header"]["fill_value"]
    values = response["properties"]["parameter"]

    rows = []
    for key in sorted(values["T2M"]):
        year, month = int(key[:4]), int(key[4:])
        if month == 13:
            continue  # annual summary from NASA; we compute our own
        row = {"district": district, "year": year, "month": month}
        for power_name, our_name in POWER_PARAMETERS.items():
            value = values[power_name][key]
            row[our_name] = np.nan if value == fill_value else float(value)
        rows.append(row)

    monthly = pd.DataFrame(rows)
    days = [calendar.monthrange(y, m)[1] for y, m in zip(monthly["year"], monthly["month"])]
    monthly["rain_mm"] = monthly["rain_mm"] * np.array(days)
    return monthly


def count_fill_values(response: dict) -> int:
    """Count -999 (missing) values across all parameters and months, including the annual keys."""
    fill_value = response["header"]["fill_value"]
    return sum(
        value == fill_value
        for series in response["properties"]["parameter"].values()
        for value in series.values()
    )


def response_elevation(response: dict) -> float:
    """Elevation (m) that POWER reports for the requested point (3rd geometry coordinate)."""
    return float(response["geometry"]["coordinates"][2])
