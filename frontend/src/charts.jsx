import {useRef, useState} from "react";
import {usd, usdK} from "./format.js";

const W = 1000, LEFT = 64, RIGHT = 8, TOP = 8, BOTTOM = 24;

function niceTicks(min, max) {
  const raw = (max - min) / 5;
  const unit = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * unit).find((s) => s >= raw);
  const ticks = [];
  for (let t = Math.ceil(min / step) * step; t <= max; t += step) ticks.push(t);
  return ticks;
}

function dateTicks(dates) {
  const byYear = dates.length > 600;
  const marks = [];
  let last = null;
  dates.forEach((d, i) => {
    const key = byYear ? d.slice(0, 4) : d.slice(0, 7);
    if (key !== last) { marks.push([i, key]); last = key; }
  });
  const every = Math.ceil(marks.length / 10);
  return marks.slice(1).filter((_, i) => i % every === 0); // first period is usually partial
}

// Shared frame: axes, crosshair and tooltip. `children` draws the marks.
function Frame({dates, min, max, height, label, tip, children}) {
  const [hover, setHover] = useState(null);
  const ref = useRef(null);
  const n = dates.length;
  const x = (i) => LEFT + ((i + 0.5) * (W - LEFT - RIGHT)) / n;
  const y = (v) => TOP + ((max - v) / (max - min)) * (height - TOP - BOTTOM);
  const move = (e) => {
    const box = ref.current.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    setHover(Math.max(0, Math.min(n - 1, Math.floor(((px - LEFT) / (W - LEFT - RIGHT)) * n))));
  };
  const key = (e) => {
    const step = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (step) { e.preventDefault(); setHover((h) => Math.max(0, Math.min(n - 1, (h ?? n - 1) + step))); }
  };
  return (
    <div className="chart" ref={ref} onPointerMove={move} onPointerLeave={() => setHover(null)}
      tabIndex={0} onKeyDown={key} onBlur={() => setHover(null)} role="group" aria-label={label}>
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-label={label}>
        {niceTicks(min, max).map((t) => (
          <g key={t}><line className={t === 0 ? "zero" : "grid"} x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)} />
            <text x={LEFT - 8} y={y(t) + 4} textAnchor="end">{usdK(t)}</text></g>))}
        {dateTicks(dates).map(([i, t]) => <text key={t} x={x(i)} y={height - 6} textAnchor="middle">{t}</text>)}
        {children(x, y)}
        {hover !== null && <line className="cross" x1={x(hover)} x2={x(hover)} y1={TOP} y2={height - BOTTOM} />}
      </svg>
      {hover !== null && (
        <div className="tip" style={hover < n / 2 ? {left: `${(x(hover) / W) * 100 + 1}%`} : {right: `${101 - (x(hover) / W) * 100}%`}}>
          <b>{dates[hover]}</b>{tip(hover)}
        </div>)}
    </div>);
}

export function PnlVarChart({dates, pnl, varSeries}) {
  const min = Math.min(...pnl, ...varSeries.map((v) => -v)) * 1.05;
  const max = Math.max(...pnl, 1) * 1.05;
  const hits = pnl.map((p, i) => (p < -varSeries[i] ? i : -1)).filter((i) => i >= 0);
  const width = Math.max(0.8, Math.min(6, (0.65 * (W - LEFT - RIGHT)) / pnl.length));
  return (
    <Frame dates={dates} min={min} max={max} height={320} label="Daily profit and loss against the VaR forecast"
      tip={(i) => (<><span>P&L {usd(pnl[i])}</span><span>VaR {usd(varSeries[i])}</span>{pnl[i] < -varSeries[i] && <span className="bad">Exception</span>}</>)}>
      {(x, y) => (<>
        <path className="pnl" style={{strokeWidth: width}} d={pnl.map((p, i) => `M${x(i).toFixed(1)} ${y(0).toFixed(1)}V${y(p).toFixed(1)}`).join("")} />
        <path className="var" d={"M" + varSeries.map((v, i) => `${x(i).toFixed(1)} ${y(-v).toFixed(1)}`).join("L")} />
        {hits.map((i) => <circle key={i} className="hit" cx={x(i)} cy={y(pnl[i])} r="4.5" />)}
      </>)}
    </Frame>);
}

export function CumulativeChart({dates, pnl}) {
  let total = 0;
  const cum = pnl.map((p) => (total += p));
  const lo = Math.min(...cum, 0), hi = Math.max(...cum, 1), pad = (hi - lo) * 0.05;
  return (
    <Frame dates={dates} min={lo - pad} max={hi + pad} height={200} label="Cumulative profit and loss"
      tip={(i) => <span>Cumulative {usd(cum[i])}</span>}>
      {(x, y) => <path className="var" d={"M" + cum.map((v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("L")} />}
    </Frame>);
}
