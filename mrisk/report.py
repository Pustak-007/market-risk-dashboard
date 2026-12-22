"""One-page daily market risk report (self-contained HTML, prints on one A4 page)."""
from html import escape

from .config import RESULTS_DIR


def usd(v: float) -> str:
    return f"-${-v:,.0f}" if round(v) < 0 else f"${v:,.0f}"


def chart(series: dict, days: int = 250) -> str:
    """SVG of daily P&L against historical VaR for the last `days` days."""
    pnl, v = series["pnl"][-days:], series["historical"][-days:]
    w, h, left = 720, 150, 52
    top = max(max(pnl), 1) * 1.05
    bottom = min(min(pnl), -max(v)) * 1.05
    x = lambda i: left + (i + 0.5) * (w - left) / len(pnl)
    y = lambda value: (top - value) / (top - bottom) * h
    bars = "".join(f"M{x(i):.1f} {y(0):.1f}V{y(p):.1f}" for i, p in enumerate(pnl))
    line = "M" + "L".join(f"{x(i):.1f} {y(-q):.1f}" for i, q in enumerate(v))
    dots = "".join(f'<circle cx="{x(i):.1f}" cy="{y(p):.1f}" r="4" fill="#c62f30"/>'
                   for i, (p, q) in enumerate(zip(pnl, v)) if p < -q)
    ticks = "".join(f'<text x="{left - 6}" y="{y(t) + 3:.1f}" text-anchor="end">{t // 1000:+d}k</text>'
                    f'<line x1="{left}" x2="{w}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#e4e4e4"/>'
                    for t in range(-600000, 600001, 50000) if bottom < t < top and t)
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Daily P&amp;L against VaR">{ticks}'
            f'<line x1="{left}" x2="{w}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#888"/>'
            f'<path d="{bars}" stroke="#8b929c" stroke-width="1.7"/>'
            f'<path d="{line}" fill="none" stroke="#257de0" stroke-width="2"/>{dots}</svg>')


def table(head, rows) -> str:
    ths = "".join(f"<th>{escape(c)}</th>" for c in head)
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{ths}</tr>{trs}</table>"


def render(s: dict) -> str:
    bt, checks = s["backtest"]["summary"], s["limits"]["checks"]
    flagged = [c for c in checks if c["status"] != "OK"]
    worst = min(s["stress"]["replays"].values(), key=lambda r: r["pnl"])
    top = max(s["portfolio"]["positions"], key=lambda p: p["component_var"])
    pvar = s["var"]["parametric"]["var"]
    nav, hist = s["portfolio"]["nav_usd"], s["var"]["historical"]
    points = [
        f"Historical 1-day 99% VaR is {usd(hist['var'])} ({hist['var'] / nav:.2%} of NAV); expected shortfall is {usd(hist['es'])}.",
        f"{top['name']} is the largest risk contributor: {top['component_var'] / pvar:.0%} of parametric VaR from {top['weight']:.0%} of NAV.",
        f"Worst replay: {worst['label']}, {usd(worst['pnl'])} ({worst['pnl'] / nav:.1%} of NAV).",
        "Limits needing attention: " + ("; ".join(f"{c['label']} {c['status']} ({c['utilisation']:.0%} used)" for c in flagged) or "none") + ".",
    ]
    var_rows = [(escape(v["label"]), usd(v["var"]), usd(v["es"]), bt[m]["last_250_exceptions"],
                 bt[m]["traffic_light"].upper()) for m, v in s["var"].items()]
    bt_rows = [(escape(b["label"]), f"{b['exceptions']} / {b['expected']:.0f}", "&lt;0.001" if b["kupiec_p"] < 0.001 else f"{b['kupiec_p']:.3f}",
                "FAIL" if b["kupiec_reject_5pct"] else "pass") for b in bt.values()]
    stress_rows = [(escape(r["label"]), usd(r["pnl"]), f"{r['pnl'] / nav:.1%}")
                   for r in [*s["stress"]["replays"].values(), *s["stress"]["custom"].values()]]
    limit_rows = [(escape(c["label"]), f"{c['value_pct_nav']:.2f}%", f"{c['limit_pct_nav']:g}%", f"{c['utilisation']:.0%}",
                   f'<b class="{c["status"]}">{c["status"]}</b>') for c in checks]
    pos_rows = [(escape(p["name"]), usd(p["mv_usd"]), usd(p["component_var"]), f"{p['component_var'] / pvar:.0%}")
                for p in s["portfolio"]["positions"]]
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Daily market risk report {s['as_of']}</title>
<style>@page{{size:A4;margin:10mm}}body{{font:11px/1.35 system-ui,Arial,sans-serif;color:#191919;max-width:760px;margin:16px auto;padding:0 8px}}
h1{{font-size:18px;margin:0}}h2{{font-size:12px;margin:10px 0 3px;border-bottom:1px solid #191919}}p,ul{{margin:3px 0}}ul{{padding-left:16px}}
table{{border-collapse:collapse;width:100%}}th,td{{text-align:right;padding:1.5px 4px;border-bottom:1px solid #e4e4e4;font-variant-numeric:tabular-nums}}
th:first-child,td:first-child{{text-align:left}}th{{color:#666;font-weight:600}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}}
.BREACH{{color:#b3261e}}.WARNING{{color:#8a5a00}}.OK{{color:#1c6b2a}}svg{{width:100%}}svg text{{font-size:9px;fill:#666}}.note{{color:#666;font-size:10px}}</style></head><body>
<h1>Daily market risk report</h1><p>As of {s['as_of']} | {escape(s['portfolio']['name'])}, NAV {usd(nav)} | real market data</p>
<h2>Summary</h2><ul>{"".join(f"<li>{escape(p)}</li>" for p in points)}</ul>
<h2>Limits</h2>{table(["Limit", "Value", "Limit", "Used", "Status"], limit_rows)}
<div class="two"><div><h2>1-day 99% VaR and expected shortfall</h2>{table(["Method", "VaR", "ES", "Exc. 250d", "Zone"], var_rows)}</div>
<div><h2>Backtest, {bt['historical']['days']:,} days since {s['backtest']['first'][:4]}</h2>{table(["Method", "Actual / expected", "Kupiec p", "At 5%"], bt_rows)}</div></div>
<h2>Daily P&amp;L (grey) against historical VaR (blue), last 250 days; exceptions in red</h2>{chart(s['backtest']['series'])}
<div class="two"><div><h2>Risk by position (parametric VaR)</h2>{table(["Position", "Value", "Contribution", "Share"], pos_rows)}</div>
<div><h2>Stress tests</h2>{table(["Scenario", "P&L", "% NAV"], stress_rows)}</div></div>
<p class="note">Hypothetical portfolio. VaR uses the last {s['model']['window_days']} return days and constant positions. VaR is not a worst case: losses beyond it are expected on about 1 day in 100.
Exceptions cluster in crises for every method tested. See README for sources and limitations.</p></body></html>
"""


def write(s: dict):
    path = RESULTS_DIR / "daily_report.html"
    path.write_text(render(s), encoding="utf-8")
    return path
