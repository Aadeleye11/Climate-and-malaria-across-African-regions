"""Load malaria data: MAP's tables (modelled) and WHO's Global Health Observatory series (surveillance-based).

MAP (Malaria Atlas Project): national and province tables downloaded manually into data/raw/map/.
District values come from MAP's rasters instead (see pixel.py).

WHO GHO OData API (no key): https://ghoapi.azureedge.net/api/{indicator}?$filter=SpatialDim eq 'RWA'
Each indicator's response is cached as JSON in data/raw/who/, so the API is called once per indicator.
License: WHO GHO data, CC BY-NC-SA 3.0 IGO.
"""

import json
import time
from pathlib import Path

import pandas as pd
import requests

from src import config

WHO_API: str = "https://ghoapi.azureedge.net/api/{indicator}"

WHO_INDICATORS: dict[str, str] = {
    "MALARIA_EST_INCIDENCE": "who_est_incidence_per_1000",  # WHO estimate, per 1,000 population at risk
    "MALARIA_EST_CASES": "who_est_cases",                   # WHO estimated number of cases
    "MALARIA_CONF_CASES": "who_confirmed_cases",            # reported confirmed cases (2015+)
    "MALARIA_ITN_COVERAGE": "who_itn_access_pct",           # % population with access to a treated bed net
    "MALARIA_IRS_COVERAGE": "who_irs_people_protected",     # people protected by indoor residual spraying
}

# MAP metric names (as written in the CSVs) -> our column names.
MAP_METRICS: dict[str, str] = {
    "Incidence Rate": "incidence_per_1000",  # units: "Cases per Thousand"
    "Infection Prevalence": "pfpr",          # units: "per 100 Children" (PfPR, %)
}
MAP_UNITS: dict[str, str] = {
    "Incidence Rate": "Cases per Thousand",
    "Infection Prevalence": "per 100 Children",
}


def load_map_table(path: Path) -> pd.DataFrame:
    """Load a MAP 'Unit-data' CSV into a wide table: one row per area-year, one column per metric.

    Checks the units are what we expect, so a different download can't silently change meaning.

    Returns:
        Columns: area, admin_level, year, incidence_per_1000, pfpr
    """
    raw = pd.read_csv(path, encoding="utf-8-sig")  # files start with a byte-order mark
    units = raw.groupby("Metric")["Units"].unique().apply(list).to_dict()
    expected = {metric: [unit] for metric, unit in MAP_UNITS.items()}
    assert units == expected, f"Unexpected MAP metrics/units: {units}"

    wide = raw.pivot_table(index=["Name", "Admin Level", "Year"], columns="Metric", values="Value").reset_index()
    wide = wide.rename(columns={"Name": "area", "Admin Level": "admin_level", "Year": "year", **MAP_METRICS})
    wide.columns.name = None
    return wide[["area", "admin_level", "year", "incidence_per_1000", "pfpr"]]


def who_cache_path(indicator: str) -> Path:
    """Cache path for one WHO indicator's raw JSON response."""
    return config.RAW_WHO_DIR / f"{indicator.lower()}_{config.COUNTRY_ISO3.lower()}.json"


def fetch_who_indicator(indicator: str, timeout: int = 60, retries: int = 3) -> list[dict]:
    """Return the WHO GHO rows for Rwanda for one indicator, from cache if available."""
    path = who_cache_path(indicator)
    if path.exists():
        return json.loads(path.read_text())["value"]

    url = WHO_API.format(indicator=indicator)
    params = {"$filter": f"SpatialDim eq '{config.COUNTRY_ISO3}'"}
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            break
        except (requests.RequestException, ValueError) as error:
            print(f"[retry {attempt}/{retries}] {indicator}: {error}")
            if attempt == retries:
                raise
            time.sleep(2**attempt)

    config.RAW_WHO_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    time.sleep(1)
    return data["value"]


def load_who_national() -> pd.DataFrame:
    """Fetch (or load cached) all WHO_INDICATORS for Rwanda and combine into one row per year.

    Also derives:
    - who_pop_at_risk = estimated cases / estimated incidence x 1000 (WHO's own denominator)
    - who_confirmed_per_1000 = reported confirmed cases / population at risk x 1000

    Returns:
        One row per year (outer join: years missing for an indicator are NaN).
    """
    frames = []
    for indicator, column in WHO_INDICATORS.items():
        rows = fetch_who_indicator(indicator)
        dims = {(row.get("Dim1"), row.get("Dim2"), row.get("Dim3")) for row in rows}
        assert dims == {(None, None, None)}, f"{indicator} has breakdowns we don't handle: {dims}"
        series = pd.DataFrame({"year": [int(r["TimeDim"]) for r in rows],
                               column: [r["NumericValue"] for r in rows]})
        assert series["year"].is_unique, f"{indicator} has duplicate years"
        frames.append(series.set_index("year"))

    who = pd.concat(frames, axis=1).sort_index().reset_index()
    who["who_pop_at_risk"] = who["who_est_cases"] / who["who_est_incidence_per_1000"] * 1000
    who["who_confirmed_per_1000"] = who["who_confirmed_cases"] / who["who_pop_at_risk"] * 1000
    return who
