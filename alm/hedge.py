"""Search interest rate swap hedges against both EVE and NII limits and pick the most cost effective.

EVE and NII usually pull in opposite directions. A bank funded by short deposits and
holding fixed rate mortgages loses economic value when rates rise, but its income
falls when rates fall. A pay fixed swap protects EVE and hurts NII in a rate cut; a
receive fixed swap does the reverse. The search maps that trade-off for each tenor.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .curve import Curve, scenario_curves
from .irrbb import delta_nii, eve_dv01, eve_with_swaps, nii_base, par_swap_rate, swap_pv


def swap_dv01(base: Curve, tenor: int, receive_fixed: bool) -> float:
    """C$ millions per 1bp per C$1bn notional."""
    k = par_swap_rate(base, tenor)
    return (swap_pv(base.bumped(1.0), 1.0, k, tenor, receive_fixed) - swap_pv(base, 1.0, k, tenor, receive_fixed)) * 1000


def annual_carry(base: Curve, notional: float, tenor: int, receive_fixed: bool) -> float:
    """First year carry (C$ bn): fixed rate minus the current 3 month floating rate."""
    k = par_swap_rate(base, tenor)
    carry = notional * (k - float(base.rate(0.25)))
    return carry if receive_fixed else -carry


def make_swap(base: Curve, signed_notional: float, tenor: int) -> list[dict]:
    """Positive notional = receive fixed, negative = pay fixed."""
    if abs(signed_notional) < 1e-12:
        return []
    return [{"notional": abs(signed_notional), "fixed_rate": par_swap_rate(base, tenor),
             "tenor": tenor, "receive_fixed": signed_notional > 0}]


class Evaluator:
    """Caches the unhedged results so each swap only adds its own value and income."""

    def __init__(self, cf, bs, base: Curve, tier1: float):
        self.base, self.tier1 = base, tier1
        self.curves = scenario_curves(base)
        self.n0 = nii_base(bs)
        v0 = eve_with_swaps(cf, base, [])
        self.eve0 = {k: eve_with_swaps(cf, c, []) - v0 for k, c in self.curves.items()}
        self.nii0 = {k: delta_nii(bs, base, c) for k, c in self.curves.items()}
        self.dv01_0 = eve_dv01(cf, base)
        self.cf, self.bs = cf, bs

    def risk(self, swaps: list[dict]) -> dict:
        eve_d, nii_d = {}, {}
        for k, c in self.curves.items():
            sw_eve = sum(swap_pv(c, s["notional"], s["fixed_rate"], s["tenor"], s["receive_fixed"])
                         - swap_pv(self.base, s["notional"], s["fixed_rate"], s["tenor"], s["receive_fixed"]) for s in swaps)
            eve_d[k] = self.eve0[k] + sw_eve
            nii_d[k] = delta_nii(self.bs, self.base, c, swaps) if swaps else self.nii0[k]
        worst_eve = max(0.0, -min(eve_d.values())) / self.tier1
        worst_nii = max(0.0, -min(nii_d.values())) / self.n0
        return {"worst_eve": worst_eve, "worst_eve_scn": min(eve_d, key=eve_d.get),
                "worst_nii": worst_nii, "worst_nii_scn": min(nii_d, key=nii_d.get),
                "eve": eve_d, "nii": nii_d}


def frontier(ev: Evaluator, tenor: int, steps: int = 120, max_notional: float | None = None) -> pd.DataFrame:
    """Worst EVE loss and worst NII loss across signed notionals for one swap tenor."""
    if max_notional is None:
        max_notional = 3 * abs(ev.dv01_0) / abs(swap_dv01(ev.base, tenor, True))
        max_notional = max(max_notional, 150.0)
    rows = []
    for n in np.linspace(-max_notional, max_notional, 2 * steps + 1):
        sw = make_swap(ev.base, n, tenor)
        r = ev.risk(sw)
        rows.append({"tenor_yrs": tenor, "signed_notional_bn": n,
                     "worst_eve_pct": r["worst_eve"] * 100, "worst_nii_pct": r["worst_nii"] * 100,
                     "annual_carry_mm": annual_carry(ev.base, abs(n), tenor, n > 0) * 1000 if abs(n) > 0 else 0.0})
    return pd.DataFrame(rows)


def optimize(cf, bs, base: Curve, tier1: float, eve_limit: float = config.EVE_TARGET,
             nii_limit: float = config.NII_LIMIT, tenors=None, steps: int = 120):
    """Best hedge per tenor, then the overall pick.

    Inside the limits: highest carry wins (cheapest protection). If no notional meets
    both limits, the one closest to them wins (smallest max of usage ratios).
    """
    tenors = tenors or config.HEDGE_TENORS
    ev = Evaluator(cf, bs, base, tier1)
    before = ev.risk([])
    rows, fronts = [], []
    for T in tenors:
        f = frontier(ev, T, steps)
        f["eve_usage"] = f.worst_eve_pct / (eve_limit * 100)
        f["nii_usage"] = f.worst_nii_pct / (nii_limit * 100)
        f["max_usage"] = f[["eve_usage", "nii_usage"]].max(axis=1)
        f["feasible"] = f.max_usage <= 1.0
        fronts.append(f)
        if f.feasible.any():
            best = f[f.feasible].sort_values(["annual_carry_mm", "max_usage"], ascending=[False, True]).iloc[0]
        else:
            best = f.sort_values("max_usage").iloc[0]
        n = float(best.signed_notional_bn)
        r = ev.risk(make_swap(base, n, T))
        rows.append({
            "tenor_yrs": T,
            "direction": "None" if abs(n) < 1e-9 else ("Receive fixed" if n > 0 else "Pay fixed"),
            "swap_rate_pct": par_swap_rate(base, T) * 100,
            "notional_bn": abs(n),
            "worst_eve_before_pct": before["worst_eve"] * 100,
            "worst_eve_after_pct": r["worst_eve"] * 100,
            "worst_nii_before_pct": before["worst_nii"] * 100,
            "worst_nii_after_pct": r["worst_nii"] * 100,
            "within_limits": bool(best.feasible),
            "annual_carry_mm": float(best.annual_carry_mm),
            "eve_dv01_after_mm": eve_dv01(cf, base, make_swap(base, n, T)),
        })
    table = pd.DataFrame(rows)
    pool = table[table.within_limits] if table.within_limits.any() else table
    if table.within_limits.any():
        pick = pool.sort_values(["annual_carry_mm", "notional_bn"], ascending=[False, True]).iloc[0]
    else:
        usage = pool[["worst_eve_after_pct", "worst_nii_after_pct"]].div([eve_limit * 100, nii_limit * 100]).max(axis=1)
        pick = pool.loc[usage.idxmin()]
    signed = pick.notional_bn if pick.direction == "Receive fixed" else -pick.notional_bn
    recommended = make_swap(base, float(signed), int(pick.tenor_yrs))
    rec = recommended[0] if recommended else {"notional": 0.0, "tenor": int(pick.tenor_yrs),
                                               "fixed_rate": par_swap_rate(base, int(pick.tenor_yrs)), "receive_fixed": True}
    return table, rec, pd.concat(fronts, ignore_index=True), ev
