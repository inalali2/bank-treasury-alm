"""Run every analysis and return one results dictionary."""
from __future__ import annotations

import json

import pandas as pd

from . import balance_sheet, config, data, fx, hedge, irrbb, liquidity
from .curve import scenario_curves


def load_profile() -> dict:
    return json.loads((config.INPUTS / "bank_profile.json").read_text())


def analyze(rates: pd.DataFrame, as_of: str | None = None) -> dict:
    profile = load_profile()
    tier1 = profile["tier1_capital_bn"]
    bs = balance_sheet.load()
    curve, curve_date, curve_pts = data.latest_curve(rates, as_of)
    cf = irrbb.cashflow_table(bs)

    eve = irrbb.eve_scenarios(cf, curve, tier1)
    nii = irrbb.nii_scenarios(bs, curve)
    hedge_table, rec, front, ev = hedge.optimize(cf, bs, curve, tier1)
    swaps = [rec] if rec["notional"] > 0 else []
    eve_h = irrbb.eve_scenarios(cf, curve, tier1, swaps)
    nii_h = irrbb.nii_scenarios(bs, curve, swaps)

    shocked = {k: c.rate(curve.tenors) * 100 for k, c in scenario_curves(curve).items()}
    curves_tbl = pd.DataFrame({"tenor_yrs": curve.tenors, "Base": curve.rates * 100, **shocked})

    lcr_in = liquidity.load()
    return {
        "profile": profile,
        "curve_date": curve_date,
        "curve_points": curve_pts,
        "curves": curves_tbl,
        "balance_sheet": bs,
        "totals": balance_sheet.totals(bs),
        "gap": balance_sheet.repricing_gap(bs),
        "nii_base_bn": irrbb.nii_base(bs),
        "eve": eve, "nii": nii,
        "eve_hedged": eve_h, "nii_hedged": nii_h,
        "eve_dv01_mm": irrbb.eve_dv01(cf, curve),
        "eve_dv01_hedged_mm": irrbb.eve_dv01(cf, curve, swaps),
        "key_rate": irrbb.key_rate_dv01(cf, curve),
        "key_rate_hedged": irrbb.key_rate_dv01(cf, curve, swaps),
        "basis": irrbb.basis_risk(bs, curve),
        "basis_history": irrbb.basis_history(data.series(rates, "prime"), data.series(rates, "corra")),
        "hedge_table": hedge_table, "hedge": rec, "frontier": front,
        "lcr": liquidity.summary(lcr_in, profile),
        "lcr_hqla": liquidity.hqla(lcr_in),
        "fx": fx.analysis(profile),
        "fx_neutral_unhedged_bn": fx.ratio_neutral_unhedged(profile),
    }
