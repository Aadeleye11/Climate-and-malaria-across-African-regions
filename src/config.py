"""Project-wide paths and constants.

Everything that might change (year range, season definitions, file locations) lives here,
so notebooks and modules never hard-code it.
"""

from pathlib import Path

# --- Paths -----------------------------------------------------------------
ROOT: Path = Path(__file__).resolve().parent.parent

DATA_DIR: Path = ROOT / "data"
RAW_DIR: Path = DATA_DIR / "raw"
RAW_MAP_DIR: Path = RAW_DIR / "map"
RAW_POWER_DIR: Path = RAW_DIR / "power"
RAW_BOUNDARIES_DIR: Path = RAW_DIR / "boundaries"
PROCESSED_DIR: Path = DATA_DIR / "processed"
FIGURES_DIR: Path = ROOT / "figures"

MAP_NATIONAL_CSV: Path = RAW_MAP_DIR / "National Unit-data.csv"
MAP_SUBNATIONAL_CSV: Path = RAW_MAP_DIR / "Subnational Unit-data.csv"

MAP_PIXEL_ZIP: Path = RAW_MAP_DIR / "2026_GBD2025_Global_Pf_Incidence_Rate_2000.zip"
RAW_MAP_PIXEL_DIR: Path = RAW_MAP_DIR / "pixel"
RAW_WORLDPOP_DIR: Path = RAW_DIR / "worldpop"
RAW_CHIRPS_DIR: Path = RAW_DIR / "chirps"
RAW_DEM_DIR: Path = RAW_DIR / "dem"
RAW_WHO_DIR: Path = RAW_DIR / "who"

DISTRICT_POINTS_CSV: Path = PROCESSED_DIR / "district_points.csv"
DISTRICT_INCIDENCE_CSV: Path = PROCESSED_DIR / "district_year_incidence.csv"
DISTRICT_MONTH_CLIMATE_CSV: Path = PROCESSED_DIR / "district_month_climate.csv"
DISTRICT_ELEVATION_CSV: Path = PROCESSED_DIR / "district_elevation.csv"
DISTRICT_YEAR_CSV: Path = PROCESSED_DIR / "district_year.csv"

# --- Geography -------------------------------------------------------------
COUNTRY_ISO3: str = "RWA"
N_DISTRICTS: int = 30  # used for climate sampling points
N_PROVINCES: int = 5   # unit of analysis (MAP only offers admin-1 for Rwanda)

# Metric CRS for geometry operations (UTM zone 35S), and lat/lon CRS for output.
METRIC_CRS: str = "EPSG:32735"
LATLON_CRS: str = "EPSG:4326"

# --- Time range ------------------------------------------------------------
# MAP covers 2000-2025. Climate starts one year earlier so 2000 has lag-1 features.
MAP_FIRST_YEAR: int = 2000
MAP_LAST_YEAR: int = 2025
CLIMATE_FIRST_YEAR: int = MAP_FIRST_YEAR - 1
CLIMATE_LAST_YEAR: int = MAP_LAST_YEAR

# --- Seasons (Rwanda) ------------------------------------------------------
# Rwanda has two rainy seasons. Malaria transmission peaks ~1-2 months after rain peaks
# (roughly Apr-May and Nov-Dec).
LONG_RAINS_MONTHS: list[int] = [3, 4, 5]          # March-May
SHORT_RAINS_MONTHS: list[int] = [9, 10, 11, 12]   # September-December

# Hypothesis H2: "moderate" monthly rainfall band linked to higher malaria risk (Malaria Journal 2024).
MODERATE_RAIN_LOW_MM: float = 87.0
MODERATE_RAIN_HIGH_MM: float = 223.0

# Temperature falls with height. 6.5 C per km is the standard environmental lapse rate; notebook 01
# checks it against NASA POWER's own cells. Used to adjust cell temperatures to district elevation.
LAPSE_RATE_C_PER_KM: float = -6.5

# Key years in the story.
SURGE_ONSET_YEAR: int = 2012
