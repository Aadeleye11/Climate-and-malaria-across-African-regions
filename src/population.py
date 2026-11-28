"""Download WorldPop population rasters for Rwanda and put them on MAP's pixel grid.

Why population? An incidence *rate* for an area should weight each pixel by how many people live
there. A simple average lets empty highland forest (incidence 0, few people) pull the district value
down. MAP's own province figures are population-weighted, so we do the same.

Product: WorldPop "Global 2000-2020 1km UN-adjusted" (alias `wpicuadj1km`, CC BY 4.0,
doi:10.5258/SOTON/WP00671). People per ~1 km cell, country totals matched to UN estimates.
Coverage ends in 2020, so 2021-2025 reuse the 2020 map (documented in the README). We don't stitch
on the newer Global2 series because it uses a different (constrained) method, which would create
an artificial jump in the weights.
"""

import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.warp import Resampling, reproject

from src import config

WORLDPOP_API: str = "https://hub.worldpop.org/rest/data/pop/wpicuadj1km?iso3={iso3}"
WORLDPOP_FIRST_YEAR: int = 2000
WORLDPOP_LAST_YEAR: int = 2020


def population_path(year: int) -> Path:
    """Cache path for one year's WorldPop GeoTIFF."""
    return config.RAW_WORLDPOP_DIR / f"rwa_ppp_{year}_1km_UNadj.tif"


def population_year_for(year: int) -> int:
    """Which WorldPop year to use as weights for a given malaria year (clamped to 2000-2020)."""
    return min(max(year, WORLDPOP_FIRST_YEAR), WORLDPOP_LAST_YEAR)


def download_population(years: list[int], timeout: int = 60, retries: int = 3) -> dict[int, Path]:
    """Download WorldPop GeoTIFFs for the given years, skipping any already cached.

    The WorldPop API lists one entry per year; each has a `files` list with the GeoTIFF URL.

    Returns:
        {year: path to cached GeoTIFF}
    """
    config.RAW_WORLDPOP_DIR.mkdir(parents=True, exist_ok=True)
    paths = {year: population_path(year) for year in years}
    missing = [year for year, path in paths.items() if not path.exists()]
    if not missing:
        print(f"[cache] all {len(years)} WorldPop files already downloaded")
        return paths

    listing = requests.get(WORLDPOP_API.format(iso3=config.COUNTRY_ISO3), timeout=timeout)
    listing.raise_for_status()
    urls = {}
    for entry in listing.json()["data"]:
        tif_urls = [f for f in entry["files"] if f.endswith(".tif")]
        urls[int(entry["popyear"])] = tif_urls[0]

    for year in missing:
        for attempt in range(1, retries + 1):
            try:
                response = requests.get(urls[year], timeout=timeout)
                response.raise_for_status()
                paths[year].write_bytes(response.content)
                print(f"[download] {paths[year].name} ({len(response.content) / 1e6:.2f} MB)")
                break
            except requests.RequestException as error:
                print(f"[retry {attempt}/{retries}] {year}: {error}")
                if attempt == retries:
                    raise
                time.sleep(2**attempt)
        time.sleep(1)  # be polite to the server
    return paths


def population_on_grid(pop_path: Path, target_path: Path) -> np.ndarray:
    """Sum WorldPop people into each pixel of a target raster's grid (MAP's ~5 km grid).

    `Resampling.sum` adds up the ~1 km population cells falling in each ~5 km MAP pixel, so the
    result is "people per MAP pixel". Total population is preserved (checked in the notebook).

    Args:
        pop_path: WorldPop GeoTIFF (people per ~1 km cell).
        target_path: A Rwanda MAP clip whose grid we want to match.

    Returns:
        2-D array of people per MAP pixel, same shape as the target raster. NaN-free (0 where no data).
    """
    with rasterio.open(target_path) as target:
        out = np.zeros((target.height, target.width), dtype="float64")
        dst_transform, dst_crs = target.transform, target.crs
    with rasterio.open(pop_path) as src:
        source = src.read(1).astype("float64")
        source[source == src.nodata] = 0.0
        reproject(
            source=source,
            destination=out,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            src_nodata=None,
            dst_nodata=None,
            resampling=Resampling.sum,
        )
    return out


def raw_population_total(pop_path: Path) -> float:
    """Total people in a WorldPop file (to check the regridding preserved the total)."""
    with rasterio.open(pop_path) as src:
        data = src.read(1).astype("float64")
        return float(data[data != src.nodata].sum())
