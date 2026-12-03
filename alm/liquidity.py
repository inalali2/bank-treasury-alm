"""Liquidity Coverage Ratio and the cost of the supplemental liquidity portfolio."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config

HQLA_TYPES = {"L1", "L2A", "L2B"}


def load(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or config.INPUTS / "lcr.csv")
    bad = set(df.type) - HQLA_TYPES - {"outflow", "inflow"}
    if bad:
        raise ValueError(f"Unknown LCR types: {bad}")
    if ((df.factor < 0) | (df.factor > 1)).any():
        raise ValueError("LCR factors must be between 0 and 1")
    return df


def hqla(df: pd.DataFrame) -> dict:
    """HQLA after haircuts and the Basel caps: Level 2 at most 40% of HQLA, Level 2B at most 15%."""
    w = df.amount_bn * df.factor
    l1 = w[df.type == "L1"].sum()
    l2a = w[df.type == "L2A"].sum()
    l2b = w[df.type == "L2B"].sum()
    l2a_adj = min(l2a, 2 / 3 * l1)
    l2b_adj = min(l2b, 15 / 85 * (l1 + l2a_adj), max(2 / 3 * l1 - l2a_adj, 0.0))
    return {"L1": l1, "L2A": l2a_adj, "L2B": l2b_adj, "total": l1 + l2a_adj + l2b_adj,
            "excluded_by_caps": (l2a - l2a_adj) + (l2b - l2b_adj)}


def lcr(df: pd.DataFrame, stress_multiplier: float = 1.0) -> dict:
    rate = df.factor.where(~((df.type == "outflow") & (df.stressable == 1)),
                           (df.factor * stress_multiplier).clip(upper=1.0))
    out = (df.amount_bn * rate)[df.type == "outflow"].sum()
    inflow = (df.amount_bn * df.factor)[df.type == "inflow"].sum()
    inflow_capped = min(inflow, 0.75 * out)
    net = out - inflow_capped
    h = hqla(df)
    return {"hqla": h["total"], "hqla_detail": h, "outflows": out, "inflows": inflow_capped,
            "net_outflows": net, "lcr": h["total"] / net if net > 0 else float("inf")}


def supplemental_need(res: dict, target: float = config.LCR_TARGET, hqla_yield: float = 0.023,
                      funding_cost: float = 0.039) -> dict:
    """Level 1 HQLA needed to reach the target LCR, and its annual negative carry."""
    need = max(0.0, target * res["net_outflows"] - res["hqla"])
    surplus = max(0.0, res["hqla"] - target * res["net_outflows"])
    return {"target": target, "additional_hqla_bn": need, "surplus_hqla_bn": surplus,
            "annual_carry_cost_mm": need * (funding_cost - hqla_yield) * 1000,
            "surplus_carry_cost_mm": surplus * (funding_cost - hqla_yield) * 1000}


def summary(df: pd.DataFrame, profile: dict) -> pd.DataFrame:
    rows = []
    for label, mult in [("Base", 1.0), (f"Stress (x{config.LCR_STRESS_MULTIPLIER} run-off)", config.LCR_STRESS_MULTIPLIER)]:
        r = lcr(df, mult)
        s = supplemental_need(r, config.LCR_TARGET, profile["hqla_yield_pct"] / 100, profile["marginal_funding_cost_pct"] / 100)
        rows.append({"case": label, "hqla_bn": r["hqla"], "outflows_bn": r["outflows"], "inflows_bn": r["inflows"],
                     "net_outflows_bn": r["net_outflows"], "lcr_pct": r["lcr"] * 100,
                     "additional_hqla_for_target_bn": s["additional_hqla_bn"],
                     "carry_cost_of_addition_mm": s["annual_carry_cost_mm"],
                     "hqla_above_target_bn": s["surplus_hqla_bn"],
                     "carry_cost_of_surplus_mm": s["surplus_carry_cost_mm"]})
    return pd.DataFrame(rows)
