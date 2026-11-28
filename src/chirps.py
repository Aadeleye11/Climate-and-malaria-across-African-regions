"""Download CHIRPS v3 monthly rainfall for Rwanda (~5.5 km), with caching.

Why CHIRPS and not NASA POWER rainfall? POWER's rainfall comes from MERRA-2, whose ~55 x 70 km cells
put Rwanda's 30 districts into only 8 distinct climate series. CHIRPS (Climate Hazards Center, UCSB)
blends satellite and rain-gauge data at 0.05 degrees (~5.5 km), so every district gets its own rainfall.
It's the standard rainfall dataset for East Africa and is public domain.

Source: https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/
Facts (checked by inspecting a file): one GeoTIFF per month for Africa, EPSG:4326, 0.05 deg,
units = monthly total rainfall in mm, no nodata value set (we treat negative values as missing).

The Africa files are ~5.6 MB each but we read only Rwanda's rows over HTTP, so each month takes a few
seconds and the cached Rwanda clip is a few KB.
"""

import time
from pathlib import Path

import rasterio
from rasterio.windows import from_bounds

from src import config

CHIRPS_URL: str = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.{year}.{month:02d}.tif"

# Rwanda's bounding box padded by ~0.1 deg, so border districts are fully covered.
RWANDA_BOUNDS: tuple[float, float, float, float] = (28.76, -2.94, 31.00, -0.95)


def clip_path(year: int, month: int) -> Path:
    """Cache path for one month's Rwanda clip."""
    return config.RAW_CHIRPS_DIR / f"rwa_chirps_v3_{year}_{month:02d}.tif"


def fetch_month(year: int, month: int, retries: int = 3) -> Path:
    """Read Rwanda's window of one CHIRPS month over HTTP and cache it. Skips if already cached."""
    out_path = clip_path(year, month)
    if out_path.exists():
        return out_path
    config.RAW_CHIRPS_DIR.mkdir(parents=True, exist_ok=True)
    url = CHIRPS_URL.format(year=year, month=month)

    for attempt in range(1, retries + 1):
        try:
            with rasterio.open(url) as src:
                window = from_bounds(*RWANDA_BOUNDS, transform=src.transform).round_offsets().round_lengths()
                data = src.read(1, window=window)
                profile = {
                    "driver": "GTiff",
                    "dtype": "float32",
                    "count": 1,
                    "width": window.width,
                    "height": window.height,
                    "crs": src.crs,
                    "transform": src.window_transform(window),
                    "compress": "deflate",
                }
            break
        except rasterio.errors.RasterioIOError as error:
            print(f"[retry {attempt}/{retries}] {year}-{month:02d}: {error}")
            if attempt == retries:
                raise
            time.sleep(2**attempt)

    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(data, 1)
    return out_path


def fetch_range(first_year: int, last_year: int, pause_seconds: float = 0.5) -> dict[tuple[int, int], Path]:
    """Fetch every month from first_year to last_year (inclusive). Returns {(year, month): clip path}."""
    paths = {}
    n_downloaded = 0
    for year in range(first_year, last_year + 1):
        downloaded_this_year = 0
        for month in range(1, 13):
            cached = clip_path(year, month).exists()
            paths[(year, month)] = fetch_month(year, month)
            if not cached:
                downloaded_this_year += 1
                time.sleep(pause_seconds)
        if downloaded_this_year:
            print(f"  {year}: downloaded {downloaded_this_year} months", flush=True)
        n_downloaded += downloaded_this_year
    print(f"{len(paths)} months: {n_downloaded} downloaded, {len(paths) - n_downloaded} from cache")
    return paths
