"""Turn monthly climate into annual district features.

Every function is "pure": DataFrame in, new DataFrame out, no hidden state. That makes each one easy
to test on a tiny hand-made table (see tests/test_features.py).

All functions expect a `district` column and a `year` column (plus `month` for monthly input).
"""

import pandas as pd

KEYS: list[str] = ["district", "year"]


def monthly_to_annual(df_month: pd.DataFrame) -> pd.DataFrame:
    """Calendar-year summaries: rainfall is summed; temperature and humidity are averaged.

    Why sum vs mean? Rainfall accumulates (a year's total), while temperature and humidity are
    levels (a typical value over the year).

    Requires 12 months per district-year; raises otherwise, so a partial year can't masquerade as a
    dry year.

    Returns:
        Columns: district, year, rain_total_mm, t2m_mean, t2m_min_mean, t2m_max_mean, rh2m_mean
    """
    months_per_year = df_month.groupby(KEYS)["month"].nunique()
    incomplete = months_per_year[months_per_year != 12]
    if not incomplete.empty:
        raise ValueError(f"District-years without 12 months: {incomplete.to_dict()}")

    annual = df_month.groupby(KEYS).agg(
        rain_total_mm=("rain_mm", "sum"),
        t2m_mean=("t2m", "mean"),
        t2m_min_mean=("t2m_min", "mean"),
        t2m_max_mean=("t2m_max", "mean"),
        rh2m_mean=("rh2m", "mean"),
    )
    return annual.reset_index()


def seasonal_totals(df_month: pd.DataFrame, months: list[int], name: str, col: str = "rain_mm") -> pd.DataFrame:
    """Sum `col` over the given calendar months of each year, e.g. long rains = [3, 4, 5].

    Seasons here sit inside one calendar year (Rwanda's Sep-Dec short rains don't cross into January),
    so no year-boundary handling is needed.

    Returns:
        Columns: district, year, <name>
    """
    in_season = df_month[df_month["month"].isin(months)]
    totals = in_season.groupby(KEYS)[col].sum().rename(name)
    return totals.reset_index()


def count_months_in_range(
    df_month: pd.DataFrame, col: str, low: float, high: float, name: str
) -> pd.DataFrame:
    """Count months per year where low <= col <= high (e.g. 'moderate' rain of 87-223 mm, hypothesis H2).

    District-years with no qualifying month get 0 (not missing).

    Returns:
        Columns: district, year, <name>
    """
    in_range = df_month[col].between(low, high, inclusive="both")
    counts = in_range.groupby([df_month["district"], df_month["year"]]).sum().astype(int).rename(name)
    return counts.reset_index()


def add_anomalies(df_year: pd.DataFrame, cols: list[str], suffix: str = "_anomaly") -> pd.DataFrame:
    """Add a z-score per column, relative to each district's OWN mean and standard deviation.

    anomaly = (value - district mean) / district std

    Why per district? A 1,200 mm year is dry for a highland district but wet for the eastern lowlands.
    Comparing each district to its own normal shows "unusually wet/warm for here".

    Note: the mean/std use the whole period, so for forecasting this peeks at future years. Use these
    for exploration; the forecasting notebook handles that separately.

    Column naming follows anomaly_name(): 'rain_total_mm' -> 'rain_anomaly', 't2m_mean' -> 't2m_anomaly'.
    """
    out = df_year.copy()
    grouped = out.groupby("district")
    for col in cols:
        mean = grouped[col].transform("mean")
        std = grouped[col].transform("std")
        out[anomaly_name(col, suffix)] = (out[col] - mean) / std
    return out


def anomaly_name(col: str, suffix: str = "_anomaly") -> str:
    """Short anomaly column name: 'rain_total_mm' -> 'rain_anomaly', 't2m_mean' -> 't2m_anomaly'."""
    base = col.replace("_total_mm", "").replace("_mm", "").replace("_mean", "")
    return f"{base}{suffix}"


def add_lags(df_year: pd.DataFrame, cols: list[str], lag: int = 1) -> pd.DataFrame:
    """Add previous-year values of `cols`, computed within each district.

    Sorted by district then year, shifted within each district, so a value can never leak from one
    district into the next. Each district's first `lag` years get NaN. Also requires consecutive years:
    a gap would make "previous row" differ from "previous year", so we raise instead.

    Returns:
        Copy of df_year with columns <col>_lag<lag>.
    """
    out = df_year.sort_values(KEYS).reset_index(drop=True)
    gaps = out.groupby("district")["year"].diff().dropna()
    if not (gaps == 1).all():
        raise ValueError("Years are not consecutive within every district; lags would be wrong.")
    for col in cols:
        out[f"{col}_lag{lag}"] = out.groupby("district")[col].shift(lag)
    return out
