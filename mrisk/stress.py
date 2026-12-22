"""Historical replays and custom shocks applied to today's positions."""
import numpy as np
import pandas as pd

from .data import BAA_MATURITY
from .pricing import par_bond_return


def replay(returns: pd.DataFrame, mv, start: str, end: str) -> dict:
    """Hold today's positions, untouched, from the close on `start` to the close on `end`."""
    r = returns.loc[returns.index > start].loc[:end]
    if r.empty:
        raise ValueError(f"no data between {start} and {end}")
    growth = (1 + r).cumprod()
    path = (growth - 1) @ mv
    by_position = (growth.iloc[-1] - 1).values * mv
    daily = r @ mv
    return {
        "days": len(r), "pnl": float(by_position.sum()), "by_position": by_position.tolist(),
        "worst_point": float(min(0.0, path.min())), "worst_point_date": str(path.idxmin().date()),
        "worst_day": float(daily.min()), "worst_day_date": str(daily.idxmin().date()),
    }


def custom(positions, yields, equity_pct=0.0, rates_bp=0.0, credit_bp=0.0, oil_pct=0.0, usd_pct=0.0):
    """Instant shock. Bonds are fully repriced; corporate bonds take rates + credit.

    usd_pct > 0 means the dollar strengthens: a foreign currency is worth 1/(1+x) of before.
    Equity returns are already in USD, so the dollar shock is not applied to them again.
    """
    rates, credit = rates_bp / 1e4, credit_bp / 1e4
    fx = 1 / (1 + usd_pct / 100) - 1
    shock = {
        "UST2": par_bond_return(yields["UST2"], yields["UST2"] + rates, 2),
        "UST10": par_bond_return(yields["UST10"], yields["UST10"] + rates, 10),
        "BAA": par_bond_return(yields["BAA"], yields["BAA"] + rates + credit, BAA_MATURITY),
        "BRENT": oil_pct / 100, "JPY": fx, "EUR": fx,
    }
    pnl = [p["mv_usd"] * float(shock.get(p["id"], equity_pct / 100)) for p in positions]
    return {"pnl": float(np.sum(pnl)), "by_position": pnl}
