import numpy as np
import pandas as pd
import pytest

from mrisk import backtest as b

MODEL = {"window_days": 100, "confidence": 0.99, "ewma_lambda": 0.94, "mc_paths_backtest": 2000, "mc_t_dof": 5, "seed": 1}


def frame(n=130, seed=0):
    values = np.random.default_rng(seed).normal(0, 0.01, (n, 2))
    return pd.DataFrame(values, index=pd.bdate_range("2020-01-01", periods=n))


def test_kupiec_by_hand():
    # 250 days, 5 exceptions, p = 1%:
    # LR = -2 * [245 ln(0.99) + 5 ln(0.01) - 245 ln(0.98) - 5 ln(0.02)] = 1.9568
    lr, p = b.kupiec(250, 5)
    assert lr == pytest.approx(1.9568, abs=1e-4)
    assert p == pytest.approx(0.1619, abs=1e-4)


def test_kupiec_edges():
    assert b.kupiec(1000, 10)[0] == pytest.approx(0, abs=1e-9)  # exactly as expected
    assert b.kupiec(250, 0)[0] == pytest.approx(-500 * np.log(0.99))  # zero exceptions still works
    assert b.kupiec(250, 10)[1] < 0.05


def test_christoffersen_detects_clusters():
    spread, clustered = np.zeros(1000, int), np.zeros(1000, int)
    spread[50::100] = 1
    clustered[500:510] = 1
    assert b.christoffersen(spread)[1] > 0.05
    assert b.christoffersen(clustered)[1] < 0.001
    assert b.christoffersen(clustered)[2] == 9


@pytest.mark.parametrize("x,zone", [(0, "green"), (4, "green"), (5, "yellow"), (9, "yellow"), (10, "red")])
def test_traffic_light_boundaries(x, zone):
    assert b.traffic_light(x) == zone


def test_no_look_ahead():
    """Changing day t and everything after it must not change the VaR forecast for day t."""
    r, mv = frame(), np.array([100.0, 50.0])
    before = b.rolling_var(r, mv, MODEL)
    changed = r.copy()
    changed.iloc[110:] = -0.5
    after = b.rolling_var(changed, mv, MODEL)
    day = r.index[110]
    pd.testing.assert_frame_equal(before.loc[:day, list(b.METHODS)], after.loc[:day, list(b.METHODS)])
    assert after.loc[day, "pnl"] == pytest.approx(-75)
    assert after.loc[r.index[111], "historical"] > before.loc[r.index[111], "historical"]


def test_summary_counts_exceptions():
    bt = pd.DataFrame({"pnl": [0.0] * 300, **{m: [10.0] * 300 for m in b.METHODS}},
                      index=pd.bdate_range("2020-01-01", periods=300))
    bt.iloc[[5, 299], 0] = -11, -30
    bt.iloc[100, 0] = -10  # equal to VaR is not an exception
    s = b.summarise(bt)["historical"]
    assert (s["exceptions"], s["last_250_exceptions"], s["max_excess_loss"]) == (2, 1, 20)
