const whole = new Intl.NumberFormat("en-US", {maximumFractionDigits: 0});
export const usd = (v) => (Math.round(v) < 0 ? "\u2212\u2060$" : "$") + whole.format(Math.abs(v));
export const usdK = (v) => (Math.round(v / 1000) === 0 ? "$0" : (Math.round(v / 1000) < 0 ? "\u2212\u2060$" : "$") + whole.format(Math.abs(v) / 1000) + "k");
export const pct = (v, digits = 1) => (v < 0 ? "\u2212" : "") + (Math.abs(v) * 100).toFixed(digits) + "%";
export const pval = (p) => (p < 0.001 ? "< 0.001" : p.toFixed(3));
