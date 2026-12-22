"""VaR, expected shortfall and risk contributions.

Sign convention: P&L is negative for a loss, VaR and ES are reported as POSITIVE losses.
`mv` is the vector of dollar position values, `r` a (days x positions) matrix of returns.
"""
import math

import numpy as np
from scipy.stats import norm


def tail_count(n: int, confidence: float) -> int:
    """How many observations are in the tail: 500 days at 99% -> 5 (never less than 1)."""
    return max(1, math.ceil(round(n * (1 - confidence), 9)))


def empirical_var_es(pnl, confidence=0.99):
    """VaR = the k-th worst loss, ES = the average of the k worst losses."""
    pnl = np.sort(np.asarray(pnl, float))
    k = tail_count(len(pnl), confidence)
    return -pnl[k - 1], -pnl[:k].mean()


def historical(r, mv, confidence=0.99):
    return empirical_var_es(np.asarray(r) @ mv, confidence)


def covariance(r):
    """Equal-weighted covariance with the daily mean set to zero (it is tiny and noisy)."""
    r = np.asarray(r, float)
    return r.T @ r / len(r)


def ewma_covariance(r, lam=0.94):
    """Exponentially weighted covariance: recent days count more (RiskMetrics)."""
    r = np.asarray(r, float)
    w = lam ** np.arange(len(r) - 1, -1, -1)
    w /= w.sum()
    return (r * w[:, None]).T @ r


def parametric(cov, mv, confidence=0.99):
    """Normal distribution: VaR = z * sigma, ES = sigma * pdf(z) / (1 - confidence)."""
    sigma = math.sqrt(mv @ cov @ mv)
    z = norm.ppf(confidence)
    return z * sigma, sigma * norm.pdf(z) / (1 - confidence)


def mc_shocks(n_paths, n_assets, dof, seed):
    """Standardised Student-t shocks with unit variance (dof=None gives normal shocks)."""
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((n_paths, n_assets))
    if dof is None:
        return z
    scale = np.sqrt((dof - 2) / rng.chisquare(dof, n_paths))  # -2 rescales variance to 1
    return z * scale[:, None]


def monte_carlo_pnl(cov, shocks):
    """Correlate the shocks with the Cholesky factor. Returns simulated asset returns."""
    return shocks @ np.linalg.cholesky(cov).T


def monte_carlo(cov, mv, shocks, confidence=0.99):
    return empirical_var_es(monte_carlo_pnl(cov, shocks) @ mv, confidence)


def component_var(cov, mv, confidence=0.99):
    """Euler split of parametric VaR: mv_i * (cov @ mv)_i / sigma * z. Sums to total VaR."""
    sigma = math.sqrt(mv @ cov @ mv)
    return norm.ppf(confidence) * mv * (cov @ mv) / sigma


def component_es_historical(r, mv, confidence=0.99):
    """Average loss of each position on the days that make up historical ES. Sums to ES."""
    by_position = np.asarray(r) * mv
    k = tail_count(len(by_position), confidence)
    worst = np.argsort(by_position.sum(axis=1), kind="stable")[:k]
    return -by_position[worst].mean(axis=0)
