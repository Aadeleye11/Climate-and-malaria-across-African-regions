"""Elevation for Rwanda (Copernicus DEM GLO-90), and elevation-adjusted temperature.

Why? NASA POWER temperature comes from ~55 x 70 km cells, so a cell's temperature describes the
cell's *average* height. Rwanda's districts sit anywhere from ~1,000 m to well over 2,000 m, and
temperature falls with height. We correct each district's temperature to its own elevation:

    T_district = T_cell + lapse_rate x (elevation_district - elevation_cell) / 1000

where lapse_rate is negative (temperature drops ~6.5 deg C per km of height) and elevation_cell is the
elevation POWER reports for its cell. This is a standard downscaling approach; it assumes the lapse
rate is constant across Rwanda and through the year, which we state as a limitation.

Source: Copernicus DEM GLO-90 (90 m), (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH
2014-2018, provided under COPERNICUS by the European Union and ESA. Free to use with attribution.
Public COG tiles on AWS: https://copernicus-dem-90m.s3.amazonaws.com
"""

import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.merge import merge

from src import config

DEM_TILE_URL: str = (
    "https://copernicus-dem-90m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_30_{lat}_00_{lon}_00_DEM/Copernicus_DSM_COG_30_{lat}_00_{lon}_00_DEM.tif"
)
# 1x1 degree tiles named by their lower-left corner: 'S02_E029' covers lat -2 to -1, lon 29 to 30
# (checked by opening a tile). Rwanda spans lat -2.84 to -1.05 and lon 28.86 to 30.90 -> 6 tiles.
RWANDA_TILES: list[tuple[str, str]] = [
    (lat, lon) for lat in ("S02", "S03") for lon in ("E028", "E029", "E030")
]


def tile_path(lat: str, lon: str) -> Path:
    """Cache path for one DEM tile."""
    return config.RAW_DEM_DIR / f"copernicus_dem90_{lat}_{lon}.tif"


def mosaic_path() -> Path:
    """Cache path for the merged Rwanda elevation map."""
    return config.RAW_DEM_DIR / "rwa_dem90_mosaic.tif"


def download_tiles(timeout: int = 120, retries: int = 3) -> list[Path]:
    """Download the 6 DEM tiles covering Rwanda (skips cached ones)."""
    config.RAW_DEM_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for lat, lon in RWANDA_TILES:
        path = tile_path(lat, lon)
        if not path.exists():
            url = DEM_TILE_URL.format(lat=lat, lon=lon)
            for attempt in range(1, retries + 1):
                try:
                    response = requests.get(url, timeout=timeout)
                    response.raise_for_status()
                    path.write_bytes(response.content)
                    print(f"[download] {path.name} ({len(response.content) / 1e6:.1f} MB)")
                    break
                except requests.RequestException as error:
                    print(f"[retry {attempt}/{retries}] {lat} {lon}: {error}")
                    if attempt == retries:
                        raise
                    time.sleep(2**attempt)
        paths.append(path)
    return paths


def build_mosaic() -> Path:
    """Merge the tiles into one Rwanda elevation GeoTIFF (cached)."""
    out = mosaic_path()
    if out.exists():
        return out
    tiles = download_tiles()
    sources = [rasterio.open(p) for p in tiles]
    try:
        mosaic, transform = merge(sources)
        profile = sources[0].profile.copy()
    finally:
        for src in sources:
            src.close()
    profile.update(height=mosaic.shape[1], width=mosaic.shape[2], transform=transform, compress="deflate")
    for key in ("blockxsize", "blockysize", "tiled"):
        profile.pop(key, None)
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(mosaic)
    print(f"[mosaic] {out.name}: {mosaic.shape[2]} x {mosaic.shape[1]} pixels")
    return out


def adjust_temperature(
    temp_c: pd.Series | np.ndarray,
    district_elevation_m: pd.Series | np.ndarray,
    cell_elevation_m: pd.Series | np.ndarray,
    lapse_rate_c_per_km: float = config.LAPSE_RATE_C_PER_KM,
) -> pd.Series | np.ndarray:
    """Shift a cell temperature to a district's own elevation using a constant lapse rate.

    Example: cell at 1,600 m is 20.0 C; district at 2,100 m -> 20.0 + (-6.5) x 0.5 = 16.75 C.
    """
    return temp_c + lapse_rate_c_per_km * (district_elevation_m - cell_elevation_m) / 1000.0
