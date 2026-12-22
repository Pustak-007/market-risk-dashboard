"""Turn yields into bond returns.

We observe yields, not bond prices. Each day we assume we hold a bond that was issued
at par yesterday (coupon = yesterday's yield) and reprice it at today's yield. This is
full repricing, so it includes convexity. Coupons are semi-annual.
"""
import numpy as np


def par_bond_return(y0, y1, maturity_years, days=0.0):
    """Total return of a par bond when its yield moves from y0 to y1.

    y0, y1 are decimals (0.05 = 5%), `days` is calendar days held (gives the carry).
    Maturity is held constant, so roll-down along the curve is ignored.
    """
    y0, y1 = np.asarray(y0, float), np.asarray(y1, float)
    discount = (1 + y1 / 2) ** (-2 * maturity_years)
    safe = np.where(np.abs(y1) < 1e-12, 1.0, y1)
    annuity = np.where(np.abs(y1) < 1e-12, maturity_years, (1 - discount) / safe)
    clean = y0 * annuity + discount
    return clean * (1 + y1 / 2) ** (2 * np.asarray(days, float) / 365.0) - 1


def modified_duration(y, maturity_years, bump=1e-4):
    """Modified duration of a par bond by central difference."""
    up = par_bond_return(y, y + bump, maturity_years)
    down = par_bond_return(y, y - bump, maturity_years)
    return float((down - up) / (2 * bump))
