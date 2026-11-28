"""Export the data the interactive explorer (docs/) needs into one compact JSON file.

Run from the repo root after notebook 01:
    python -m src.export_web

Output: docs/data/rwanda.js (a script that sets window.RWANDA_DATA, so the page also works when
opened straight from disk, where browsers block loading a separate .json file)
- districts: simplified GeoJSON (30 district outlines) with name, province, elevation
- years: 2000-2025
- district_series: per district, one array per measure, aligned with `years`
- national: MAP national incidence, WHO estimated incidence, WHO reported confirmed per 1,000,
  national rainfall/temperature anomalies, bed-net access (all aligned with `years`; null where missing)

Geometry is simplified (~500 m tolerance) and coordinates rounded to 4 decimals (~10 m) to keep the file small;
that's far finer than the ~5 km malaria pixels, so it loses nothing meaningful.
"""

import json
import math

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient

from src import boundaries, config, eda, malaria

OUTPUT = config.ROOT / "docs" / "data" / "rwanda.js"
SIMPLIFY_DEGREES = 0.005


def _clean(value: float | int | None, digits: int = 2) -> float | None:
    """Round a number for JSON, turning NaN into null."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return round(float(value), digits)


def _round_coords(coords, digits: int = 4):
    """Recursively round nested coordinate lists."""
    if isinstance(coords[0], (int, float)):
        return [round(c, digits) for c in coords]
    return [_round_coords(c, digits) for c in coords]


def clockwise(geom: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
    """Orient outer rings clockwise, the winding order D3's spherical geometry expects.

    GeoJSON (and shapely) use counter-clockwise outer rings. D3 reads those as "everything except this
    shape", which fills the whole map with one colour. sign=-1 flips them to clockwise.
    """
    if isinstance(geom, MultiPolygon):
        return MultiPolygon([orient(part, sign=-1.0) for part in geom.geoms])
    return orient(geom, sign=-1.0)


def build() -> dict:
    """Assemble the explorer's data from the processed tables and cached WHO data."""
    district_year = pd.read_csv(config.DISTRICT_YEAR_CSV)
    years = list(range(config.MAP_FIRST_YEAR, config.MAP_LAST_YEAR + 1))

    shapes = boundaries.load_boundaries("ADM2").rename(columns={"shapeName": "district"})
    shapes = shapes.merge(
        district_year.groupby("district")[["province", "elevation_m"]].first().reset_index(),
        on="district", validate="1:1",
    )
    simplified = shapes.copy()
    simplified["geometry"] = (shapes.to_crs(config.LATLON_CRS).geometry
                             .simplify(SIMPLIFY_DEGREES, preserve_topology=True)
                             .map(clockwise))

    features = []
    for row in simplified.itertuples():
        geo = gpd.GeoSeries([row.geometry]).__geo_interface__["features"][0]["geometry"]
        features.append({
            "type": "Feature",
            "properties": {"name": row.district, "province": row.province, "elevation_m": round(row.elevation_m)},
            "geometry": {"type": geo["type"], "coordinates": _round_coords(geo["coordinates"])},
        })

    measures = {
        "incidence": ("incidence_per_1000", 1),
        "lci": ("incidence_lci", 1),
        "uci": ("incidence_uci", 1),
        "rain_mm": ("rain_total_mm", 0),
        "rain_anomaly": ("rain_anomaly", 2),
        "t2m": ("t2m_mean", 2),
        "t2m_anomaly": ("t2m_anomaly", 2),
    }
    district_series = {}
    for name, group in district_year.groupby("district"):
        group = group.set_index("year").reindex(years)
        district_series[name] = {key: [_clean(v, d) for v in group[col]] for key, (col, d) in measures.items()}

    map_national = malaria.load_map_table(config.MAP_NATIONAL_CSV).set_index("year").reindex(years)
    who = malaria.load_who_national().set_index("year").reindex(years)
    nat_climate = eda.national_weighted(district_year, ["rain_total_mm", "t2m_mean"]).set_index("year").reindex(years)
    national = {
        "map": [_clean(v, 1) for v in map_national["incidence_per_1000"]],
        "who_estimated": [_clean(v, 1) for v in who["who_est_incidence_per_1000"]],
        "who_confirmed": [_clean(v, 1) for v in who["who_confirmed_per_1000"]],
        "rain_mm": [_clean(v, 0) for v in nat_climate["rain_total_mm"]],
        "rain_anomaly_mm": [_clean(v, 0) for v in nat_climate["rain_total_mm"] - nat_climate["rain_total_mm"].mean()],
        "t2m": [_clean(v, 2) for v in nat_climate["t2m_mean"]],
        "t2m_anomaly": [_clean(v, 2) for v in nat_climate["t2m_mean"] - nat_climate["t2m_mean"].mean()],
        "itn_access_pct": [_clean(v, 1) for v in who["who_itn_access_pct"]],
    }

    return {
        "years": years,
        "districts": {"type": "FeatureCollection", "features": features},
        "district_series": district_series,
        "national": national,
        "notes": {
            "map": "Malaria Atlas Project, P. falciparum incidence (GBD 2025 release), population-weighted to districts. CC BY 3.0.",
            "who": "WHO Global Health Observatory: estimated malaria incidence per 1,000 at risk; reported confirmed cases per 1,000. CC BY-NC-SA 3.0 IGO.",
            "climate": "Rainfall: CHIRPS v3. Temperature: NASA POWER adjusted to district elevation. Anomalies are z-scores vs each district's 1999-2025 normal.",
        },
    }


def main() -> None:
    data = build()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("window.RWANDA_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f"Wrote {OUTPUT.relative_to(config.ROOT)} ({OUTPUT.stat().st_size / 1024:.0f} KB): "
          f"{len(data['districts']['features'])} districts x {len(data['years'])} years")


if __name__ == "__main__":
    main()
