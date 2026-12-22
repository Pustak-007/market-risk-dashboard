# Market Risk Dashboard

Value at Risk, expected shortfall, backtesting, stress tests and limits for a multi-asset portfolio. Python engine, FastAPI service, React dashboard, Jupyter notebook and a one-page daily report.

**The portfolio is hypothetical** (USD 10 million, 10 positions). **The market data is real**: daily, January 2005 to 30 October 2026.

![Dashboard](docs/images/dashboard.png)

## Results as of 30 October 2026

| 1-day, 99% | VaR | Expected shortfall |
|---|---:|---:|
| Historical simulation (headline) | $120,381 | $190,873 |
| Parametric, normal | $104,128 | $119,296 |
| Monte Carlo, Student-t with 5 degrees of freedom | $118,255 | $157,396 |
| Parametric with EWMA volatility (challenger) | $65,994 | $75,607 |

**Backtest: 4,826 out-of-sample days, April 2007 to October 2026**

| Method | Exceptions (48.3 expected) | Kupiec p-value | Independence p-value | Last 250 days | Worst 250 days |
|---|---:|---:|---:|---:|---:|
| Historical | 61 | 0.077, pass | < 0.001, **fail** | 0, green | 18, red |
| Parametric | 94 | < 0.001, **fail** | < 0.001, **fail** | 1, green | 25, red |
| Monte Carlo | 74 | < 0.001, **fail** | < 0.001, **fail** | 0, green | 21, red |
| EWMA | 100 | < 0.001, **fail** | < 0.001, **fail** | 5, yellow | 12, red |

**Stress tests**

| Scenario | P&L | % of NAV |
|---|---:|---:|
| 2008 crisis, 12 Sep to 20 Nov 2008 | -$2,068,924 | -20.7% |
| COVID-19, 19 Feb to 23 Mar 2020 | -$1,953,614 | -19.5% |
| 2022 rate shock, 3 Jan to 14 Oct 2022 | -$2,039,115 | -20.4% |

### What the numbers say

- **No method is good enough on its own.** Only historical simulation passes the Kupiec test, and only narrowly. Every method fails the independence test: exceptions come in clusters.
- **2008 is where the models fail.** Historical VaR had 18 exceptions in 250 days when 2.5 were expected, because its window was still full of calm days.
- **Fast models are not automatically better.** EWMA overshoots by less when it is wrong ($33k on average, against $66k for historical), but it is wrong more often.
- **Diversification is mostly equity risk in disguise.** Equities are 55% of NAV and 87% of parametric VaR.
- **Bonds did not protect in 2022.** Treasuries gained in 2008 and 2020 but lost $390k in the 2022 replay.
- **Two limits are in breach**: expected shortfall (109% of limit) and stress loss (138%). The limits are illustrative.

![VaR backtest in 2008 and 2009](docs/images/backtest_2008.png)

## Run it

Needs Python 3.11 or later. The dashboard also opens without Python: download the repository and double-click `frontend/index.html`.

```bash
pip install -r requirements.txt
python -m mrisk serve       # dashboard at http://127.0.0.1:8000, API docs at /docs
python -m pytest            # 47 tests
```

These use the committed results. To recalculate from source data:

```bash
python -m mrisk download    # latest public data, about 1.5 MB
python -m mrisk report      # one command: all risk numbers, limit log and results/daily_report.html
```

New data gives a new date and new numbers. To rebuild the front end: `cd frontend && npm install && npm run build && npm test`.

![Daily report](docs/images/daily_report.png)

## What is in the repository

| Path | Purpose |
|---|---|
| `mrisk/data.py`, `pricing.py` | Download, clean, turn prices and yields into returns |
| `mrisk/var.py` | VaR, expected shortfall, contribution by position |
| `mrisk/backtest.py` | Rolling backtest, Kupiec, independence, Basel traffic light |
| `mrisk/stress.py`, `limits.py` | Crisis replays, custom shocks, limit checks and log |
| `mrisk/api.py`, `report.py` | FastAPI service and one-page report |
| `config/` | Portfolio, limits and model settings (JSON) |
| `frontend/` | React source (`src/`) and built page |
| `notebooks/risk_methods.ipynb` | Each method explained, with assumptions and weaknesses |
| `results/` | Snapshot, daily report and limit log |
| `tests/` | Hand-checked cases, including a test that proves there is no look-ahead |

API: `GET /api/portfolio`, `/api/var`, `/api/backtest?method=historical&last=250`, `/api/stress`, `/api/limits`, `/api/snapshot`, `/api/health`, and `POST /api/stress/custom`.

## Method in brief

- **P&L** = today's position values x that day's returns. Positions are constant.
- **Window**: 500 return days. The forecast for day *t* uses days *t-500* to *t-1* only.
- **Historical**: 99% VaR is the 5th worst of 500 days; expected shortfall is the average of the 5 worst.
- **Parametric**: 2.326 x portfolio volatility, mean set to zero.
- **Monte Carlo**: 100,000 correlated Student-t draws (20,000 in the backtest), fixed seed. Sampling error of the VaR is about $800.
- **Contribution**: Euler allocation. The parts add up to total VaR.
- **Limits**: warning from 90% of the limit, breach above it.

## Data

| Series | Source | Note |
|---|---|---|
| US, Japan, Asia Pacific ex-Japan, Europe equities | [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) | Total market return in USD |
| 2-year and 10-year Treasury yields | [US Treasury](https://home.treasury.gov/) | Repriced daily as a par bond |
| Baa corporate yield | Moody's, retrieved from [FRED, DBAA](https://fred.stlouisfed.org/series/DBAA) | Repriced as a 20-year par bond (assumption) |
| JPY and EUR | Federal Reserve H.10, retrieved from FRED (DEXJPUS, DEXUSEU) | |
| Brent crude | US EIA, via [datasets/oil-prices](https://github.com/datasets/oil-prices) | Spot price |

Raw files are **not** in this repository because some are copyrighted. The download command fetches them, and `data/SOURCES.json` records the URL, time and checksum of each file used. Only calculated results are published.

Missing values are never filled. A date is kept only if every series has a value, which dropped 165 of 5,492 US trading days. The skipped move is included in the next return, so 133 returns cover more than one trading day. Two of the 61 historical exceptions fall on such days.

## Limitations

- These are market indices and yields, not tradable instruments. There are no costs, funding, dividend taxes or bid-ask spreads.
- Asian markets close before New York, so same-day correlation is understated. Parametric VaR from two-day returns, scaled to one day, is $117,071 against $104,128.
- Brent spot moves more sharply than futures (-47% on 21 April 2020), which overstates oil risk.
- Bonds are constant-maturity proxies. Roll-down, defaults and downgrades are ignored. The Baa series is an average, so it hides single-issuer risk.
- Bond returns use the yield level of each past day, not today's yield, so past duration differs slightly from today's.
- No options, so there is no gamma or vega risk.
- The Student-t setting (5 degrees of freedom) is a choice. Normal shocks give $103,635.
- One-day horizon. Positions in stress replays are held for weeks without any risk reduction.
- Educational project, not investment advice.

Code is under the MIT licence. Data belongs to its owners.
