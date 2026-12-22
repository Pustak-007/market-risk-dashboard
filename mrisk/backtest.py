"""Rolling out-of-sample VaR backtest and its statistical tests."""
import math

import numpy as np
import pandas as pd
from scipy.stats import chi2

from . import var

METHODS = {
    "historical": "Historical simulation",
    "parametric": "Parametric (normal)",
    "monte_carlo": "Monte Carlo (Student-t)",
    "ewma": "Parametric with EWMA volatility",
}


def rolling_var(returns: pd.DataFrame, mv, model: dict) -> pd.DataFrame:
    """VaR for each day t from the `window_days` returns ending at t-1, plus P&L on day t.

    r[t - window : t] excludes row t, so the forecast never sees the day it is tested on.
    """
    r = returns.values
    window, conf = model["window_days"], model["confidence"]
    shocks = var.mc_shocks(model["mc_paths_backtest"], r.shape[1], model["mc_t_dof"], model["seed"])
    rows = []
    for t in range(window, len(r)):
        past = r[t - window:t]
        cov = var.covariance(past)
        rows.append((
            r[t] @ mv,
            var.historical(past, mv, conf)[0],
            var.parametric(cov, mv, conf)[0],
            var.monte_carlo(cov, mv, shocks, conf)[0],
            var.parametric(var.ewma_covariance(past, model["ewma_lambda"]), mv, conf)[0],
        ))
    return pd.DataFrame(rows, index=returns.index[window:], columns=["pnl", *METHODS])


def _xlogy(x, y):
    return 0.0 if x == 0 else x * math.log(y)


def kupiec(n: int, x: int, p: float = 0.01):
    """Kupiec proportion-of-failures test. H0: the true exception rate is p."""
    rate = x / n
    ll0 = _xlogy(n - x, 1 - p) + _xlogy(x, p)
    ll1 = _xlogy(n - x, 1 - rate) + _xlogy(x, rate)
    lr = max(0.0, -2 * (ll0 - ll1))
    return lr, float(chi2.sf(lr, 1))


def christoffersen(hits):
    """Independence test. H0: an exception today does not make one tomorrow more likely."""
    h = np.asarray(hits, int)
    a, b = h[:-1], h[1:]
    n00, n01 = int(((a == 0) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
    n10, n11 = int(((a == 1) & (b == 0)).sum()), int(((a == 1) & (b == 1)).sum())
    p01 = n01 / (n00 + n01) if n00 + n01 else 0.0
    p11 = n11 / (n10 + n11) if n10 + n11 else 0.0
    p = (n01 + n11) / len(a)
    ll0 = _xlogy(n00 + n10, 1 - p) + _xlogy(n01 + n11, p)
    ll1 = _xlogy(n00, 1 - p01) + _xlogy(n01, p01) + _xlogy(n10, 1 - p11) + _xlogy(n11, p11)
    lr = max(0.0, -2 * (ll0 - ll1))
    return lr, float(chi2.sf(lr, 1)), n11


def traffic_light(exceptions_250d: int) -> str:
    """Basel zones for 250 days of 99% VaR: green 0-4, yellow 5-9, red 10 or more."""
    return "green" if exceptions_250d <= 4 else "yellow" if exceptions_250d <= 9 else "red"


def summarise(bt: pd.DataFrame, confidence=0.99) -> dict:
    out = {}
    for m, label in METHODS.items():
        hits = bt["pnl"] < -bt[m]
        n, x = len(bt), int(hits.sum())
        lr, p = kupiec(n, x, 1 - confidence)
        ilr, ip, repeats = christoffersen(hits)
        last250 = int(hits.iloc[-250:].sum())
        rolling = hits.astype(int).rolling(250).sum().dropna()
        zones = rolling.map(lambda v: traffic_light(int(v)))
        excess = (-bt["pnl"] - bt[m])[hits]
        out[m] = {
            "label": label, "days": n, "expected": n * (1 - confidence), "exceptions": x,
            "rate": x / n, "kupiec_lr": lr, "kupiec_p": p, "kupiec_reject_5pct": p < 0.05,
            "independence_lr": ilr, "independence_p": ip, "back_to_back": repeats,
            "last_250_exceptions": last250, "traffic_light": traffic_light(last250),
            "worst_250_exceptions": int(rolling.max()),
            "worst_250_end": str(rolling.idxmax().date()),
            "zone_share": {z: float((zones == z).mean()) for z in ("green", "yellow", "red")},
            "avg_excess_loss": float(excess.mean()) if x else 0.0,
            "max_excess_loss": float(excess.max()) if x else 0.0,
            "average_var": float(bt[m].mean()),
            "by_year": {str(y): int(v) for y, v in hits.groupby(bt.index.year).sum().items()},
        }
    return out
