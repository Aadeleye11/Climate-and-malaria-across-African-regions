"""Download and load Rwanda's administrative boundaries, and compute district sampling points.

Source: geoBoundaries (gbOpen, CC BY 4.0). https://www.geoboundaries.org

Why district points when the analysis is at province level?
MAP only gives province (admin-1) malaria data, but climate varies a lot inside a province
(e.g. lowland east vs highland west of Southern Province). Sampling climate at 30 district
points and averaging them per province represents a province's climate better than one point.
"""

import json
from pathlib import Path

import geopandas as gpd
import requests

from src import config

GEOBOUNDARIES_API: str = "https://www.geoboundaries.org/api/current/gbOpen/{iso3}/{level}/"

# Official count of districts per province (Rwanda's 2006 administrative structure).
# Used to check that our point-in-polygon province assignment is correct.
EXPECTED_DISTRICTS_PER_PROVINCE: dict[str, int] = {
    "Kigali City": 3,
    "Northern Province": 5,
    "Southern Province": 8,
    "Eastern Province": 7,
    "Western Province": 7,
}


# geoBoundaries and MAP spell one province differently. We standardise on MAP's names, since
# MAP is our target data. Explicit mapping (not fuzzy matching) so every rename is visible.
GEOBOUNDARIES_TO_MAP_PROVINCE: dict[str, str] = {
    "City of Kigali": "Kigali City",
}


def standardise_province_name(name: str) -> str:
    """Convert a geoBoundaries province name to the MAP spelling (unchanged if no mapping needed)."""
    return GEOBOUNDARIES_TO_MAP_PROVINCE.get(name, name)


def check_district_points(points: gpd.GeoDataFrame) -> None:
    """Assert the district points table is complete and correctly assigned to provinces.

    Raises AssertionError with a clear message if anything is off, so we never continue
    with missing or misassigned districts.
    """
    assert len(points) == config.N_DISTRICTS, f"Expected {config.N_DISTRICTS} districts, got {len(points)}"
    assert points["district"].is_unique, "Duplicate district names"
    unassigned = points.loc[points["province"].isna(), "district"].tolist()
    assert not unassigned, f"Districts not inside any province: {unassigned}"
    counts = points["province"].value_counts().to_dict()
    assert counts == EXPECTED_DISTRICTS_PER_PROVINCE, (
        f"District counts per province don't match the official structure.\n"
        f"  got:      {counts}\n  expected: {EXPECTED_DISTRICTS_PER_PROVINCE}"
    )


def boundary_path(level: str) -> Path:
    """Return the cache path for a boundary level, e.g. 'ADM2' -> data/raw/boundaries/rwa_adm2.geojson."""
    return config.RAW_BOUNDARIES_DIR / f"{config.COUNTRY_ISO3.lower()}_{level.lower()}.geojson"


def metadata_path(level: str) -> Path:
    """Return the cache path for the geoBoundaries metadata JSON of a level."""
    return config.RAW_BOUNDARIES_DIR / f"{config.COUNTRY_ISO3.lower()}_{level.lower()}_meta.json"


def download_boundaries(level: str, timeout: int = 60) -> Path:
    """Download a geoBoundaries GeoJSON for Rwanda, unless it is already cached.

    The API returns metadata JSON; its `gjDownloadURL` field points to the actual GeoJSON.
    We also save the metadata so the README can cite the exact source, year and license.

    Args:
        level: 'ADM1' (provinces) or 'ADM2' (districts).
        timeout: Seconds to wait for each HTTP request.

    Returns:
        Path to the cached GeoJSON file.
    """
    out_path = boundary_path(level)
    if out_path.exists():
        print(f"[cache] {out_path.name} already downloaded")
        return out_path

    config.RAW_BOUNDARIES_DIR.mkdir(parents=True, exist_ok=True)

    meta_url = GEOBOUNDARIES_API.format(iso3=config.COUNTRY_ISO3, level=level)
    meta_response = requests.get(meta_url, timeout=timeout)
    meta_response.raise_for_status()
    meta = meta_response.json()
    metadata_path(level).write_text(json.dumps(meta, indent=2))

    geojson_response = requests.get(meta["gjDownloadURL"], timeout=timeout)
    geojson_response.raise_for_status()
    out_path.write_bytes(geojson_response.content)
    print(f"[download] {out_path.name} ({len(geojson_response.content) / 1e6:.1f} MB)")
    return out_path


def load_boundaries(level: str) -> gpd.GeoDataFrame:
    """Load a cached boundary level (downloading it first if needed), in lat/lon (EPSG:4326)."""
    path = download_boundaries(level)
    gdf = gpd.read_file(path)
    return gdf.to_crs(config.LATLON_CRS)


def district_points(districts: gpd.GeoDataFrame, provinces: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Compute one sampling point per district and assign each district to its province.

    Why representative_point() and not centroid?
    A centroid can fall outside an oddly shaped polygon (e.g. a crescent). A representative
    point is guaranteed to be inside the polygon, so the climate we sample is really from that district.

    Why project first?
    Geometry calculations on raw lat/lon degrees are distorted. We project to UTM 35S (metres),
    compute the point there, then convert back to lat/lon for the NASA POWER API.

    Province assignment: the district layer has no province field, so we check which province
    polygon contains each district's point (a spatial join).

    Args:
        districts: ADM2 layer with a `shapeName` column.
        provinces: ADM1 layer with a `shapeName` column.

    Returns:
        GeoDataFrame with columns district, province (MAP spelling), lat, lon, geometry (the point).
    """
    districts_metric = districts.to_crs(config.METRIC_CRS)
    points_metric = districts_metric.geometry.representative_point()
    points = gpd.GeoDataFrame(
        {"district": districts["shapeName"].values},
        geometry=points_metric.values,
        crs=config.METRIC_CRS,
    ).to_crs(config.LATLON_CRS)

    province_shapes = provinces[["shapeName", "geometry"]].rename(columns={"shapeName": "province"})
    joined = gpd.sjoin(points, province_shapes, how="left", predicate="within")
    joined = joined.drop(columns="index_right")
    joined["province"] = joined["province"].map(standardise_province_name, na_action="ignore")

    joined["lat"] = joined.geometry.y
    joined["lon"] = joined.geometry.x
    result = joined[["district", "province", "lat", "lon", "geometry"]]
    return result.sort_values(["province", "district"]).reset_index(drop=True)
