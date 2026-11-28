"""Generic helpers: put a raster on another raster's grid, and average a grid within each district.

Used for CHIRPS rainfall and elevation. (MAP's multi-band incidence rasters have their own
version in pixel.py, which also tracks uncertainty bands and zero pixels.)
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject


def read_grid(path: Path) -> tuple[np.ndarray, Affine, tuple[int, int]]:
    """Read band 1 of a raster as float64, with negative values set to NaN (missing).

    Returns:
        (values, transform, (height, width))
    """
    with rasterio.open(path) as src:
        values = src.read(1).astype("float64")
        if src.nodata is not None:
            values[values == src.nodata] = np.nan
        return values, src.transform, (src.height, src.width)


def resample_to_grid(source_path: Path, target_path: Path, resampling: Resampling = Resampling.average) -> np.ndarray:
    """Resample one raster onto another raster's grid (e.g. 90 m elevation onto the ~5 km CHIRPS grid).

    `Resampling.average` gives each target pixel the mean of the source pixels inside it.
    """
    with rasterio.open(target_path) as target:
        out = np.full((target.height, target.width), np.nan, dtype="float64")
        dst_transform, dst_crs = target.transform, target.crs
    with rasterio.open(source_path) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=out,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=np.nan,
            resampling=resampling,
        )
    return out


def district_masks(
    polygons: gpd.GeoDataFrame, name_col: str, transform: Affine, shape: tuple[int, int]
) -> dict[str, np.ndarray]:
    """Boolean mask per polygon: True where a pixel's centre is inside the polygon.

    Computing masks once and reusing them is much faster than re-masking for each of 324 months.
    """
    return {
        row[name_col]: geometry_mask([row.geometry], out_shape=shape, transform=transform, invert=True)
        for _, row in polygons.iterrows()
    }


def weighted_means(values: np.ndarray, masks: dict[str, np.ndarray], weights: np.ndarray | None = None) -> pd.Series:
    """Mean of `values` inside each mask, optionally weighted (e.g. by population).

    Pixels where `values` is NaN are skipped. Returns a Series indexed by polygon name.
    """
    result = {}
    for name, mask in masks.items():
        use = mask & ~np.isnan(values)
        if not use.any():
            result[name] = np.nan
        elif weights is None:
            result[name] = float(values[use].mean())
        else:
            result[name] = float(np.sum(values[use] * weights[use]) / np.sum(weights[use]))
    return pd.Series(result)
