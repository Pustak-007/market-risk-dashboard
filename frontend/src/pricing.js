// Same formulas as mrisk/pricing.py and mrisk/stress.py, so custom shocks also work on the
// static page. pricing.test.mjs checks that both languages give the same answer.
export function parBondReturn(y0, y1, years) {
  if (Math.abs(y1) < 1e-12) return y0 * years;
  const discount = (1 + y1 / 2) ** (-2 * years);
  return (y0 * (1 - discount)) / y1 + discount - 1;
}

export function customStress(positions, yields, s) {
  const rates = s.rates_bp / 1e4;
  const credit = s.credit_bp / 1e4;
  const fx = 1 / (1 + s.usd_pct / 100) - 1;
  const shock = {
    UST2: parBondReturn(yields.UST2, yields.UST2 + rates, 2),
    UST10: parBondReturn(yields.UST10, yields.UST10 + rates, 10),
    BAA: parBondReturn(yields.BAA, yields.BAA + rates + credit, 20),
    BRENT: s.oil_pct / 100, JPY: fx, EUR: fx,
  };
  const byPosition = positions.map((p) => p.mv_usd * (shock[p.id] ?? s.equity_pct / 100));
  return {pnl: byPosition.reduce((a, b) => a + b, 0), byPosition};
}
