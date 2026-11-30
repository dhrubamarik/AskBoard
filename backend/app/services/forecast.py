import logging

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

logger = logging.getLogger(__name__)

MIN_POINTS = 12
HORIZON = 3
Z = 1.96


def _infer_freq(index):
    if len(index) < 2:
        return "MS"
    deltas = pd.Series(index).diff().dropna()
    if deltas.empty:
        return "MS"
    median_days = deltas.dt.total_seconds().median() / 86400.0
    if median_days <= 2:
        return "D"
    if median_days <= 10:
        return "W"
    if median_days <= 45:
        return "MS"
    if median_days <= 120:
        return "QS"
    return "YS"


def _season_length(freq, count):
    if freq == "D" and count >= 14:
        return 7
    if freq == "W" and count >= 24:
        return 52
    if freq == "MS" and count >= 24:
        return 12
    if freq == "QS" and count >= 12:
        return 4
    return 0


def forecast_next_periods(dates, values, metric_label=None):
    if not dates or not values or len(dates) != len(values):
        return None
    if len(values) < MIN_POINTS:
        return None

    try:
        parsed = pd.to_datetime(pd.Series(dates), format="mixed")
    except Exception as exc:
        logger.warning("forecast date parse failed: %s", exc)
        return None

    frame = pd.DataFrame({
        "ds": parsed,
        "y": pd.to_numeric(pd.Series(values), errors="coerce"),
    }).dropna(subset=["y"]).sort_values("ds").reset_index(drop=True)

    if len(frame) < MIN_POINTS:
        return None

    freq = _infer_freq(pd.DatetimeIndex(frame["ds"]))
    season = _season_length(freq, len(frame))
    series = frame.set_index("ds")["y"]

    forecast_values = None
    residuals = None

    attempts = [
        {"trend": "add", "seasonal": "add" if season else None, "seasonal_periods": season or None},
        {"trend": "add", "seasonal": None, "seasonal_periods": None},
        {"trend": None, "seasonal": None, "seasonal_periods": None},
    ]

    for kwargs in attempts:
        try:
            fitted = ExponentialSmoothing(series, initialization_method="estimated", **kwargs).fit()
            forecast_values = fitted.forecast(HORIZON).to_numpy()
            residuals = fitted.resid
            break
        except Exception as exc:
            logger.debug("forecast attempt failed (%s): %s", kwargs, exc)
            continue

    if forecast_values is None:
        return None

    sigma = float(np.nanstd(residuals)) if residuals is not None and len(residuals) > 0 else 0.0
    if not np.isfinite(sigma) or sigma <= 0:
        sigma = float(np.nanstd(series)) * 0.05 if len(series) > 0 else 0.0
    if not np.isfinite(sigma):
        sigma = 0.0

    series_min = float(series.min())

    lower = [float(v - Z * sigma) for v in forecast_values]
    upper = [float(v + Z * sigma) for v in forecast_values]

    if series_min >= 0:
        lower = [max(0.0, value) for value in lower]

    last_date = series.index[-1]
    future_index = pd.date_range(start=last_date, periods=HORIZON + 1, freq=freq)[1:]

    label = f"{metric_label} forecast" if metric_label else "Forecast estimate"

    return {
        "dates": [d.isoformat() for d in future_index],
        "values": [float(v) for v in forecast_values],
        "lower": lower,
        "upper": upper,
        "last_actual_date": last_date.isoformat(),
        "last_actual_value": float(series.iloc[-1]),
        "label": label,
        "note": (
            f"Dotted line is a {HORIZON}-period estimate with an approximate band. "
            "Not a guarantee."
        ),
    }