import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MIN_POINTS = 12
WINDOW = 5
MAD_SCALE = 1.4826
THRESHOLD_MADS = 3.0
MAX_CARDS = 5


def _robust_scale(deviations):
    values = [d for d in deviations if d is not None and np.isfinite(d)]
    if not values:
        return 0.0
    median = float(np.median(values))
    mad = float(np.median([abs(v - median) for v in values]))
    scaled = mad * MAD_SCALE
    if scaled > 0:
        return scaled
    mean_abs = float(np.mean([abs(v - median) for v in values]))
    return mean_abs


def detect_anomalies(dates, values):
    if not dates or not values or len(dates) != len(values):
        return []
    if len(values) < MIN_POINTS:
        return []

    try:
        parsed = pd.to_datetime(pd.Series(dates), format="mixed")
    except Exception as exc:
        logger.warning("anomaly date parse failed: %s", exc)
        return []

    frame = pd.DataFrame({
        "date": parsed,
        "value": pd.to_numeric(pd.Series(values), errors="coerce"),
    }).dropna(subset=["value"]).sort_values("date").reset_index(drop=True)

    if len(frame) < MIN_POINTS:
        return []

    window = min(WINDOW, len(frame))
    if window % 2 == 0:
        window = max(3, window - 1)

    baseline = frame["value"].rolling(window=window, center=True, min_periods=1).median()
    deviations = (frame["value"] - baseline).abs().tolist()

    scale = _robust_scale(deviations)
    if scale <= 0:
        span = float(frame["value"].max() - frame["value"].min())
        scale = span * 0.1 if span > 0 else 0.0

    if scale <= 0:
        return []

    limit = THRESHOLD_MADS * scale

    cards = []
    for index in range(len(frame)):
        value = float(frame["value"].iloc[index])
        median = float(baseline.iloc[index])
        deviation = abs(value - median)

        if deviation <= limit:
            continue

        cards.append({
            "period": frame["date"].iloc[index].isoformat(),
            "actual": value,
            "expected": round(median, 2),
            "delta": round(value - median, 2),
            "score": round(deviation / scale, 2),
            "direction": "spike" if value > median else "drop",
        })

    cards.sort(key=lambda card: abs(card["delta"]), reverse=True)
    return cards[:MAX_CARDS]