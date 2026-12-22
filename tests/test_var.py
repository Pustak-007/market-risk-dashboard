"""Hand-checked cases. Each expected number can be worked out on paper."""
import math

import numpy as np
import pytest

from mrisk import var

Z99 = 2.3263478740408408


def test_tail_count():
    assert var.tail_count(500, 0.99) == 5
    assert var.tail_count(100, 0.99) == 1
    assert var.tail_count(250, 0.99) == 3  # 2.5 rounds up
    assert var.tail_count(10, 0.99) == 1


def test_historical_var_and_es_by_hand():
    # 200 days: losses of 100, 60 and 197 flat days. 1% of 200 = 2 days in the tail.
    # VaR = 2nd worst loss = 60. ES = (100 + 60) / 2 = 80.
    pnl = np.zeros(200)
    pnl[[10, 50]] = -100, -60
    pnl[90] = 40
    assert var.empirical_var_es(pnl) == (60, 80)


def test_historical_uses_position_values():
    r = np.zeros((100, 2))
    r[3] = [-0.10, 0.02]  # 1,000 * -10% + 500 * 2% = -90
    assert var.historical(r, np.array([1000.0, 500.0]))[0] == pytest.approx(90)


def test_parametric_by_hand():
    # Vols 1% and 2%, correlation 0.5, $100 each: variance = 1 + 4 + 2*0.5*1*2 = 7
    cov = np.array([[1e-4, 1e-4], [1e-4, 4e-4]])
    v, es = var.parametric(cov, np.array([100.0, 100.0]))
    assert v == pytest.approx(Z99 * math.sqrt(7))
    assert es == pytest.approx(2.665214 * math.sqrt(7), rel=1e-6)  # pdf(z)/0.01 = 2.6652


def test_perfect_hedge_has_zero_var():
    cov = np.full((2, 2), 1e-4)
    assert var.parametric(cov, np.array([100.0, -100.0]))[0] == pytest.approx(0)


def test_covariance_has_zero_mean_assumption():
    r = np.array([[0.01], [0.03]])
    assert var.covariance(r)[0, 0] == pytest.approx((0.0001 + 0.0009) / 2)


def test_ewma_by_hand():
    # lambda 0.5 on two days: weights 1/3 (old) and 2/3 (new)
    r = np.array([[0.03], [0.00]])
    assert var.ewma_covariance(r, 0.5)[0, 0] == pytest.approx(0.0009 / 3)


def test_monte_carlo_matches_known_answers():
    cov, mv = np.array([[1e-4, 1e-4], [1e-4, 4e-4]]), np.array([100.0, 100.0])
    normal = var.monte_carlo(cov, mv, var.mc_shocks(400_000, 2, None, 1))[0]
    assert normal == pytest.approx(Z99 * math.sqrt(7), rel=0.01)
    # Student-t with 5 dof: 99% quantile 3.36493, rescaled to unit variance by sqrt(3/5)
    student = var.monte_carlo(cov, mv, var.mc_shocks(400_000, 2, 5, 1))[0]
    assert student == pytest.approx(3.36493 * math.sqrt(3 / 5) * math.sqrt(7), rel=0.015)


def test_monte_carlo_is_reproducible():
    assert np.array_equal(var.mc_shocks(10, 2, 5, 7), var.mc_shocks(10, 2, 5, 7))


def test_component_var_by_hand_and_sums_to_total():
    # Same case: cov @ mv = [0.02, 0.05]; shares = 2/7 and 5/7 of the total
    cov, mv = np.array([[1e-4, 1e-4], [1e-4, 4e-4]]), np.array([100.0, 100.0])
    parts, total = var.component_var(cov, mv), var.parametric(cov, mv)[0]
    assert parts / total == pytest.approx([2 / 7, 5 / 7])
    assert parts.sum() == pytest.approx(total)


def test_component_es_sums_to_es():
    r = np.random.default_rng(0).normal(0, 0.01, (500, 3))
    mv = np.array([100.0, -50.0, 70.0])
    assert var.component_es_historical(r, mv).sum() == pytest.approx(var.historical(r, mv)[1])
