"""Tests for src/features.py on tiny hand-made tables, where the right answer is easy to check by eye."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import features  # noqa: E402


def make_month(district: str, year: int, rain: list[float], temp: list[float]) -> pd.DataFrame:
    """Build 12 monthly rows for one district-year."""
    return pd.DataFrame({
        "district": district,
        "year": year,
        "month": range(1, 13),
        "rain_mm": rain,
        "t2m": temp,
        "t2m_min": [t - 5 for t in temp],
        "t2m_max": [t + 5 for t in temp],
        "rh2m": 70.0,
    })


# --- monthly_to_annual -------------------------------------------------------

def test_monthly_to_annual_sums_rain_and_averages_temperature():
    month = make_month("A", 2010, rain=[10.0] * 12, temp=[18.0] * 6 + [20.0] * 6)
    annual = features.monthly_to_annual(month)

    assert len(annual) == 1
    row = annual.iloc[0]
    assert row["rain_total_mm"] == pytest.approx(120.0)   # summed
    assert row["t2m_mean"] == pytest.approx(19.0)         # averaged
    assert row["t2m_min_mean"] == pytest.approx(14.0)
    assert row["t2m_max_mean"] == pytest.approx(24.0)
    assert row["rh2m_mean"] == pytest.approx(70.0)


def test_monthly_to_annual_rejects_incomplete_year():
    month = make_month("A", 2010, rain=[10.0] * 12, temp=[18.0] * 12).iloc[:11]
    with pytest.raises(ValueError):
        features.monthly_to_annual(month)


# --- seasonal_totals ---------------------------------------------------------

def test_seasonal_totals_sums_only_the_chosen_months():
    rain = [float(m) for m in range(1, 13)]  # January = 1 mm ... December = 12 mm
    month = make_month("A", 2010, rain=rain, temp=[18.0] * 12)

    long_rains = features.seasonal_totals(month, [3, 4, 5], "long")
    short_rains = features.seasonal_totals(month, [9, 10, 11, 12], "short")

    assert long_rains["long"].iloc[0] == pytest.approx(3 + 4 + 5)
    assert short_rains["short"].iloc[0] == pytest.approx(9 + 10 + 11 + 12)


def test_seasonal_totals_keeps_districts_and_years_separate():
    month = pd.concat([
        make_month("A", 2010, rain=[1.0] * 12, temp=[18.0] * 12),
        make_month("B", 2010, rain=[2.0] * 12, temp=[18.0] * 12),
        make_month("A", 2011, rain=[3.0] * 12, temp=[18.0] * 12),
    ])
    totals = features.seasonal_totals(month, [3, 4, 5], "long").set_index(["district", "year"])["long"]
    assert totals[("A", 2010)] == pytest.approx(3.0)
    assert totals[("B", 2010)] == pytest.approx(6.0)
    assert totals[("A", 2011)] == pytest.approx(9.0)


# --- count_months_in_range ---------------------------------------------------

def test_count_months_in_range_includes_edges_and_counts_zero():
    rain = [50.0, 87.0, 150.0, 223.0, 224.0, 300.0] + [0.0] * 6  # 87, 150, 223 qualify
    month = pd.concat([
        make_month("A", 2010, rain=rain, temp=[18.0] * 12),
        make_month("B", 2010, rain=[0.0] * 12, temp=[18.0] * 12),   # none qualify
    ])
    counts = features.count_months_in_range(month, "rain_mm", 87, 223, "moderate").set_index("district")["moderate"]
    assert counts["A"] == 3
    assert counts["B"] == 0


# --- add_lags ----------------------------------------------------------------

def test_add_lags_does_not_leak_between_districts():
    year = pd.DataFrame({
        "district": ["A", "A", "A", "B", "B", "B"],
        "year": [2010, 2011, 2012, 2010, 2011, 2012],
        "incidence": [1.0, 2.0, 3.0, 100.0, 200.0, 300.0],
    })
    lagged = features.add_lags(year, ["incidence"]).set_index(["district", "year"])["incidence_lag1"]

    # First year of each district is NaN, NOT the previous district's last value.
    assert np.isnan(lagged[("A", 2010)])
    assert np.isnan(lagged[("B", 2010)])   # would be 3.0 if it leaked from A
    assert lagged[("A", 2011)] == 1.0
    assert lagged[("A", 2012)] == 2.0
    assert lagged[("B", 2011)] == 100.0
    assert lagged[("B", 2012)] == 200.0


def test_add_lags_handles_unsorted_input():
    year = pd.DataFrame({
        "district": ["B", "A", "B", "A"],
        "year": [2011, 2011, 2010, 2010],
        "x": [20.0, 2.0, 10.0, 1.0],
    })
    lagged = features.add_lags(year, ["x"]).set_index(["district", "year"])["x_lag1"]
    assert lagged[("A", 2011)] == 1.0
    assert lagged[("B", 2011)] == 10.0


def test_add_lags_rejects_missing_years():
    year = pd.DataFrame({"district": ["A", "A"], "year": [2010, 2012], "x": [1.0, 2.0]})
    with pytest.raises(ValueError):
        features.add_lags(year, ["x"])


# --- add_anomalies -----------------------------------------------------------

def test_add_anomalies_uses_each_districts_own_mean_and_std():
    year = pd.DataFrame({
        "district": ["A", "A", "A", "B", "B", "B"],
        "year": [2010, 2011, 2012] * 2,
        "rain_total_mm": [900.0, 1000.0, 1100.0, 1900.0, 2000.0, 2100.0],
    })
    out = features.add_anomalies(year, ["rain_total_mm"])
    # Same pattern around different means -> identical anomalies: -1, 0, +1 for both districts.
    assert out["rain_anomaly"].tolist() == pytest.approx([-1.0, 0.0, 1.0, -1.0, 0.0, 1.0])


# --- eda.two_way_demean ------------------------------------------------------

def test_two_way_demean_removes_district_and_year_effects():
    from src import eda

    # value = district effect + year effect + one "shock" in (B, 2011).
    district_effect = {"A": 10.0, "B": 50.0}
    year_effect = {2010: 0.0, 2011: 5.0, 2012: -2.0}
    rows = []
    for d, de in district_effect.items():
        for y, ye in year_effect.items():
            shock = 3.0 if (d, y) == ("B", 2011) else 0.0
            rows.append({"district": d, "year": y, "x": de + ye + shock})
    out = eda.two_way_demean(pd.DataFrame(rows), ["x"])

    # Without the shock everything would be 0; the within values must sum to 0 per district and per year.
    assert out.groupby("district")["x_within"].sum().abs().max() == pytest.approx(0.0, abs=1e-9)
    assert out.groupby("year")["x_within"].sum().abs().max() == pytest.approx(0.0, abs=1e-9)
    # The shocked cell is the most positive one.
    assert out.loc[out["x_within"].idxmax(), ["district", "year"]].tolist() == ["B", 2011]
