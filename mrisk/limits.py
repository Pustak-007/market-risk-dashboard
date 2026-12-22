"""Compare risk measures with configured limits and write the limit log."""
import csv
import datetime as dt
from pathlib import Path


def status(value: float, limit: float, warning_at: float = 0.9) -> str:
    """OK below 90% of the limit, WARNING from 90% up to the limit, BREACH above it."""
    if value > limit:
        return "BREACH"
    return "WARNING" if value >= warning_at * limit else "OK"


def exposures(positions, nav) -> dict:
    mv = [p["mv_usd"] for p in positions]
    return {
        "gross_exposure": sum(abs(v) for v in mv) / nav * 100,
        "net_exposure": abs(sum(mv)) / nav * 100,
        "single_position": max(abs(v) for v in mv) / nav * 100,
        "equity_exposure": abs(sum(p["mv_usd"] for p in positions if p["asset_class"] == "Equity")) / nav * 100,
    }


def check(measures: dict, config: dict) -> list:
    rows = []
    for key, rule in config["limits"].items():
        value, limit = measures[key], rule["limit_pct_nav"]
        rows.append({"id": key, "label": rule["label"], "value_pct_nav": value, "limit_pct_nav": limit,
                     "utilisation": value / limit, "status": status(value, limit, config["warning_at"])})
    return rows


def append_log(path: Path, as_of: str, rows: list) -> None:
    """Append one line per limit. The log is never rewritten."""
    new = not path.exists()
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_utc", "as_of", "limit", "value_pct_nav", "limit_pct_nav", "utilisation", "status"])
        for r in rows:
            w.writerow([now, as_of, r["id"], f"{r['value_pct_nav']:.4f}", r["limit_pct_nav"],
                        f"{r['utilisation']:.4f}", r["status"]])


def status_changes(series, limit: float, warning_at: float) -> list:
    """Every date on which a limit's status changed when the limit is replayed over history."""
    out, last = [], None
    for date, value in series.items():
        s = status(value, limit, warning_at)
        if s != last:
            out.append({"date": str(date.date()), "value_pct_nav": float(value), "from": last or "-", "to": s})
            last = s
    return out
