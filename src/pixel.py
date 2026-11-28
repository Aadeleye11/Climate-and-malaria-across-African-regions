"""Turn MAP's global incidence rasters into district- and province-level tables.

MAP publishes Rwanda's malaria estimates only at national and province level as tables, but it also
publishes global ~5 km rasters (one GeoTIFF per year). Averaging the pixels inside each district
gives us district-level estimates (30 units instead of 5).

Important: these pixels come from the SAME MAP model as the province table, so this adds spatial
detail, not independent data.

Raster facts (checked by inspecting the files, see notebook 01):
- 4 bands: 1 = Data (mean estimate), 2 = sparsely populated mask, 3 = LCI, 4 = UCI
  (lower/upper credible interval).
- Units: cases per person per year (global max ~0.75). We multiply by 1,000 to match the
  MAP tables' "Cases per Thousand". This is confirmed by comparing against MAP's province table.
- CRS EPSG:4326, resolution 1/24 degree (~4.6 km), nodata = -9999.
"""

import re
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

from src import config

BAND_NAMES: dict[int, str] = {1: "incidence", 3: "incidence_lci", 4: "incidence_uci"}
PER_PERSON_TO_PER_1000: float = 1000.0
# Pad the Rwanda clip by a few pixels so polygons on the border are fully covered.
CLIP_BUFFER_DEG: float = 0.1


def list_zip_rasters(zip_path: Path) -> dict[int, str]:
    """Return {year: tif name inside the zip} for every yearly GeoTIFF in the MAP zip."""
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.endswith(".tif")]
    years = {}
    for name in names:
        match = re.search(r"(\d{4})\.tif$", name)
        if match:
            years[int(match.group(1))] = name
    return dict(sorted(years.items()))


def clipped_path(year: int) -> Path:
    """Cache path for one year's Rwanda clip."""
    return config.RAW_MAP_PIXEL_DIR / f"rwa_pf_incidence_rate_{year}.tif"


def clip_year_to_rwanda(zip_path: Path, tif_name: str, year: int, bounds: tuple[float, float, float, float]) -> Path:
    """Read only Rwanda's window from a global raster inside the zip and save it as a small GeoTIFF.

    Why read from the zip directly? The 26 global rasters are ~17.5 GB uncompressed. Reading a
    window straight out of the zip means we never unpack them; each Rwanda clip is a few KB.

    Args:
        zip_path: Path to the MAP zip.
        tif_name: Name of the yearly GeoTIFF inside the zip.
        year: Year (used for the output file name).
        bounds: (min_lon, min_lat, max_lon, max_lat) to clip, already buffered.

    Returns:
        Path to the cached clip (skips work if it already exists).
    """
    out_path = clipped_path(year)
    if out_path.exists():
        return out_path
    config.RAW_MAP_PIXEL_DIR.mkdir(parents=True, exist_ok=True)

    with rasterio.open(f"zip://{zip_path}!/{tif_name}") as src:
        window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
        data = src.read(window=window)
        profile = src.profile.copy()
        profile.update(
            width=window.width,
            height=window.height,
            transform=src.window_transform(window),
            compress="deflate",
            tiled=False,
        )
        profile.pop("blockxsize", None)
        profile.pop("blockysize", None)
        descriptions = src.descriptions

    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(data)
        for i, desc in enumerate(descriptions, start=1):
            if desc:
                dst.set_band_description(i, desc)
    return out_path


def clip_all_years(zip_path: Path, boundary: gpd.GeoDataFrame) -> dict[int, Path]:
    """Clip every year in the zip to Rwanda (buffered bounding box). Returns {year: clip path}."""
    min_lon, min_lat, max_lon, max_lat = boundary.to_crs(config.LATLON_CRS).total_bounds
    bounds = (
        min_lon - CLIP_BUFFER_DEG,
        min_lat - CLIP_BUFFER_DEG,
        max_lon + CLIP_BUFFER_DEG,
        max_lat + CLIP_BUFFER_DEG,
    )
    rasters = list_zip_rasters(zip_path)
    return {year: clip_year_to_rwanda(zip_path, name, year, bounds) for year, name in rasters.items()}


def zonal_means(
    clip_path: Path,
    polygons: gpd.GeoDataFrame,
    name_col: str,
    population: np.ndarray | None = None,
) -> pd.DataFrame:
    """Average each band's pixels inside each polygon, optionally weighted by population.

    A pixel counts as "inside" when its centre falls inside the polygon (rasterio's default).

    - population=None: simple mean (every ~4.6 km pixel counts equally).
    - population given: population-weighted mean = sum(rate x people) / sum(people). This is the
      incidence rate for the people actually living there, which is what MAP's tables report.

    Args:
        clip_path: A Rwanda clip GeoTIFF.
        polygons: Areas to summarise, in EPSG:4326.
        name_col: Column holding each area's name.
        population: People per pixel on the SAME grid as the clip (see population.population_on_grid).

    Returns:
        One row per polygon: name_col, n_pixels, n_zero_pixels, population (if weighted), and the
        mean of each band in BAND_NAMES, converted to cases per 1,000 per year.
    """
    rows = []
    with rasterio.open(clip_path) as src:
        bands = src.read().astype("float64")
        nodata = src.nodata
        shape, transform = (src.height, src.width), src.transform

    for _, poly in polygons.iterrows():
        inside = geometry_mask([poly.geometry], out_shape=shape, transform=transform, invert=True)
        valid = inside & (bands[0] != nodata)
        row = {
            name_col: poly[name_col],
            "n_pixels": int(valid.sum()),
            "n_zero_pixels": int((bands[0][valid] == 0).sum()),
        }
        if population is not None:
            weights = population[valid]
            row["population"] = float(weights.sum())
        for band, label in BAND_NAMES.items():
            values = bands[band - 1][valid]
            if values.size == 0:
                mean = np.nan
            elif population is None:
                mean = float(values.mean())
            else:
                mean = float(np.sum(values * weights) / np.sum(weights))
            row[label] = mean * PER_PERSON_TO_PER_1000
        rows.append(row)
    return pd.DataFrame(rows)


def build_table(
    clips: dict[int, Path],
    polygons: gpd.GeoDataFrame,
    name_col: str,
    populations: dict[int, np.ndarray] | None = None,
) -> pd.DataFrame:
    """Run zonal_means for every year and stack into one long table (name_col, year, ...).

    Args:
        populations: optional {year: people-per-pixel array}; if given, means are population-weighted.
    """
    frames = []
    for year, path in clips.items():
        population = populations[year] if populations is not None else None
        frame = zonal_means(path, polygons, name_col, population)
        frame.insert(1, "year", year)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)
