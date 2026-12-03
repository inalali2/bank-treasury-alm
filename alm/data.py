"""Bank of Canada Valet data: Government of Canada curve, CORRA, Prime and the policy rate.

Live data goes to data/processed/alm.db. `--sample` writes a synthetic history to
sample.db so the tests and dashboard run with no internet connection.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import config
from .curve import Curve

TIMEOUT = 30


class DataError(RuntimeError):
    pass


def _get(url: str, params: dict | None = None) -> dict:
    r = requests.get(url, params=params, timeout=TIMEOUT)
    if r.status_code == 404:
        raise DataError(f"Not found: {r.url}")
    r.raise_for_status()
    return r.json()


def fetch_series(series_id: str, start: str = config.HISTORY_START) -> pd.Series:
    js = _get(f"{config.VALET}/observations/{series_id}/json", {"start_date": start})
    obs = js.get("observations", [])
    vals = {}
    for o in obs:
        v = o.get(series_id, {}).get("v")
        if v not in (None, ""):
            vals[o["d"]] = float(v)
    if not vals:
        raise DataError(f"No observations for {series_id}")
    s = pd.Series(vals, name=series_id)
    s.index = pd.to_datetime(s.index)
    return s.sort_index()


def first_working(candidates: list[str], log) -> tuple[str, pd.Series] | tuple[None, None]:
    for sid in candidates:
        try:
            s = fetch_series(sid)
            log(f"  {sid}: {len(s):,} observations, latest {s.index.max():%Y-%m-%d} = {s.iloc[-1]:.2f}%")
            return sid, s
        except Exception as e:  # noqa: BLE001
            log(f"  {sid}: failed ({e})")
    return None, None


def fetch_all(log=print) -> pd.DataFrame:
    """Download every series into one long table: date, key, value (percent)."""
    frames = []
    log("Government of Canada curve")
    for tenor, cands in config.CURVE_SERIES.items():
        sid, s = first_working(cands, log)
        if s is not None:
            frames.append(pd.DataFrame({"date": s.index, "key": f"curve_{tenor}", "series": sid, "value": s.values}))
    n_curve = len({f["key"].iloc[0] for f in frames})
    if n_curve < config.MIN_CURVE_POINTS:
        raise DataError(f"Only {n_curve} curve points downloaded; need {config.MIN_CURVE_POINTS}. "
                        "Run `python -m alm.cli discover bond` to find current series names.")
    for key, cands in [("corra", config.CORRA_SERIES), ("prime", config.PRIME_SERIES), ("policy", config.POLICY_SERIES)]:
        log(key.upper())
        sid, s = first_working(cands, log)
        if s is not None:
            frames.append(pd.DataFrame({"date": s.index, "key": key, "series": sid, "value": s.values}))
    return pd.concat(frames, ignore_index=True)


def sample_history(seed: int = 7) -> pd.DataFrame:
    """Synthetic daily rates shaped like the Canadian market, for offline runs and tests only."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2019-01-01", "2026-11-30")
    n = len(dates)
    x = np.linspace(0, 1, n)
    policy = np.select([x < 0.16, x < 0.42, x < 0.58, x < 0.78], [1.75, 0.25, 4.5, 4.75], 2.25)
    policy = pd.Series(policy).rolling(60, min_periods=1).mean().round(2).values
    corra = policy - 0.02 + rng.normal(0, 0.01, n)
    prime = policy + 2.20
    level = policy + np.cumsum(rng.normal(0, 0.01, n)) * 0.2
    frames = [pd.DataFrame({"date": dates, "key": "corra", "series": "SAMPLE", "value": corra}),
              pd.DataFrame({"date": dates, "key": "prime", "series": "SAMPLE", "value": prime}),
              pd.DataFrame({"date": dates, "key": "policy", "series": "SAMPLE", "value": policy})]
    for tenor in config.CURVE_SERIES:
        slope = 0.9 * (1 - np.exp(-tenor / 3)) - 0.6 * (policy > 4) * (1 - np.exp(-tenor / 2))
        frames.append(pd.DataFrame({"date": dates, "key": f"curve_{tenor}", "series": "SAMPLE",
                                    "value": np.maximum(level + slope + rng.normal(0, 0.02, n), 0.05)}))
    return pd.concat(frames, ignore_index=True)


def save(df: pd.DataFrame, db: Path) -> None:
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as con:
        df.assign(date=df.date.dt.strftime("%Y-%m-%d")).to_sql("rates", con, if_exists="replace", index=False)
        con.execute("CREATE INDEX IF NOT EXISTS ix_rates ON rates(key, date)")


def load(db: Path) -> pd.DataFrame:
    if not db.exists():
        raise DataError(f"{db.name} not found. Run `python -m alm.cli run` first.")
    with sqlite3.connect(db) as con:
        df = pd.read_sql("SELECT date, key, series, value FROM rates", con, parse_dates=["date"])
    return df


def series(df: pd.DataFrame, key: str) -> pd.Series | None:
    s = df[df.key == key].set_index("date")["value"].sort_index()
    return s if len(s) else None


def latest_curve(df: pd.DataFrame, as_of: str | None = None) -> tuple[Curve, pd.Timestamp, pd.DataFrame]:
    """Most recent date on which at least MIN_CURVE_POINTS tenors have a value."""
    c = df[df.key.str.startswith("curve_")].copy()
    c["tenor"] = c.key.str.replace("curve_", "").astype(float)
    wide = c.pivot_table(index="date", columns="tenor", values="value").sort_index()
    if as_of:
        wide = wide[wide.index <= pd.Timestamp(as_of)]
    wide = wide[wide.notna().sum(axis=1) >= config.MIN_CURVE_POINTS]
    if wide.empty:
        raise DataError("No date has enough curve points")
    d = wide.index[-1]
    row = wide.loc[d].dropna()
    pts = pd.DataFrame({"tenor_yrs": row.index.values, "rate_pct": row.values})
    return Curve(row.index.values, row.values / 100.0), d, pts


def discover(keyword: str, log=print) -> pd.DataFrame:
    """Search the Valet series list, to fix a series name if the Bank renames one."""
    js = _get(f"{config.VALET}/lists/series/json")
    rows = [(k, v.get("label", ""), v.get("description", "")) for k, v in js.get("series", {}).items()]
    df = pd.DataFrame(rows, columns=["series", "label", "description"])
    kw = keyword.lower()
    hit = df[df.series.str.lower().str.contains(kw) | df.label.str.lower().str.contains(kw)
             | df.description.str.lower().str.contains(kw)]
    for r in hit.head(60).itertuples():
        log(f"{r.series:28s} {r.label}")
    return hit
