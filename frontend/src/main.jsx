import {useMemo, useState} from "react";
import {createRoot} from "react-dom/client";
import {CumulativeChart, PnlVarChart} from "./charts.jsx";
import {pct, pval, usd} from "./format.js";
import {customStress} from "./pricing.js";

const RANGES = new Map([
  ["Last 250 days", null], ["2008\u201309", ["2008-01-01", "2009-12-31"]], ["2020", ["2020-01-01", "2020-12-31"]],
  ["2022", ["2022-01-01", "2022-12-31"]], ["All", ["2000-01-01", "2100-01-01"]],
]);
const ICON = {OK: "\u25CF", WARNING: "\u25B2", BREACH: "\u25A0", green: "\u25CF", yellow: "\u25B2", red: "\u25A0"};
const Status = ({s}) => <span className={`status ${s.toLowerCase()}`}><i aria-hidden="true">{ICON[s]}</i> {s}</span>;

function Panel({title, note, children, wide}) {
  return <section className={wide ? "wide" : ""}><h2>{title}</h2>{note && <p className="note">{note}</p>}{children}</section>;
}

function Table({head, rows}) {
  return (
    <div className="scroll"><table>
      <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </table></div>);
}

function Buttons({options, value, onChange, label}) {
  return (
    <div className="buttons" role="group" aria-label={label}>
      {options.map(([id, text]) => <button key={id} aria-pressed={id === value} onClick={() => onChange(id)}>{text}</button>)}
    </div>);
}

function Backtest({s}) {
  const [method, setMethod] = useState("historical");
  const [range, setRange] = useState("Last 250 days");
  const {series, summary} = s.backtest;
  const view = useMemo(() => {
    const span = RANGES.get(range);
    const from = span ? series.date.findIndex((d) => d >= span[0]) : series.date.length - 250;
    const after = span ? series.date.findIndex((d) => d > span[1]) : -1;
    const cut = (a) => a.slice(from, after < 0 ? undefined : after);
    return {dates: cut(series.date), pnl: cut(series.pnl), varSeries: cut(series[method])};
  }, [method, range]);
  const count = view.pnl.filter((p, i) => p < -view.varSeries[i]).length;
  return (<>
    <Panel wide title="VaR forecast against next-day P&L"
      note="Each forecast uses only the 500 return days before it. An exception is a loss larger than the forecast.">
      <div className="controls">
        <Buttons label="VaR method" value={method} onChange={setMethod} options={Object.entries(summary).map(([k, v]) => [k, v.label])} />
        <Buttons label="Period" value={range} onChange={setRange} options={[...RANGES.keys()].map((k) => [k, k])} />
      </div>
      <p className="legend"><i className="k-pnl" /> Daily P&L <i className="k-var" /> VaR (shown as a loss) <i className="k-hit" /> Exception
        <strong>{count} exceptions in {view.pnl.length.toLocaleString("en-US")} days ({(view.pnl.length / 100).toFixed(1)} expected)</strong></p>
      <PnlVarChart {...view} />
      <h3>Cumulative P&L of today's positions over the same period</h3>
      <CumulativeChart {...view} />
    </Panel>
    <Panel wide title={`Backtest results, ${s.backtest.first} to ${s.backtest.last}`}
      note="Kupiec asks if there are too many or too few exceptions. Independence asks if they come in clusters. A p-value below 0.05 fails.">
      <Table head={["Method", "Exceptions", "Expected", "Kupiec p", "Independence p", "Last 250 days", "Basel zone", "Worst 250 days"]}
        rows={Object.values(summary).map((b) => [b.label, b.exceptions, b.expected.toFixed(1),
          <>{pval(b.kupiec_p)} {b.kupiec_reject_5pct ? <b className="bad">fail</b> : "pass"}</>,
          <>{pval(b.independence_p)} {b.independence_p < 0.05 ? <b className="bad">fail</b> : "pass"}</>,
          b.last_250_exceptions, <Status s={b.traffic_light} />, `${b.worst_250_exceptions} (to ${b.worst_250_end})`])} />
    </Panel>
  </>);
}

const SLIDERS = [["equity_pct", "Equities", -50, 30, "%"], ["rates_bp", "Rates (parallel)", -200, 400, "bp"],
  ["credit_bp", "Credit spread", -100, 600, "bp"], ["oil_pct", "Oil", -80, 100, "%"], ["usd_pct", "US dollar", -20, 20, "%"]];

function Stress({s}) {
  const {replays, custom} = s.stress;
  const {positions, nav_usd: nav} = s.portfolio;
  const [shock, setShock] = useState(custom.equity_crash.shocks);
  const live = customStress(positions, s.data.yields, shock);
  return (<>
    <Panel title="Stress tests" note="Replays hold today's positions through the actual market moves of each period.">
      <Table head={["Scenario", "P&L", "% NAV", "Worst day"]} rows={[
        ...Object.values(replays).map((r) => [<>{r.label}<small>{r.start} to {r.end}</small></>, usd(r.pnl), pct(r.pnl / nav), <>{usd(r.worst_day)}<small>{r.worst_day_date}</small></>]),
        ...Object.values(custom).map((r) => [r.label, usd(r.pnl), pct(r.pnl / nav), "instant"])]} />
    </Panel>
    <Panel title="Custom shock" note="An instant move applied to today's positions. Bonds are fully repriced.">
      <Buttons label="Preset shocks" value={Object.keys(custom).find((k) => JSON.stringify(custom[k].shocks) === JSON.stringify(shock))}
        onChange={(k) => setShock(custom[k].shocks)} options={Object.entries(custom).map(([k, v]) => [k, v.label.split(":")[0]])} />
      {SLIDERS.map(([k, label, min, max, unit]) => (
        <label className="slider" key={k}><span>{label}</span>
          <input type="range" min={min} max={max} value={shock[k]} onChange={(e) => setShock({...shock, [k]: +e.target.value})} />
          <output>{shock[k] > 0 ? "+" : ""}{shock[k]}{unit}</output></label>))}
      <p className="result" aria-live="polite">{usd(live.pnl)} <span>{pct(live.pnl / nav)} of NAV</span></p>
      <p className="note">Largest loss: {positions.map((p, i) => [p.name, live.byPosition[i]]).sort((a, b) => a[1] - b[1]).slice(0, 2)
        .filter(([, v]) => v < 0).map(([n, v]) => `${n} ${usd(v)}`).join(", ") || "none"}</p>
    </Panel>
  </>);
}

function Bar({value, max}) {
  const width = (Math.abs(value) / max) * 50;
  return <span className="bar" aria-hidden="true"><i className={value < 0 ? "neg" : ""} style={{width: `${width}%`, left: value < 0 ? `${50 - width}%` : "50%"}} /></span>;
}

function App({s}) {
  const {positions, nav_usd: nav} = s.portfolio;
  const h = s.var.historical;
  const worst = Object.values(s.stress.replays).reduce((a, b) => (a.pnl < b.pnl ? a : b));
  const checks = s.limits.checks;
  const total = s.var.parametric.var;
  const maxPart = Math.max(...positions.map((p) => Math.abs(p.component_var)));
  const flagged = checks.filter((c) => c.status !== "OK");
  const breaches = flagged.filter((c) => c.status === "BREACH").length;
  const tiles = [
    ["1-day 99% VaR", usd(h.var), `${pct(h.var / nav, 2)} of NAV, historical`],
    ["1-day 99% expected shortfall", usd(h.es), `${pct(h.es / nav, 2)} of NAV, historical`],
    ["Worst stress replay", usd(worst.pnl), `${pct(worst.pnl / nav)} of NAV, ${worst.label}`],
    ["Limit breaches", breaches, `${flagged.length - breaches} more in warning`],
  ];
  return (<main>
    <header>
      <h1>Market risk dashboard</h1>
      <p>As of <b>{s.as_of}</b>. NAV {usd(nav)}. Hypothetical portfolio, real market data.</p>
    </header>
    <div className="tiles">{tiles.map(([a, b, c]) => <div key={a}><span>{a}</span><strong>{b}</strong><small>{c}</small></div>)}</div>
    <div className="gridbox">
      <Panel title="Limits" note="Warning from 90% of a limit, breach above 100%.">
        <Table head={["Limit", "Value", "Limit", "Used", "Status"]}
          rows={checks.map((c) => [c.label, c.value_pct_nav.toFixed(2) + "%", c.limit_pct_nav + "%", pct(c.utilisation, 0), <Status s={c.status} />])} />
        <details><summary>VaR limit history: {s.limits.var_history.length - 1} status changes since {s.backtest.first.slice(0, 4)}</summary>
          <Table head={["Date", "VaR % NAV", "Change"]} rows={[...s.limits.var_history].reverse().map((c) => [c.date, c.value_pct_nav.toFixed(2) + "%", <Status s={c.to} />])} /></details>
      </Panel>
      <Panel title="VaR and expected shortfall by method" note="1 day, 99%. Four models of the same portfolio; the gap between them is model risk.">
        <Table head={["Method", "VaR", "% NAV", "ES", "% NAV"]}
          rows={Object.values(s.var).map((v) => [v.label, usd(v.var), pct(v.var / nav, 2), usd(v.es), pct(v.es / nav, 2)])} />
        <p className="note">Adding up each position's own VaR gives {usd(s.sum_standalone_var)}. Diversification brings it down to {usd(h.var)}.</p>
      </Panel>
      <Backtest s={s} />
      <Panel wide title="Exposures and risk contribution"
        note="Contributions add up to parametric VaR. A negative contribution means the position reduces total risk.">
        <Table head={["Position", "Class", "Market value", "Weight", "Volatility", "VaR alone", "Contribution", "", "Share"]}
          rows={positions.map((p) => [p.name, p.asset_class, usd(p.mv_usd), pct(p.weight), pct(p.annual_vol), usd(p.standalone_var),
            usd(p.component_var), <Bar value={p.component_var} max={maxPart} />, pct(p.component_var / total)])} />
      </Panel>
      <Stress s={s} />
    </div>
    <footer>
      <p>Data: Kenneth R. French Data Library (equity markets), US Treasury (yields), Moody's Baa yield and Federal Reserve FX rates via FRED, EIA (Brent spot).
        {" "}{s.data.return_days.toLocaleString("en-US")} return days, {s.data.first_return} to {s.data.last_return}. {s.data.us_trading_days_dropped} US trading days were dropped because a series was missing; nothing was filled.</p>
      <p>VaR is not a worst case. Positions are held constant, bonds are constant-maturity proxies, and Asian markets close before New York, which understates same-day correlation.</p>
    </footer>
  </main>);
}

async function start() {
  // The API (when it is running) gives the latest results; otherwise use the exported file.
  let data = window.RISK_SNAPSHOT;
  if (location.protocol.startsWith("http")) {
    try {
      const r = await fetch("api/snapshot");
      if (r.ok) data = await r.json();
    } catch { /* static hosting: keep the exported snapshot */ }
  }
  if (data) createRoot(document.getElementById("root")).render(<App s={data} />);
}
start();
