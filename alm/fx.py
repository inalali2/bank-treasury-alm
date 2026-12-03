"""Structural FX: how a USD/CAD move hits capital, and the hedge that keeps the CET1 ratio steady."""
from __future__ import annotations

import pandas as pd

from . import config


def cet1_ratio(cet1, rwa, unhedged_usd, rwa_usd, move):
    """move = +0.10 means USD strengthens 10% against CAD."""
    return (cet1 + unhedged_usd * move) / (rwa + rwa_usd * move)


def ratio_neutral_unhedged(profile: dict) -> float:
    """Leave unhedged the USD equity that funds USD RWA at the bank's own CET1 ratio.

    Then capital and RWA move by the same percentage and the ratio does not change.
    """
    return profile["cet1_capital_bn"] * profile["rwa_usd_bn"] / profile["rwa_total_bn"]


def analysis(profile: dict, shock: float = config.FX_SHOCK) -> pd.DataFrame:
    cet1, rwa, rwa_usd = profile["cet1_capital_bn"], profile["rwa_total_bn"], profile["rwa_usd_bn"]
    ni = profile["usd_net_investment_bn"]
    cases = {
        "Current hedge": ni - profile["usd_net_investment_hedged_bn"],
        "Fully hedged": 0.0,
        "Unhedged": ni,
        "Ratio neutral hedge": min(ratio_neutral_unhedged(profile), ni),
    }
    base_ratio = cet1 / rwa
    rows = []
    for name, u in cases.items():
        up = cet1_ratio(cet1, rwa, u, rwa_usd, shock)
        dn = cet1_ratio(cet1, rwa, u, rwa_usd, -shock)
        rows.append({"case": name, "hedged_bn": ni - u, "unhedged_bn": u,
                     "equity_change_usd_up_bn": u * shock,
                     "cet1_ratio_base_pct": base_ratio * 100,
                     "cet1_change_usd_up_bp": (up - base_ratio) * 1e4,
                     "cet1_change_usd_down_bp": (dn - base_ratio) * 1e4})
    return pd.DataFrame(rows)
