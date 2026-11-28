"""Baselines, models and rolling-origin (expanding window) evaluation.

Forecasting setup: predict district incidence in year t using only what is known at the end of year t-1.
For each test year Y: train on all district-years with year < Y, predict all districts for year Y.
Never a random split: a random split would let the model learn from 2018 to "predict" 2015.

All hyperparameter choices happen INSIDE the training years (inner time-based validation), so test years
are never used to pick a configuration.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import GridSearchCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TARGET: str = "incidence_per_1000"
LAG_FEATURES: list[str] = ["incidence_per_1000_lag1"]
CLIMATE_FEATURES: list[str] = [
    "rain_total_mm_lag1",
    "rain_long_season_mm_lag1",
    "rain_short_season_mm_lag1",
    "rain_moderate_months_lag1",
    "t2m_mean_lag1",
    "rain_anom_train_lag1",   # computed per fold from training years only (no peeking)
    "t2m_anom_train_lag1",
]
RIDGE_ALPHAS: np.ndarray = np.logspace(-3, 3, 13)
INNER_VALIDATION_YEARS: int = 3
TOP_K: int = 10


# --- Feature preparation inside a fold ------------------------------------------

def add_training_anomalies(train: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add lagged rain/temperature anomalies using each district's mean and std from TRAINING rows only.

    The anomaly columns in district_year.csv use all years (including future ones), which is fine for
    exploration but leaks information when forecasting. Here the "normal" for each district is learned
    from the training window only and then applied to the test year.
    """
    train, test = train.copy(), test.copy()
    for source, name in [("rain_total_mm_lag1", "rain_anom_train_lag1"), ("t2m_mean_lag1", "t2m_anom_train_lag1")]:
        stats = train.groupby("district")[source].agg(["mean", "std"])
        for frame in (train, test):
            mean = frame["district"].map(stats["mean"])
            std = frame["district"].map(stats["std"]).replace(0, np.nan)
            frame[name] = (frame[source] - mean) / std
    return train, test


def inner_year_splits(years: pd.Series, n_val_years: int = INNER_VALIDATION_YEARS) -> list[tuple[np.ndarray, np.ndarray]]:
    """Time-based validation splits over YEARS (not rows) for tuning inside the training window.

    For each of the last `n_val_years` training years v: fit on years < v, validate on year v.
    Like sklearn's TimeSeriesSplit, but grouped by year so all districts of a year stay together.
    """
    years = np.asarray(years)
    unique = np.sort(np.unique(years))
    splits = []
    for val_year in unique[-n_val_years:]:
        train_idx = np.where(years < val_year)[0]
        val_idx = np.where(years == val_year)[0]
        if len(train_idx) and len(val_idx):
            splits.append((train_idx, val_idx))
    return splits


# --- Models ------------------------------------------------------------------------

@dataclass
class ModelSpec:
    """One model configuration to evaluate."""
    name: str
    kind: str                       # "persistence", "district_mean", "ridge", "gbm"
    features: list[str] = field(default_factory=list)
    log_target: bool = False


def _transform(y: pd.Series, log_target: bool) -> np.ndarray:
    return np.log1p(y.to_numpy()) if log_target else y.to_numpy()


def _inverse(pred: np.ndarray, log_target: bool) -> np.ndarray:
    out = np.expm1(pred) if log_target else pred
    return np.clip(out, 0, None)  # incidence can't be negative


def model_inputs(df: pd.DataFrame, spec: ModelSpec) -> pd.DataFrame:
    """Feature matrix for a model. With a log target, last year's incidence is log-transformed too.

    Why: if the target is log(1 + incidence) but the lag stays on the raw scale, a linear model has to fit a
    curved relationship with a straight line. On matching scales, "same as last year" is a straight line
    (coefficient ~1), which the model can learn and then adjust with climate.
    """
    X = df[spec.features].copy()
    if spec.log_target:
        for col in LAG_FEATURES:
            if col in X:
                X[col] = np.log1p(X[col])
    return X


def fit_predict(spec: ModelSpec, train: pd.DataFrame, test: pd.DataFrame) -> tuple[np.ndarray, object]:
    """Fit one model on `train` and predict `test` (original scale, cases per 1,000).

    Returns:
        (predictions, fitted model or None for baselines)
    """
    if spec.kind == "persistence":
        return test["incidence_per_1000_lag1"].to_numpy(), None

    if spec.kind == "district_mean":
        means = train.groupby("district")[TARGET].mean()
        return test["district"].map(means).to_numpy(), None

    X_train, X_test = model_inputs(train, spec), model_inputs(test, spec)
    y_train = _transform(train[TARGET], spec.log_target)

    if spec.kind == "ridge":
        pipeline = make_pipeline(StandardScaler(), Ridge())
        search = GridSearchCV(
            pipeline,
            {"ridge__alpha": RIDGE_ALPHAS},
            cv=inner_year_splits(train["year"]),
            scoring="neg_mean_absolute_error",
        )
        search.fit(X_train, y_train)
        model = search.best_estimator_
    elif spec.kind == "gbm":
        # Conservative, fixed settings: with a few hundred rows, tuning would mostly fit noise.
        model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200, random_state=0)
        model.fit(X_train, y_train)
    else:
        raise ValueError(f"Unknown model kind: {spec.kind}")

    return _inverse(model.predict(X_test), spec.log_target), model


# --- Rolling-origin evaluation --------------------------------------------------------

def rolling_origin(
    data: pd.DataFrame,
    specs: list[ModelSpec],
    first_test_year: int,
    last_test_year: int,
    importance_for: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Expanding-window evaluation of every model spec.

    Args:
        data: district-year rows with TARGET, lag and climate columns (no NaN in incidence lag).
        specs: models to evaluate.
        first_test_year, last_test_year: test years Y (train on year < Y each time).
        importance_for: model names for which to compute permutation importance on each test year.

    Returns:
        predictions: one row per (model, district, test year) with actual and predicted values
        coefficients: standardised ridge coefficients per (model, test year, feature)
        importances: permutation importance per (model, test year, feature), MAE increase in cases per 1,000
    """
    importance_for = importance_for or []
    pred_rows, coef_rows, imp_rows = [], [], []
    for year in range(first_test_year, last_test_year + 1):
        train = data[data["year"] < year]
        test = data[data["year"] == year]
        train, test = add_training_anomalies(train, test)
        for spec in specs:
            pred, model = fit_predict(spec, train, test)
            pred_rows.append(pd.DataFrame({
                "model": spec.name, "year": year, "district": test["district"].to_numpy(),
                "actual": test[TARGET].to_numpy(), "predicted": pred,
            }))
            if spec.kind == "ridge":
                ridge = model.named_steps["ridge"]
                for feature, coef in zip(spec.features, ridge.coef_):
                    coef_rows.append({"model": spec.name, "year": year, "feature": feature, "coef": coef,
                                      "alpha": ridge.alpha})
            if spec.name in importance_for:
                result = permutation_importance(
                    model, model_inputs(test, spec), test[TARGET].to_numpy(),
                    scoring=_mae_scorer(spec.log_target), n_repeats=20, random_state=0,
                )
                for feature, mean in zip(spec.features, result.importances_mean):
                    imp_rows.append({"model": spec.name, "year": year, "feature": feature, "mae_increase": mean})
    return pd.concat(pred_rows, ignore_index=True), pd.DataFrame(coef_rows), pd.DataFrame(imp_rows)


def _mae_scorer(log_target: bool):
    """Scorer for permutation importance: negative MAE in cases per 1,000 (original scale).

    The model may predict log(1 + incidence); we convert back before scoring so importances are in
    the units people care about.
    """
    def score(estimator, X, y) -> float:
        return -float(np.mean(np.abs(_inverse(estimator.predict(X), log_target) - y)))

    return score


# --- Metrics ------------------------------------------------------------------------

def top_k_overlap(group: pd.DataFrame, k: int = TOP_K) -> int:
    """Of the k highest-burden districts this year, how many did the model also rank in its top k?"""
    actual_top = set(group.nlargest(k, "actual")["district"])
    predicted_top = set(group.nlargest(k, "predicted")["district"])
    return len(actual_top & predicted_top)


def summarise(predictions: pd.DataFrame, baseline: str = "persistence", by: str | None = None) -> pd.DataFrame:
    """MAE, RMSE, skill vs the baseline, and mean top-k overlap, per model (and optionally per `by` group).

    skill = 1 - MAE_model / MAE_baseline (computed on the same rows). 0 = as good as the baseline,
    positive = better, negative = worse.
    """
    keys = ["model"] + ([by] if by else [])
    df = predictions.assign(abs_err=lambda d: (d["predicted"] - d["actual"]).abs(),
                            sq_err=lambda d: (d["predicted"] - d["actual"]) ** 2)
    metrics = df.groupby(keys).agg(MAE=("abs_err", "mean"), RMSE=("sq_err", lambda s: np.sqrt(s.mean())),
                                   n=("abs_err", "size"))
    overlap = (df.groupby(keys + ["year"]).apply(top_k_overlap, include_groups=False)
               .groupby(level=keys).mean().rename(f"top{TOP_K}_overlap"))
    metrics = metrics.join(overlap)

    base_mae = metrics.xs(baseline, level="model")["MAE"] if by else metrics.loc[baseline, "MAE"]
    if by:
        metrics["skill_vs_persistence"] = 1 - metrics["MAE"] / metrics.index.get_level_values(by).map(base_mae).to_numpy()
    else:
        metrics["skill_vs_persistence"] = 1 - metrics["MAE"] / base_mae
    return metrics.reset_index()
