"""Streamlit dashboard: bank treasury ALM.

Run after the pipeline:  streamlit run dashboard/app.py
"""
import math
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alm import balance_sheet, config, data, fx, hedge, irrbb, liquidity, pipeline  # noqa: E402

st.set_page_config(page_title="Bank Treasury ALM", layout="wide")

dbs = {"Live data": config.DATA_PROCESSED / "alm.db", "Sample data": config.DATA_PROCESSED / "sample.db"}
available = {k: v for k, v in dbs.items() if v.exists()}
if not available:
    st.error("No database found. Run `python -m alm.cli run` (or `run --sample`) first.")
    st.stop()


@st.cache_data
def load_rates(path: str) -> pd.DataFrame:
    return data.load(Path(path))


@st.cache_data
def recommended(path: str, beta: float):
    rates = load_rates(path)
    curve, _, _ = data.latest_curve(rates)
    bs = set_beta(balance_sheet.load(), beta)
    cf = irrbb.cashflow_table(bs)
    table, rec, front, _ = hedge.optimize(cf, bs, curve, pipeline.load_profile()["tier1_capital_bn"])
    return table, rec, front


def set_beta(bs: pd.DataFrame, beta: float) -> pd.DataFrame:
    bs = bs.copy()
    bs.loc[bs.item.str.contains("non-core"), "beta"] = beta
    return bs


source = st.sidebar.radio("Data source", list(available))
path = str(available[source])
rates = load_rates(path)
if source == "Sample data":
    st.warning("Sample data: synthetic rates that only show the layout.")

profile = pipeline.load_profile()
tier1 = profile["tier1_capital_bn"]
st.sidebar.header("Assumptions")
shock_scale = st.sidebar.slider("Shock size (x BCBS CAD calibration)", 0.25, 1.5, 1.0, 0.05)
beta = st.sidebar.slider("Non-core deposit beta", 0.0, 1.0, 0.4, 0.05)
lcr_mult = st.sidebar.slider("LCR stress run-off multiplier", 1.0, 2.5, config.LCR_STRESS_MULTIPLIER, 0.1)

curve, curve_date, pts = data.latest_curve(rates)
bs = set_beta(balance_sheet.load(), beta)
cf = irrbb.cashflow_table(bs)
sizes = {k: v * shock_scale for k, v in config.SHOCK_BP.items()}

table, rec, front = recommended(path, beta)
st.sidebar.header("Swap hedge")
tenor = st.sidebar.selectbox("Tenor (years)", config.HEDGE_TENORS, index=config.HEDGE_TENORS.index(rec["tenor"]))
default_n = math.floor(rec["notional"] * 10) / 10  # round toward zero so the default stays inside limits
default_n = default_n if rec["receive_fixed"] else -default_n
signed = st.sidebar.slider("Notional, C$B (+ receive fixed, - pay fixed)", -150.0, 150.0, float(default_n), 0.1)
swaps = hedge.make_swap(curve, signed, tenor)

st.title("Bank Treasury ALM: Interest Rate, Liquidity and FX Risk")
st.caption(f"Government of Canada curve {curve_date:%d %b %Y} (Bank of Canada Valet). "
           "Illustrative C$1.0T Canadian bank balance sheet. BCBS IRRBB scenarios.")

eve0 = irrbb.eve_scenarios(cf, curve, tier1, sizes=sizes)
eve1 = irrbb.eve_scenarios(cf, curve, tier1, swaps, sizes=sizes)
nii0 = irrbb.nii_scenarios(bs, curve, sizes=sizes)
nii1 = irrbb.nii_scenarios(bs, curve, swaps, sizes=sizes)
w_e0, w_e1 = irrbb.worst_eve(eve0), irrbb.worst_eve(eve1)
w_n0, w_n1 = max(0, -nii0.delta_nii_pct.min()), max(0, -nii1.delta_nii_pct.min())

c = st.columns(5)
c[0].metric("EVE DV01 (C$MM/bp)", f"{irrbb.eve_dv01(cf, curve, swaps):.1f}", f"{irrbb.eve_dv01(cf, curve, swaps) - irrbb.eve_dv01(cf, curve):+.1f} from hedge")
c[1].metric("Worst EVE loss (% Tier 1)", f"{w_e1*100:.1f}%", f"{(w_e1-w_e0)*100:+.1f}pp", delta_color="inverse")
c[2].metric("Worst NII loss (% base)", f"{w_n1*100:.1f}%", f"{(w_n1-w_n0)*100:+.1f}pp", delta_color="inverse")
c[3].metric("Hedge carry (C$MM/yr)", f"{hedge.annual_carry(curve, abs(signed), tenor, signed > 0)*1000 if swaps else 0:,.0f}")
lres = liquidity.lcr(liquidity.load(), lcr_mult)
c[4].metric("LCR under stress", f"{lres['lcr']*100:.0f}%")

ok_e, ok_n = w_e1 <= config.EVE_TARGET, w_n1 <= config.NII_LIMIT
st.info(f"Recommended: {'receive' if rec['receive_fixed'] else 'pay'} fixed {rec['tenor']}y swap, "
        f"C${rec['notional']:.1f}B. Current selection is {'inside' if ok_e and ok_n else 'outside'} limits "
        f"(EVE {config.EVE_TARGET:.0%}, NII {config.NII_LIMIT:.0%}).")

t1, t2, t3, t4, t5 = st.tabs(["Interest rate risk", "Hedge trade-off", "Repricing gap", "Liquidity", "Structural FX"])
with t1:
    a, b = st.columns(2)
    e = eve0[["scenario"]].assign(Unhedged=eve0.delta_eve_pct_tier1 * 100, Hedged=eve1.delta_eve_pct_tier1 * 100).set_index("scenario")
    a.subheader("EVE change (% of Tier 1)"); a.bar_chart(e, stack=False)
    n = nii0[["scenario"]].assign(Unhedged=nii0.delta_nii_pct * 100, Hedged=nii1.delta_nii_pct * 100).set_index("scenario")
    b.subheader("12m NII change (% of base)"); b.bar_chart(n, stack=False)
    k0, k1 = irrbb.key_rate_dv01(cf, curve), irrbb.key_rate_dv01(cf, curve, swaps)
    kr = pd.DataFrame({"Unhedged": k0.dv01_mm.values, "Hedged": k1.dv01_mm.values}, index=[f"{t:g}y" for t in k0.tenor_yrs])
    a.subheader("Key rate DV01 (C$MM per bp)"); a.bar_chart(kr, stack=False)
    b.subheader("Basis risk (12m NII, C$B)"); b.dataframe(irrbb.basis_risk(bs, curve, swaps).round(3), hide_index=True)
    bh = irrbb.basis_history(data.series(rates, "prime"), data.series(rates, "corra"))
    if bh:
        b.line_chart(bh["series"].rename("Prime minus CORRA (bp)"))
with t2:
    st.subheader("Worst EVE loss vs worst NII loss as notional sweeps from pay fixed to receive fixed")
    f = front.pivot_table(index="worst_eve_pct", columns="tenor_yrs", values="worst_nii_pct")
    f.columns = [f"{c}y" for c in f.columns]
    st.line_chart(f.sort_index())
    st.dataframe(table.round(2), hide_index=True)
with t3:
    g = balance_sheet.repricing_gap(bs)
    st.bar_chart(g.set_index("bucket")[["gap_bn", "beta_adj_gap_bn"]], stack=False)
    st.dataframe(g.round(2), hide_index=True)
with t4:
    st.dataframe(liquidity.summary(liquidity.load(), profile).round(1), hide_index=True)
    st.write(f"HQLA after haircuts and caps: C${lres['hqla']:.1f}B. Net cash outflows under this stress: C${lres['net_outflows']:.1f}B.")
with t5:
    st.dataframe(fx.analysis(profile).round(2), hide_index=True)
    st.write(f"Ratio neutral position: leave C${fx.ratio_neutral_unhedged(profile):.1f}B of the USD net investment unhedged.")
