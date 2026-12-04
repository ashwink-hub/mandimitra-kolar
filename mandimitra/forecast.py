import math
from datetime import timedelta


def _q(v, q):
    v = sorted(v)
    i = (len(v) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def _season_window(d, ref_date, window_days=45):
    """True if calendar day of `d` falls within +-window_days of `ref_date`."""
    diff = abs((d.replace(year=2000) - ref_date.replace(year=2000)).days)
    return min(diff, 366 - diff) <= window_days


def _find_target_price(series, target_date, tolerance_days=1):
    """Matches exact date first, then allows +1 day when mandis are closed on Sundays/holidays."""
    if target_date in series:
        return series[target_date]
    for offset in range(1, tolerance_days + 1):
        alt = target_date + timedelta(days=offset)
        if alt in series:
            return series[alt]
    return None


def forecast(series, horizon, today=None):
    """series {date: modal price} -> (low, mid, high, confidence, thin).
    Empirical 10/50/90 percentiles of past horizon-day price ratios.
    Confidence accounts for sample volume, data recency, and historical volatility."""
    last = max(series)
    p = series[last]
    ref = today or last
    stale = max(0, (ref - last).days)

    all_ratios = []
    seasonal_ratios = []
    for d, price in series.items():
        if price <= 0:
            continue
        nxt_price = _find_target_price(series, d + timedelta(days=horizon), tolerance_days=1)
        if nxt_price is not None and nxt_price > 0:
            r = nxt_price / price
            all_ratios.append(r)
            if _season_window(d, ref):
                seasonal_ratios.append(r)

    ratios = seasonal_ratios if len(seasonal_ratios) >= 25 else all_ratios

    if len(ratios) < 30:
        spread = min(0.30, 0.12 * math.sqrt(max(1, horizon) / 3.0))
        spread = max(0.15, spread)
        return p * (1 - spread), p, p * (1 + spread), "not very sure", True

    lo, mid, hi = _q(ratios, 0.10), _q(ratios, 0.50), _q(ratios, 0.90)
    lo, hi = min(lo, 0.97), max(hi, 1.03)
    band_width = (hi - lo) / max(mid, 1e-6)

    if stale > 14 or band_width > 0.45:
        conf = "not very sure"
    elif len(ratios) >= 90 and stale <= 3 and band_width <= 0.25:
        conf = "fairly sure"
    else:
        conf = "somewhat sure"

    return p * lo, p * mid, p * hi, conf, False


def _error_metrics(preds, actuals):
    n = len(actuals)
    if n == 0:
        return {"mae": None, "rmse": None, "mape_pct": None, "bias": None}
    errs = [p - a for p, a in zip(preds, actuals)]
    mae = sum(abs(e) for e in errs) / n
    rmse = math.sqrt(sum(e * e for e in errs) / n)
    bias = sum(errs) / n
    # Guard MAPE against zero or near-zero prices (< Rs 10/q) where percentage error explodes
    valid_pct = [abs(p - a) / a for p, a in zip(preds, actuals) if a >= 10.0]
    mape = round((sum(valid_pct) / len(valid_pct)) * 100, 2) if valid_pct else None
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape_pct": mape,
        "bias": round(bias, 2),
    }


def evaluate_backtest(series, horizon=3, sample_days=60):
    """Strict chronological walk-forward validation comparing MandiMitra against
    naive persistence (last observed price) and 7-observation moving-average baselines."""
    dates = sorted(series)
    if len(dates) < 40:
        return {
            "horizon_days": horizon,
            "tested": 0,
            "hits": 0,
            "hit_rate_pct": None,
            "model": _error_metrics([], []),
            "baselines": {
                "last_observed": _error_metrics([], []),
                "moving_avg_7": _error_metrics([], []),
            },
            "mape_note": "MAPE excluded when observed price < Rs 10/q to prevent division distortion.",
        }

    model_preds, naive_preds, ma7_preds, actuals = [], [], [], []
    hits = 0

    eval_dates = dates[max(30, len(dates) - sample_days - horizon) : -1]
    for d in eval_dates:
        actual = _find_target_price(series, d + timedelta(days=horizon), tolerance_days=1)
        if actual is None:
            continue
        hist = {k: v for k, v in series.items() if k <= d}
        if len(hist) < 30:
            continue

        lo, mid, hi, _, _ = forecast(hist, horizon, today=d)
        recent_vals = [hist[k] for k in sorted(hist)[-7:]]

        model_preds.append(mid)
        naive_preds.append(hist[d])
        ma7_preds.append(sum(recent_vals) / len(recent_vals))
        actuals.append(actual)
        if lo <= actual <= hi:
            hits += 1

    tested = len(actuals)
    return {
        "horizon_days": horizon,
        "tested": tested,
        "hits": hits,
        "hit_rate_pct": round(hits / tested * 100, 1) if tested else None,
        "model": _error_metrics(model_preds, actuals),
        "baselines": {
            "last_observed": _error_metrics(naive_preds, actuals),
            "moving_avg_7": _error_metrics(ma7_preds, actuals),
        },
        "mape_note": "MAPE excluded when observed price < Rs 10/q to prevent division distortion.",
    }


def backtest_honesty(series, horizon=3, sample_days=30):
    """Backwards-compatible walk-forward summary with full baseline metrics attached."""
    return evaluate_backtest(series, horizon=horizon, sample_days=sample_days)