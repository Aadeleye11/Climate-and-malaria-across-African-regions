"""Helpers for exploratory analysis: periods, national aggregation, "within-district" comparisons, and
consistent figure styling.

The key idea for testing climate hypotheses is `two_way_demean`. Raw correlations between climate and
malaria are misleading here, because:
- districts differ permanently (lowlands are warmer AND have more malaria), and
- every district shares national shocks (bed-net campaigns, the 2000s decline) that happen to coincide
  with climate trends.
Removing each district's own average and each year's national average leaves "was this district unusually
warm, relative to itself and to that year's national picture?" That's a much fairer test.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import config

# --- Periods ----------------------------------------------------------------
PEAK_YEAR: int = 2017  # WHO's national peak (Checkpoint 1)
PERIODS: dict[str, tuple[int, int]] = {
    "Before surge (2000-2011)": (2000, 2011),
    "Surge (2012-2017)": (2012, 2017),
    "After peak (2018-2025)": (2018, 2025),
}


def period_of(year: int) -> str:
    """Label a year with its period (before surge / surge / after peak)."""
    for label, (start, end) in PERIODS.items():
        if start <= year <= end:
            return label
    raise ValueError(f"Year {year} is outside every period")


# --- Colours (validated reference palette from the dataviz guidelines) --------
# Categorical slots in fixed order; never more than 3 in scatter/point charts.
SERIES: list[str] = ["#257de0", "#f47230", "#00b894"]
PERIOD_COLORS: dict[str, str] = dict(zip(PERIODS, SERIES))
SEQUENTIAL_CMAP: str = "Blues"   # one hue, light -> dark, for maps
DIVERGING_CMAP: str = "RdBu_r"   # blue (negative) <-> red (positive), grey-white midpoint
TEXT_SECONDARY: str = "#666666"
GRID: str = "#e5e5e5"


def set_style() -> None:
    """Quiet, consistent matplotlib style: thin solid grid, no top/right spines, readable sizes."""
    plt.rcParams.update({
        "figure.dpi": 100,
        "savefig.dpi": 150,
        "savefig.bbox": "tight",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linestyle": "-",
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "legend.frameon": False,
        "lines.linewidth": 2,
    })


def save_figure(fig: plt.Figure, name: str) -> Path:
    """Save a figure as figures/<name>.png at 150 dpi and return the path."""
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = config.FIGURES_DIR / f"{name}.png"
    fig.savefig(path)
    return path


# --- Aggregation & comparisons ------------------------------------------------

def national_weighted(df: pd.DataFrame, cols: list[str], weight: str = "population") -> pd.DataFrame:
    """Population-weighted national value per year for each column in `cols`."""
    def weighted(group: pd.DataFrame) -> pd.Series:
        w = group[weight]
        return pd.Series({c: np.sum(group[c] * w) / np.sum(w) for c in cols})

    return df.groupby("year")[cols + [weight]].apply(weighted).reset_index()


def two_way_demean(df: pd.DataFrame, cols: list[str], unit: str = "district", time: str = "year") -> pd.DataFrame:
    """Remove each unit's mean and each year's mean from `cols` (the 'within' transformation).

    value - unit mean - year mean + overall mean

    For a balanced panel (every district in every year, which we check), this is exactly the residual
    from a regression on district and year fixed effects. Rows with NaN in a column are left NaN.

    Returns:
        Copy of df with columns <col>_within added.
    """
    out = df.copy()
    for col in cols:
        valid = out[col].notna()
        sub = out.loc[valid]
        unit_mean = sub.groupby(unit)[col].transform("mean")
        time_mean = sub.groupby(time)[col].transform("mean")
        out.loc[valid, f"{col}_within"] = sub[col] - unit_mean - time_mean + sub[col].mean()
    return out


def district_bootstrap_corr(
    df: pd.DataFrame, x: str, y: str, n_boot: int = 2000, seed: int = 0, cluster: str = "district"
) -> tuple[float, float, float]:
    """Correlation of x and y with a 95% interval from resampling whole districts.

    Why resample districts, not rows? The 26 years of one district are not independent of each other.
    Resampling rows would pretend we have ~750 independent observations and give falsely narrow intervals.
    Resampling districts (with replacement) respects that each district is one connected story.

    Returns:
        (correlation, lower 2.5%, upper 97.5%)
    """
    data = df[[cluster, x, y]].dropna()
    point = data[x].corr(data[y])
    groups = {name: g[[x, y]].to_numpy() for name, g in data.groupby(cluster)}
    names = list(groups)
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        sample = np.vstack([groups[names[i]] for i in rng.integers(0, len(names), len(names))])
        boots.append(np.corrcoef(sample[:, 0], sample[:, 1])[0, 1])
    low, high = np.percentile(boots, [2.5, 97.5])
    return float(point), float(low), float(high)


def correlation_table(df: pd.DataFrame, target: str, features: list[str]) -> pd.Series:
    """Pearson correlation of each feature with the target, dropping rows with NaN pairwise."""
    return pd.Series({f: df[[f, target]].dropna().corr().iloc[0, 1] for f in features})
