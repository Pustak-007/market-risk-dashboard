"""Download public market data and turn it into one table of daily returns.

Raw files are saved to data/raw (git-ignored: some of them are copyrighted and are not
ours to redistribute). data/SOURCES.json records URL, time, size and SHA-256 of each.

Missing data is never filled. We keep only dates on which EVERY series has a value and
measure returns between consecutive kept dates, so a skipped day's move is included in
the next return instead of being replaced by a zero.
"""
import datetime as dt
import hashlib
import io
import json
import re
import time
import urllib.request
import zipfile

import numpy as np
import pandas as pd

from .config import RAW_DIR, ROOT, load
from .pricing import par_bond_return

FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve"
            "&field_tdr_date_value={y}&page&_format=csv")
EQUITY_FILES = {
    "US_EQ": "F-F_Research_Data_Factors_daily_CSV.zip",
    "JP_EQ": "Japan_3_Factors_Daily_CSV.zip",
    "APXJ_EQ": "Asia_Pacific_ex_Japan_3_Factors_Daily_CSV.zip",
    "EU_EQ": "Europe_3_Factors_Daily_CSV.zip",
}
BAA_MATURITY = 20  # assumption: Moody's Baa average covers long bonds (20+ years)


def sources(start_year: int, end_year: int) -> dict:
    s = {f"{k}.zip": FRENCH + v for k, v in EQUITY_FILES.items()}
    s |= {f"treasury_{y}.csv": TREASURY.format(y=y) for y in range(start_year, end_year + 1)}
    # EIA Brent spot price, republished under an open licence (PDDL) by the Datasets project
    s["brent.csv"] = "https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv"
    s |= {f"{sid}.csv": FRED + sid for sid in ("DEXJPUS", "DEXUSEU", "DBAA")}
    return s


def download(force: bool = False) -> None:
    """Fetch every source file. Stops with an error if any download fails."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = ROOT / "data" / "SOURCES.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    start_year = int(load("model")["start_date"][:4])
    for name, url in sources(start_year, dt.date.today().year).items():
        path = RAW_DIR / name
        if path.exists() and not force:
            continue
        with urllib.request.urlopen(url, timeout=90) as response:
            content = response.read()
        path.write_bytes(content)
        manifest[name] = {
            "url": url,
            "downloaded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
        print(f"downloaded {name} ({len(content):,} bytes)")
        time.sleep(0.5)


def parse_french(content: bytes) -> pd.Series:
    """Daily total market return = (Mkt-RF) + RF, converted from percent to decimal."""
    archive = zipfile.ZipFile(io.BytesIO(content))
    text = archive.read(archive.namelist()[0]).decode("latin-1")
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if re.fullmatch(r"\d{8}", cells[0]) and len(cells) >= 5:
            excess, rf = float(cells[1]), float(cells[4])
            if excess > -99 and rf > -99:  # -99.99 marks missing
                rows[pd.Timestamp(cells[0])] = (excess + rf) / 100
    return pd.Series(rows).sort_index()


def read_fred(series_id: str) -> pd.Series:
    """FRED leaves holidays blank; they stay missing (NaN) here."""
    raw = pd.read_csv(RAW_DIR / f"{series_id}.csv", index_col=0, parse_dates=True).iloc[:, 0]
    return pd.to_numeric(raw, errors="coerce")


def load_levels() -> pd.DataFrame:
    """One column per series: equity index levels, yields (decimal), oil price, FX rates."""
    if not (RAW_DIR / "DBAA.csv").exists():
        raise FileNotFoundError("Market data not downloaded yet. Run: python -m mrisk download")
    cols = {}
    for k in EQUITY_FILES:
        cols[k] = (1 + parse_french((RAW_DIR / f"{k}.zip").read_bytes())).cumprod()
    tsy = pd.concat([pd.read_csv(p) for p in sorted(RAW_DIR.glob("treasury_*.csv"))])
    tsy.index = pd.to_datetime(tsy["Date"], format="%m/%d/%Y")
    cols["UST2"], cols["UST10"] = tsy["2 Yr"] / 100, tsy["10 Yr"] / 100
    cols["BAA"] = read_fred("DBAA") / 100
    cols["BRENT"] = pd.read_csv(RAW_DIR / "brent.csv", index_col=0, parse_dates=True).iloc[:, 0]
    cols["JPY"] = read_fred("DEXJPUS")  # JPY per USD
    cols["EUR"] = read_fred("DEXUSEU")  # USD per EUR
    for k, s in cols.items():
        if s.index.has_duplicates:
            raise ValueError(f"duplicate dates in {k}")
    return pd.DataFrame({k: s.dropna() for k, s in cols.items()}).sort_index()


def levels_to_returns(levels: pd.DataFrame) -> pd.DataFrame:
    """Drop dates with any gap, then compute returns between consecutive kept dates."""
    lv = levels.dropna()
    prev, cur = lv.iloc[:-1], lv.iloc[1:]
    days = np.diff(lv.index.values).astype("timedelta64[D]").astype(float)
    out = pd.DataFrame(index=cur.index)
    for k in [*EQUITY_FILES, "BRENT", "EUR"]:
        out[k] = cur[k].values / prev[k].values - 1
    out["JPY"] = prev["JPY"].values / cur["JPY"].values - 1  # quoted JPY per USD, so inverted
    for k, maturity in (("UST2", 2), ("UST10", 10), ("BAA", BAA_MATURITY)):
        out[k] = par_bond_return(prev[k].values, cur[k].values, maturity, days)
    return out


def load_dataset():
    """Returns (returns, latest yields, data-quality facts, dates of multi-day returns)."""
    model = load("model")
    levels = load_levels().loc[model["start_date"]:]
    last_common = levels.dropna().index[-1]
    levels = levels.loc[:last_common]
    us_days = levels["US_EQ"].dropna().index  # the US equity calendar is the reference
    returns = levels_to_returns(levels)
    # A return is "multi-day" if one or more US trading days before it were dropped.
    position = us_days.get_indexer(levels.dropna().index)
    multi_day = returns.index[np.diff(position) > 1]
    order = [p["id"] for p in load("portfolio")["positions"]]
    gaps = pd.Series(returns.index).diff().dt.days
    quality = {
        "first_return": str(returns.index[0].date()),
        "last_return": str(returns.index[-1].date()),
        "return_days": len(returns),
        "us_trading_days_in_range": len(us_days),
        "us_trading_days_dropped": len(us_days.difference(levels.dropna().index)),
        "missing_on_us_days": {k: int(levels.loc[us_days, k].isna().sum()) for k in order},
        "multi_day_returns": len(multi_day),
        "longest_gap_calendar_days": int(gaps.max()),
    }
    last = levels.loc[last_common]
    yields = {k: float(last[k]) for k in ("UST2", "UST10", "BAA")}
    return returns[order], yields, quality, multi_day
