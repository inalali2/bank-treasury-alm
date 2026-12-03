import json

import numpy as np
import pandas as pd
import pytest

from alm import balance_sheet, config, data, fx, hedge, irrbb, liquidity, pipeline
from alm.curve import Curve, key_rate_curves, scenario_curves


@pytest.fixture(scope="module")
def setup():
    rates = data.sample_history()
    curve, _, _ = data.latest_curve(rates)
    bs = balance_sheet.load()
    cf = irrbb.cashflow_table(bs)
    profile = pipeline.load_profile()
    return rates, curve, bs, cf, profile


def flat(r=0.03):
    return Curve(np.array([0.25, 1, 5, 30.0]), np.full(4, r))


# ---------- curve and scenarios ----------

def test_parallel_shock_size():
    c = flat()
    up = scenario_curves(c)["Parallel up"]
    assert up.rate(5.0) - c.rate(5.0) == pytest.approx(0.02)


def test_short_and_long_shapes():
    c = flat()
    sc = scenario_curves(c)
    short = sc["Short up"].rate([0.0, 30.0]) - c.rate([0.0, 30.0])
    assert short[0] == pytest.approx(0.03) and short[1] < 0.001
    steep = sc["Steepener"].rate([0.0, 30.0]) - c.rate([0.0, 30.0])
    assert steep[0] < 0 < steep[1]


def test_post_shock_floor():
    c = flat(0.005)
    down = scenario_curves(c)["Parallel down"]
    assert down.rate(0.0) == pytest.approx(-0.01)       # 0.5% - 2% floored at -1%
    assert down.rate(20.0) == pytest.approx(0.0)        # floor rises to 0% at 20 years


def test_key_rate_bumps_sum_to_parallel(setup):
    _, curve, _, cf, _ = setup
    kr = irrbb.key_rate_dv01(cf, curve).dv01_mm.sum()
    assert kr == pytest.approx(irrbb.eve_dv01(cf, curve), rel=0.02)


def test_key_rate_weights_partition():
    c = flat()
    t = np.linspace(0, 30, 301)
    total = sum(k.shock(t) for k in key_rate_curves(c).values())
    assert np.allclose(total, 1e-4)


# ---------- balance sheet ----------

def test_balance_sheet_balances(setup):
    bs = setup[2]
    t = balance_sheet.totals(bs)
    assert t["assets"] == pytest.approx(t["liabilities"] + t["equity"])


def test_unbalanced_sheet_rejected(tmp_path):
    df = pd.read_csv(config.INPUTS / "balance_sheet.csv")
    df.loc[0, "amount_bn"] += 1
    p = tmp_path / "bs.csv"; df.to_csv(p, index=False)
    with pytest.raises(ValueError, match="does not balance"):
        balance_sheet.load(p)


def test_gap_adds_up(setup):
    bs = setup[2]
    g = balance_sheet.repricing_gap(bs)
    rs = bs[bs.rate_type != "nonrate"]
    expected = rs.loc[rs.side == "asset", "amount_bn"].sum() - rs.loc[rs.side == "liability", "amount_bn"].sum()
    assert g.cumulative_gap_bn.iloc[-1] == pytest.approx(expected)


# ---------- EVE and NII ----------

def test_cashflows_bond():
    times, cfs = irrbb.row_cashflows(100, 0.05, 2.5)
    assert list(times) == [0.5, 1.5, 2.5]
    assert cfs.sum() == pytest.approx(100 + 100 * 0.05 * 2.5)


def test_long_fixed_asset_loses_value_when_rates_rise():
    bs = pd.DataFrame([{"item": "Bond", "side": "asset", "amount_bn": 100, "t": 8.5, "coupon": 0.03,
                        "rate_type": "fixed", "sign": 1.0, "bucket": "7-10y"}])
    cf = irrbb.cashflow_table(bs)
    sc = irrbb.eve_scenarios(cf, flat(), tier1=10).set_index("scenario")
    assert sc.loc["Parallel up", "delta_eve_bn"] < 0 < sc.loc["Parallel down", "delta_eve_bn"]


def test_nii_parallel_matches_gap_formula(setup):
    _, curve, bs, _, _ = setup
    up = scenario_curves(curve)["Parallel up"]
    rs = bs[(bs.rate_type != "nonrate") & (bs.t <= 1.0)]
    expected = (rs.sign * rs.amount_bn * rs.beta * 0.02 * (1.0 - rs.t)).sum()
    assert irrbb.delta_nii(bs, curve, up) == pytest.approx(expected, rel=1e-6)


def test_nii_symmetric_for_parallel(setup):
    _, curve, bs, _, _ = setup
    n = irrbb.nii_scenarios(bs, curve).set_index("scenario")
    assert n.loc["Parallel up", "delta_nii_bn"] == pytest.approx(-n.loc["Parallel down", "delta_nii_bn"], rel=1e-6)


def test_basis_shock_hits_corra_funded_bank(setup):
    _, curve, bs, _, _ = setup
    b = irrbb.basis_risk(bs, curve)
    assert b.delta_nii_bn.iloc[0] < 0     # funding costs rise, assets do not


# ---------- swaps and hedge ----------

def test_par_swap_has_zero_value(setup):
    curve = setup[1]
    k = irrbb.par_swap_rate(curve, 5)
    assert irrbb.swap_pv(curve, 100, k, 5, True) == pytest.approx(0, abs=1e-9)


def test_receive_fixed_gains_when_rates_fall(setup):
    curve = setup[1]
    k = irrbb.par_swap_rate(curve, 5)
    assert irrbb.swap_pv(curve.bumped(-10), 100, k, 5, True) > 0
    assert hedge.swap_dv01(curve, 5, True) < 0 < hedge.swap_dv01(curve, 5, False)


def test_hedge_meets_limits_and_improves_worst_case(setup):
    _, curve, bs, cf, profile = setup
    table, rec, front, ev = hedge.optimize(cf, bs, curve, profile["tier1_capital_bn"], steps=60)
    row = table.set_index("tenor_yrs").loc[rec["tenor"]]
    before = max(row.worst_eve_before_pct / (config.EVE_TARGET * 100), row.worst_nii_before_pct / (config.NII_LIMIT * 100))
    after = max(row.worst_eve_after_pct / (config.EVE_TARGET * 100), row.worst_nii_after_pct / (config.NII_LIMIT * 100))
    assert after <= before
    if table.within_limits.any():
        assert row.within_limits


# ---------- liquidity ----------

def test_lcr_formula():
    df = pd.DataFrame([
        {"item": "cash", "type": "L1", "amount_bn": 100, "factor": 1.0, "stressable": 0},
        {"item": "dep", "type": "outflow", "amount_bn": 1000, "factor": 0.10, "stressable": 1},
        {"item": "loans", "type": "inflow", "amount_bn": 40, "factor": 0.5, "stressable": 0},
    ])
    r = liquidity.lcr(df)
    assert r["net_outflows"] == pytest.approx(100 - 20)
    assert r["lcr"] == pytest.approx(100 / 80)


def test_inflow_cap_and_level2_caps():
    df = pd.DataFrame([
        {"item": "l1", "type": "L1", "amount_bn": 30, "factor": 1.0, "stressable": 0},
        {"item": "l2a", "type": "L2A", "amount_bn": 100, "factor": 0.85, "stressable": 0},
        {"item": "out", "type": "outflow", "amount_bn": 100, "factor": 1.0, "stressable": 0},
        {"item": "in", "type": "inflow", "amount_bn": 200, "factor": 1.0, "stressable": 0},
    ])
    r = liquidity.lcr(df)
    assert r["inflows"] == pytest.approx(75)                 # inflows capped at 75% of outflows
    assert r["hqla_detail"]["L2A"] == pytest.approx(20)      # Level 2 capped at 2/3 of Level 1


def test_stress_lowers_lcr():
    df = liquidity.load()
    assert liquidity.lcr(df, 1.5)["lcr"] < liquidity.lcr(df)["lcr"]


# ---------- FX ----------

def test_ratio_neutral_hedge_has_no_ratio_move(setup):
    profile = setup[4]
    t = fx.analysis(profile).set_index("case")
    assert t.loc["Ratio neutral hedge", "cet1_change_usd_up_bp"] == pytest.approx(0, abs=1e-9)
    assert t.loc["Fully hedged", "cet1_change_usd_up_bp"] < 0 < t.loc["Unhedged", "cet1_change_usd_up_bp"]


# ---------- data ----------

def test_latest_curve_from_sample(setup):
    rates = setup[0]
    curve, d, pts = data.latest_curve(rates)
    assert len(pts) >= config.MIN_CURVE_POINTS
    assert 0 < curve.rate(5.0) < 0.10


def test_sqlite_round_trip(tmp_path, setup):
    rates = setup[0].head(500)
    db = tmp_path / "t.db"
    data.save(rates, db)
    back = data.load(db)
    assert len(back) == len(rates)
