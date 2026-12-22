"""API behaviour and internal consistency of the committed results."""
import pytest
from fastapi.testclient import TestClient

from mrisk.api import app
from mrisk.pipeline import load_snapshot
from mrisk.report import render

client = TestClient(app)


@pytest.mark.parametrize("path", ["health", "snapshot", "portfolio", "var", "backtest", "stress", "limits"])
def test_endpoints_respond(path):
    assert client.get(f"/api/{path}").status_code == 200


def test_backtest_parameters():
    assert len(client.get("/api/backtest?method=ewma&last=10").json()["series"]) == 10
    assert client.get("/api/backtest?method=magic").status_code == 404
    assert client.get("/api/backtest?last=0").status_code == 422


def test_custom_stress_matches_snapshot():
    for scenario in load_snapshot()["stress"]["custom"].values():
        body = client.post("/api/stress/custom", json=scenario["shocks"]).json()
        assert body["pnl"] == pytest.approx(scenario["pnl"])


def test_custom_stress_rejects_bad_input():
    assert client.post("/api/stress/custom", json={"equity_pct": -150}).status_code == 422
    assert client.post("/api/stress/custom", json={"typo": 1}).status_code == 422


def test_snapshot_is_consistent():
    s = load_snapshot()
    positions, series = s["portfolio"]["positions"], s["backtest"]["series"]
    assert sum(p["component_var"] for p in positions) == pytest.approx(s["var"]["parametric"]["var"])
    assert sum(p["component_es"] for p in positions) == pytest.approx(s["var"]["historical"]["es"])
    for m, b in s["backtest"]["summary"].items():
        assert b["exceptions"] == sum(p < -v for p, v in zip(series["pnl"], series[m])) == sum(b["by_year"].values())
    for r in s["stress"]["replays"].values():
        assert sum(r["by_position"]) == pytest.approx(r["pnl"])


def test_report_and_dashboard_render():
    html = render(load_snapshot())
    assert "Hypothetical portfolio" in html and "BREACH" in html
    assert client.get("/").status_code == 200
