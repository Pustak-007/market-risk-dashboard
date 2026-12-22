import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from mrisk import data, limits, stress
from mrisk.pricing import modified_duration, par_bond_return


def test_bond_unchanged_yield_earns_only_carry():
    assert par_bond_return(0.05, 0.05, 10) == pytest.approx(0)
    assert par_bond_return(0.05, 0.05, 10, days=365) == pytest.approx(1.025 ** 2 - 1)


def test_bond_reprice_by_hand():
    # 1-year 4% semi-annual par bond, yield to 6%: 2/1.03 + 102/1.03^2 = 98.0865
    assert par_bond_return(0.04, 0.06, 1) == pytest.approx(0.980865 - 1, abs=1e-6)


def test_bond_zero_yield_and_convexity():
    assert par_bond_return(0.02, 0.0, 10) == pytest.approx(0.20)  # ten years of 2% coupons
    assert par_bond_return(0.05, 0.04, 10) > -par_bond_return(0.05, 0.06, 10)  # gains exceed losses


def test_duration_of_par_bond():
    # Closed form for a par bond: (1 - (1+y/2)^-2T) / y
    assert modified_duration(0.05, 10) == pytest.approx((1 - 1.025 ** -20) / 0.05, rel=1e-5)


def test_french_parser_skips_text_and_missing():
    text = "header\n,Mkt-RF,SMB,HML,RF\n20240102, 1.00,0,0, 0.02\n20240103,-99.99,0,0,0.02\n 202401, 5,0,0,0\nCopyright"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("f.csv", text)
    s = data.parse_french(buffer.getvalue())
    assert len(s) == 1 and s.iloc[0] == pytest.approx(0.0102)


def levels(n=4):
    index = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])[:n]
    f = pd.DataFrame(100.0, index=index, columns=["US_EQ", "JP_EQ", "APXJ_EQ", "EU_EQ", "BRENT", "EUR", "JPY"])
    f[["UST2", "UST10", "BAA"]] = 0.05
    return f


def test_gap_is_compounded_not_filled():
    lv = levels()
    lv["US_EQ"] = [100, 110, 121, 121]
    lv.loc["2024-01-02", "BRENT"] = np.nan  # one series missing: the whole date is dropped
    r = data.levels_to_returns(lv)
    assert list(r.index.day) == [3, 4]
    assert r["US_EQ"].iloc[0] == pytest.approx(0.21)  # both days' moves are kept


def test_jpy_quote_is_inverted():
    lv = levels(2)
    lv["JPY"] = [100, 125]  # more yen per dollar = weaker yen
    assert data.levels_to_returns(lv)["JPY"].iloc[0] == pytest.approx(-0.20)


POSITIONS = [{"id": "US_EQ", "mv_usd": 1000, "asset_class": "Equity"}, {"id": "BAA", "mv_usd": 500, "asset_class": "Credit"},
             {"id": "EUR", "mv_usd": -200, "asset_class": "FX"}]
YIELDS = {"UST2": 0.04, "UST10": 0.04, "BAA": 0.06}


def test_custom_stress_by_hand():
    out = stress.custom(POSITIONS, YIELDS, equity_pct=-10, usd_pct=25)
    assert out["by_position"] == pytest.approx([-100, 0, 40])  # EUR worth 1/1.25 = -20%, short gains 40
    assert out["pnl"] == pytest.approx(-60)


def test_corporate_bond_takes_rates_plus_credit():
    both = stress.custom(POSITIONS, YIELDS, rates_bp=50, credit_bp=50)["pnl"]
    assert both == pytest.approx(stress.custom(POSITIONS, YIELDS, rates_bp=100)["pnl"]) and both < 0


def test_replay_compounds_and_excludes_start_day():
    r = pd.DataFrame({"A": [-0.5, 0.10, 0.10]}, index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]))
    out = stress.replay(r, np.array([100.0]), "2024-01-01", "2024-01-03")
    assert out["pnl"] == pytest.approx(21) and out["days"] == 2


def test_limit_status_boundaries():
    assert limits.status(89.9, 100) == "OK"
    assert limits.status(90, 100) == "WARNING"
    assert limits.status(100, 100) == "WARNING"
    assert limits.status(100.1, 100) == "BREACH"


def test_exposures_gross_and_net():
    e = limits.exposures(POSITIONS, 1000)
    assert e["gross_exposure"] == pytest.approx(170) and e["net_exposure"] == pytest.approx(130)
    assert e["single_position"] == pytest.approx(100) and e["equity_exposure"] == pytest.approx(100)


def test_log_is_append_only(tmp_path):
    row = [{"id": "x", "value_pct_nav": 1, "limit_pct_nav": 2, "utilisation": 0.5, "status": "OK"}]
    for _ in range(2):
        limits.append_log(tmp_path / "log.csv", "2024-01-01", row)
    assert len((tmp_path / "log.csv").read_text().splitlines()) == 3


def test_status_changes():
    s = pd.Series([1.0, 1.0, 2.0, 0.5], index=pd.bdate_range("2024-01-01", periods=4))
    assert [c["to"] for c in limits.status_changes(s, 1.5, 0.9)] == ["OK", "BREACH", "OK"]
