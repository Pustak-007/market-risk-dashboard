"""Run the whole calculation once and export one JSON snapshot used by the API and front end."""
import json

import numpy as np

from . import backtest, limits, stress, var
from .config import RESULTS_DIR, ROOT, load
from .data import load_dataset
from .pricing import modified_duration

SNAPSHOT = RESULTS_DIR / "snapshot.json"


def sensitivity(returns, mv, model) -> dict:
    """How much the headline VaR depends on choices we made."""
    r, conf = returns.values, model["confidence"]
    cov = var.covariance(r[-model["window_days"]:])
    n, seed = model["mc_paths"], model["seed"]
    mc = {str(d or "normal"): var.monte_carlo(cov, mv, var.mc_shocks(n, len(mv), d, seed), conf)[0]
          for d in (None, 10, 5, 3)}
    seeds = [var.monte_carlo(cov, mv, var.mc_shocks(n, len(mv), model["mc_t_dof"], seed + i), conf)[0]
             for i in range(1, 11)]
    # Asian markets close before New York, so same-day correlation is understated. Two-day
    # returns overlap more; VaR from them scaled by sqrt(1/2) shows the size of the effect.
    w = r[-model["window_days"]:]
    two_day = (w[1:] + w[:-1]) @ mv
    return {
        "historical_by_window": {str(d): var.historical(r[-d:], mv, conf)[0] for d in (250, 500, 1000, len(r))},
        "historical_by_confidence": {str(c): var.historical(w, mv, c)[0] for c in (0.95, 0.975, 0.99)},
        "monte_carlo_by_dof": mc,
        "monte_carlo_seed_std": float(np.std(seeds, ddof=1)),
        "parametric_two_day_scaled": float(var.norm.ppf(conf) * np.sqrt(np.mean(two_day ** 2) / 2)),
    }


def run() -> dict:
    model, book, limit_cfg = load("model"), load("portfolio"), load("limits")
    returns, yields, quality, multi_day = load_dataset()
    positions, nav = book["positions"], book["nav_usd"]
    mv = np.array([p["mv_usd"] for p in positions], float)
    conf, window = model["confidence"], model["window_days"]
    recent = returns.values[-window:]
    cov = var.covariance(recent)
    shocks = var.mc_shocks(model["mc_paths"], len(mv), model["mc_t_dof"], model["seed"])

    results = {
        "historical": var.historical(recent, mv, conf),
        "parametric": var.parametric(cov, mv, conf),
        "monte_carlo": var.monte_carlo(cov, mv, shocks, conf),
        "ewma": var.parametric(var.ewma_covariance(recent, model["ewma_lambda"]), mv, conf),
    }
    cvar = var.component_var(cov, mv, conf)
    ces = var.component_es_historical(recent, mv, conf)
    alone = [var.historical(recent[:, [i]], mv[[i]], conf)[0] for i in range(len(mv))]

    bt = backtest.rolling_var(returns, mv, model)
    summary = backtest.summarise(bt, conf)
    for m in backtest.METHODS:  # exceptions that fall on a return covering a dropped day
        hit_dates = bt.index[bt["pnl"] < -bt[m]]
        summary[m]["exceptions_on_multi_day_returns"] = len(hit_dates.intersection(multi_day))
    replays = {k: {**w, **stress.replay(returns, mv, w["start"], w["end"])}
               for k, w in model["stress_windows"].items()}
    shocks_out = {}
    for k, s in model["custom_shocks"].items():
        params = {a: b for a, b in s.items() if a != "label"}
        shocks_out[k] = {"label": s["label"], "shocks": params, **stress.custom(positions, yields, **params)}

    measures = limits.exposures(positions, nav)
    measures["var_99_1d"] = results["historical"][0] / nav * 100
    measures["es_99_1d"] = results["historical"][1] / nav * 100
    measures["stress_loss"] = max(0.0, -min(s["pnl"] for s in replays.values())) / nav * 100
    var_limit = limit_cfg["limits"]["var_99_1d"]["limit_pct_nav"]

    pnl = returns @ mv
    durations = {k: modified_duration(yields[k], m) for k, m in (("UST2", 2), ("UST10", 10), ("BAA", 20))}
    return {
        "as_of": quality["last_return"],
        "data": {"kind": "real", **quality, "yields": yields},
        "model": model,
        "portfolio": {
            "name": book["name"], "note": book["note"], "nav_usd": nav,
            "positions": [{**p, "weight": p["mv_usd"] / nav,
                           "annual_vol": float(recent[:, i].std(ddof=1) * np.sqrt(252)),
                           "duration": durations.get(p["id"]),
                           "standalone_var": float(alone[i]), "component_var": float(cvar[i]),
                           "component_es": float(ces[i])} for i, p in enumerate(positions)],
        },
        "var": {m: {"label": backtest.METHODS[m], "var": float(v), "es": float(e)} for m, (v, e) in results.items()},
        "sum_standalone_var": float(np.sum(alone)),
        "sensitivity": sensitivity(returns, mv, model),
        "backtest": {
            "first": str(bt.index[0].date()), "last": str(bt.index[-1].date()),
            "summary": summary,
            "series": {"date": [str(d.date()) for d in bt.index],
                       **{c: [round(float(v)) for v in bt[c]] for c in bt.columns}},
        },
        "stress": {"replays": replays, "custom": shocks_out},
        "limits": {"warning_at": limit_cfg["warning_at"], "checks": limits.check(measures, limit_cfg),
                   "var_history": limits.status_changes(bt["historical"] / nav * 100, var_limit, limit_cfg["warning_at"])},
        "pnl_stats": {"annual_vol": float(pnl.std(ddof=1) * np.sqrt(252)), "skew": float(pnl.skew()),
                      "excess_kurtosis": float(pnl.kurt()), "worst_day": float(pnl.min()),
                      "worst_day_date": str(pnl.idxmin().date()), "best_day": float(pnl.max()),
                      "best_day_date": str(pnl.idxmax().date())},
    }


def export(result: dict) -> None:
    """Write JSON for the API plus a .js copy so index.html works from a double-click."""
    RESULTS_DIR.mkdir(exist_ok=True)
    text = json.dumps(result, separators=(",", ":"), allow_nan=False)
    SNAPSHOT.write_text(text, encoding="utf-8")
    (ROOT / "frontend" / "snapshot.js").write_text(f"window.RISK_SNAPSHOT={text};\n", encoding="utf-8")


def load_snapshot() -> dict:
    if not SNAPSHOT.exists():
        raise FileNotFoundError("No results yet. Run: python -m mrisk report")
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))
