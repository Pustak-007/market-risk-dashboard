"""FastAPI service. It serves the last calculated snapshot; only custom stress is computed live.

Start it with:  python -m mrisk serve      Interactive docs: http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import stress
from .config import ROOT
from .pipeline import load_snapshot

app = FastAPI(title="Market Risk Dashboard API", version="1.0.0",
              description="Hypothetical portfolio, real market data. Money is in USD; VaR and ES are positive losses.")


class Shock(BaseModel):
    """Bounds stop nonsense inputs such as an equity fall of more than 100%."""
    model_config = ConfigDict(extra="forbid")
    equity_pct: float = Field(0, ge=-100, le=100)
    rates_bp: float = Field(0, ge=-400, le=1000)
    credit_bp: float = Field(0, ge=-200, le=2000)
    oil_pct: float = Field(0, ge=-100, le=300)
    usd_pct: float = Field(0, ge=-50, le=100)


def snapshot() -> dict:
    try:
        return load_snapshot()
    except FileNotFoundError as error:
        raise HTTPException(503, str(error)) from error


@app.get("/api/health")
def health():
    s = snapshot()
    return {"status": "ok", "as_of": s["as_of"], "data": s["data"]["kind"]}


@app.get("/api/snapshot")
def everything():
    return snapshot()


@app.get("/api/portfolio")
def portfolio():
    s = snapshot()
    return {"as_of": s["as_of"], **s["portfolio"], "pnl_stats": s["pnl_stats"]}


@app.get("/api/var")
def value_at_risk():
    s = snapshot()
    contributions = [{k: p[k] for k in ("id", "name", "standalone_var", "component_var", "component_es")}
                     for p in s["portfolio"]["positions"]]
    return {"as_of": s["as_of"], "confidence": s["model"]["confidence"], "horizon_days": 1,
            "methods": s["var"], "contributions": contributions, "sensitivity": s["sensitivity"]}


@app.get("/api/backtest")
def backtest(method: str = "historical", last: int = 250):
    s = snapshot()["backtest"]
    if method not in s["summary"]:
        raise HTTPException(404, f"Unknown method. Choose from: {', '.join(s['summary'])}")
    if last < 1:
        raise HTTPException(422, "last must be at least 1")
    series = s["series"]
    return {"method": method, "summary": s["summary"][method],
            "series": [{"date": d, "pnl": p, "var": v} for d, p, v in
                       zip(series["date"][-last:], series["pnl"][-last:], series[method][-last:])]}


@app.get("/api/stress")
def stress_results():
    return snapshot()["stress"]


@app.post("/api/stress/custom")
def custom_stress(shock: Shock):
    s = snapshot()
    positions = s["portfolio"]["positions"]
    result = stress.custom(positions, s["data"]["yields"], **shock.model_dump())
    return {"shocks": shock.model_dump(), "pnl": result["pnl"], "pct_nav": result["pnl"] / s["portfolio"]["nav_usd"] * 100,
            "by_position": dict(zip([p["id"] for p in positions], result["by_position"]))}


@app.get("/api/limits")
def limits():
    return snapshot()["limits"]


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
