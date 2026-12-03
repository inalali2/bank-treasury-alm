"""Interest rate risk in the banking book: EVE, NII, key rate DV01 and basis risk."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .curve import Curve, key_rate_curves, scenario_curves


# ---------- cash flows ----------

def row_cashflows(amount: float, coupon: float, t_reprice: float):
    """Annual coupons back from the repricing date, plus principal at repricing.

    The first period is shortened when the repricing date is not a whole number of years.
    """
    times = []
    t = t_reprice
    while t > 1e-9:
        times.append(t)
        t -= 1.0
    times = np.array(sorted(times))
    accr = np.diff(np.concatenate([[0.0], times]))
    cfs = amount * coupon * accr
    cfs[-1] += amount
    return times, cfs


def cashflow_table(bs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in bs[bs.rate_type != "nonrate"].itertuples():
        if r.side == "equity":
            continue
        times, cfs = row_cashflows(r.amount_bn, r.coupon, r.t)
        for t, cf in zip(times, cfs):
            rows.append((r.item, r.side, r.bucket, t, r.sign * cf))
    return pd.DataFrame(rows, columns=["item", "side", "bucket", "t", "cf_bn"])


# ---------- swaps ----------

def par_swap_rate(curve: Curve, tenor: int) -> float:
    pay = np.arange(1, tenor + 1, dtype=float)
    annuity = curve.df(pay).sum()
    return float((1 - curve.df(float(tenor))) / annuity) + config.SWAP_SPREAD_BP / 1e4


def swap_pv(curve: Curve, notional: float, fixed_rate: float, tenor: int, receive_fixed: bool) -> float:
    """Single curve swap value: fixed leg minus floating leg (floating leg worth par less DF at maturity)."""
    pay = np.arange(1, tenor + 1, dtype=float)
    fixed = notional * fixed_rate * curve.df(pay).sum()
    floating = notional * (1 - curve.df(float(tenor)))
    v = fixed - floating
    return float(v if receive_fixed else -v)


# ---------- EVE ----------

def eve(cf: pd.DataFrame, curve: Curve) -> float:
    return float((cf.cf_bn * curve.df(cf.t.values)).sum())


def eve_with_swaps(cf: pd.DataFrame, curve: Curve, swaps: list[dict]) -> float:
    return eve(cf, curve) + sum(swap_pv(curve, s["notional"], s["fixed_rate"], s["tenor"], s["receive_fixed"]) for s in swaps)


def eve_scenarios(cf: pd.DataFrame, base: Curve, tier1: float, swaps: list[dict] | None = None,
                  sizes: dict | None = None) -> pd.DataFrame:
    swaps = swaps or []
    v0 = eve_with_swaps(cf, base, swaps)
    rows = []
    for name, c in scenario_curves(base, sizes).items():
        d = eve_with_swaps(cf, c, swaps) - v0
        rows.append({"scenario": name, "delta_eve_bn": d, "delta_eve_pct_tier1": d / tier1})
    return pd.DataFrame(rows)


def worst_eve(sc: pd.DataFrame) -> float:
    """Largest EVE loss as a share of Tier 1 (positive number = loss)."""
    return float(max(0.0, -sc.delta_eve_pct_tier1.min()))


def eve_dv01(cf: pd.DataFrame, base: Curve, swaps: list[dict] | None = None) -> float:
    """Change in EVE (C$ millions) for a 1bp parallel rise."""
    swaps = swaps or []
    return (eve_with_swaps(cf, base.bumped(1.0), swaps) - eve_with_swaps(cf, base, swaps)) * 1000


def key_rate_dv01(cf: pd.DataFrame, base: Curve, swaps: list[dict] | None = None) -> pd.DataFrame:
    """EVE change (C$ millions) for a 1bp bump at each key tenor: where along the curve the mismatch sits."""
    swaps = swaps or []
    v0 = eve_with_swaps(cf, base, swaps)
    rows = [{"tenor_yrs": k, "dv01_mm": (eve_with_swaps(cf, c, swaps) - v0) * 1000}
            for k, c in key_rate_curves(base).items()]
    return pd.DataFrame(rows)


# ---------- NII ----------

def nii_base(bs: pd.DataFrame) -> float:
    """Annual net interest income at today's rates, constant balance sheet."""
    rs = bs[bs.rate_type != "nonrate"]
    return float((rs.sign * rs.amount_bn * rs.coupon).sum())


def delta_nii(bs: pd.DataFrame, base: Curve, shocked: Curve, swaps: list[dict] | None = None,
              basis_bp: dict | None = None, horizon: float = config.NII_HORIZON) -> float:
    """12 month NII change on a constant balance sheet.

    A position that reprices at time t inside the horizon earns the rate change, times its
    pass-through beta, for the rest of the horizon. The rate change is read at the tenor
    of the rate it reprices to (a 5 year mortgage renews at the 5 year rate).
    basis_bp shifts an index on its own, for example {"CORRA": 25}.
    """
    swaps = swaps or []
    basis_bp = basis_bp or {}
    rs = bs[(bs.rate_type != "nonrate") & (bs.t <= horizon)]
    tenor = rs.reprice_tenor.astype(float).values
    dr = shocked.rate(tenor) - base.rate(tenor)
    dr = dr + rs["index"].map(lambda i: basis_bp.get(i, 0) / 1e4).values
    total = float((rs.sign * rs.amount_bn * rs.beta * dr * (horizon - rs.t)).sum())
    # Swaps: the floating leg resets quarterly, first reset at mid-quarter on average
    dr_float = float(shocked.rate(0.25) - base.rate(0.25)) + basis_bp.get("CORRA", 0) / 1e4
    for s in swaps:
        direction = -1.0 if s["receive_fixed"] else 1.0   # receive fixed pays floating
        total += direction * s["notional"] * dr_float * (horizon - 0.125)
    return total


def nii_scenarios(bs: pd.DataFrame, base: Curve, swaps: list[dict] | None = None, sizes: dict | None = None) -> pd.DataFrame:
    n0 = nii_base(bs)
    rows = []
    for name, c in scenario_curves(base, sizes).items():
        d = delta_nii(bs, base, c, swaps)
        rows.append({"scenario": name, "delta_nii_bn": d, "delta_nii_pct": d / n0})
    return pd.DataFrame(rows)


def basis_risk(bs: pd.DataFrame, base: Curve, swaps: list[dict] | None = None, bp: float = config.BASIS_SHOCK_BP) -> pd.DataFrame:
    """NII hit if CORRA linked funding moves while Prime linked assets do not, and the reverse."""
    rows = []
    for label, shift in [(f"CORRA +{bp:.0f}bp, Prime flat", {"CORRA": bp}),
                         (f"Prime -{bp:.0f}bp, CORRA flat", {"PRIME": -bp})]:
        rows.append({"scenario": label, "delta_nii_bn": delta_nii(bs, base, base, swaps, basis_bp=shift)})
    rs = bs[bs.rate_type != "nonrate"]
    exp = rs.groupby("index").apply(lambda g: (g.sign * g.amount_bn * g.beta).sum(), include_groups=False)
    out = pd.DataFrame(rows)
    out.attrs["exposure_by_index_bn"] = exp.to_dict()
    return out


def basis_history(prime: pd.Series | None, corra: pd.Series | None) -> dict | None:
    """Summary of the Prime minus CORRA spread over the data history."""
    if prime is None or corra is None or prime.empty or corra.empty:
        return None
    s = pd.concat([prime.rename("prime"), corra.rename("corra")], axis=1).sort_index().ffill().dropna()
    if s.empty:
        return None
    spread = (s.prime - s.corra) * 100
    return {
        "start": s.index.min().date().isoformat(), "end": s.index.max().date().isoformat(),
        "mean_bp": float(spread.mean()), "std_bp": float(spread.std()),
        "min_bp": float(spread.min()), "max_bp": float(spread.max()),
        "latest_bp": float(spread.iloc[-1]),
        "series": spread,
    }
