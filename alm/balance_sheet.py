"""Load and validate the balance sheet, and build the repricing gap."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config

REQUIRED = ["item", "side", "amount_bn", "bucket", "coupon_pct", "rate_type", "index", "beta", "reprice_tenor"]


def load(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or config.INPUTS / "balance_sheet.csv")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"balance_sheet.csv is missing columns: {missing}")
    df["index"] = df["index"].fillna("")
    df["bucket"] = df["bucket"].fillna("")
    df["sign"] = np.where(df["side"] == "asset", 1.0, -1.0)
    df["t"] = df["bucket"].map(config.BUCKET_MID)
    df["coupon"] = df["coupon_pct"] / 100.0
    validate(df)
    return df


def validate(df: pd.DataFrame) -> None:
    assets = df.loc[df.side == "asset", "amount_bn"].sum()
    funding = df.loc[df.side != "asset", "amount_bn"].sum()
    if abs(assets - funding) > 1e-6:
        raise ValueError(f"Balance sheet does not balance: assets {assets} vs liabilities and equity {funding}")
    rs = df[df.rate_type != "nonrate"]
    bad = rs[~rs.bucket.isin(config.BUCKET_ORDER)]
    if len(bad):
        raise ValueError(f"Unknown repricing buckets: {sorted(bad.bucket.unique())}")
    if ((df.beta < 0) | (df.beta > 1)).any():
        raise ValueError("Deposit betas must be between 0 and 1")


def totals(df: pd.DataFrame) -> dict:
    return {
        "assets": df.loc[df.side == "asset", "amount_bn"].sum(),
        "liabilities": df.loc[df.side == "liability", "amount_bn"].sum(),
        "equity": df.loc[df.side == "equity", "amount_bn"].sum(),
    }


def repricing_gap(df: pd.DataFrame) -> pd.DataFrame:
    """Rate sensitive assets minus rate sensitive liabilities in each bucket.

    The beta adjusted gap counts a deposit that passes through only part of a rate
    move (beta below 1) at that share of its balance.
    """
    rs = df[df.rate_type != "nonrate"].copy()
    rs["beta_amt"] = rs.amount_bn * rs.beta
    piv = rs.pivot_table(index="bucket", columns="side", values="amount_bn", aggfunc="sum").reindex(config.BUCKET_ORDER).fillna(0)
    pivb = rs.pivot_table(index="bucket", columns="side", values="beta_amt", aggfunc="sum").reindex(config.BUCKET_ORDER).fillna(0)
    out = pd.DataFrame(index=config.BUCKET_ORDER)
    out["rsa_bn"] = piv.get("asset", 0)
    out["rsl_bn"] = piv.get("liability", 0)
    out["gap_bn"] = out.rsa_bn - out.rsl_bn
    out["cumulative_gap_bn"] = out.gap_bn.cumsum()
    out["beta_adj_gap_bn"] = pivb.get("asset", 0) - pivb.get("liability", 0)
    out["gap_pct_assets"] = out.gap_bn / totals(df)["assets"]
    out.index.name = "bucket"
    return out.reset_index()
