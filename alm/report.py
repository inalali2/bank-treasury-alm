"""Charts, Excel workbook, findings memo and a JSON summary."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from openpyxl.styles import Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from . import config  # noqa: E402

BLUE, GREY, RED, GREEN = "#0079C1", "#8C8C8C", "#C0392B", "#2E8B57"


def _save(fig, name):
    config.CHARTS.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(config.CHARTS / name, dpi=130)
    plt.close(fig)


def charts(r: dict) -> None:
    c = r["curves"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for col in config.SCENARIOS:
        ax.plot(c.tenor_yrs, c[col], lw=1.2, label=col)
    ax.plot(c.tenor_yrs, c["Base"], color="black", lw=2.5, label="Base")
    ax.set_xscale("log"); ax.set_xlabel("Tenor (years, log scale)"); ax.set_ylabel("Rate (%)")
    ax.set_title(f"Government of Canada curve, {r['curve_date']:%d %b %Y}, and IRRBB shocks")
    ax.legend(fontsize=8, ncol=2); ax.grid(alpha=0.3)
    _save(fig, "01_curve_scenarios.png")

    g = r["gap"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(g.bucket, g.gap_bn, color=[BLUE if v >= 0 else RED for v in g.gap_bn], label="Gap")
    ax.plot(g.bucket, g.cumulative_gap_bn, color="black", marker="o", label="Cumulative gap")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("C$ billions"); ax.set_title("Repricing gap: rate sensitive assets minus liabilities")
    ax.legend(); ax.grid(axis="y", alpha=0.3)
    _save(fig, "02_repricing_gap.png")

    e, eh = r["eve"], r["eve_hedged"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(e))
    ax.bar([i - 0.2 for i in x], e.delta_eve_pct_tier1 * 100, 0.4, color=GREY, label="Unhedged")
    ax.bar([i + 0.2 for i in x], eh.delta_eve_pct_tier1 * 100, 0.4, color=BLUE, label="With recommended swap")
    ax.axhline(-config.EVE_TARGET * 100, color=RED, ls="--", lw=1, label=f"Internal limit (-{config.EVE_TARGET:.0%})")
    ax.axhline(-config.EVE_OUTLIER_LIMIT * 100, color=RED, lw=1, label=f"Outlier test (-{config.EVE_OUTLIER_LIMIT:.0%})")
    ax.set_xticks(list(x)); ax.set_xticklabels(e.scenario, rotation=20)
    ax.set_ylabel("% of Tier 1 capital"); ax.set_title("Change in economic value of equity by scenario")
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.3)
    _save(fig, "03_eve_scenarios.png")

    n, nh = r["nii"], r["nii_hedged"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([i - 0.2 for i in x], n.delta_nii_pct * 100, 0.4, color=GREY, label="Unhedged")
    ax.bar([i + 0.2 for i in x], nh.delta_nii_pct * 100, 0.4, color=BLUE, label="With recommended swap")
    ax.axhline(-config.NII_LIMIT * 100, color=RED, ls="--", lw=1, label=f"Internal limit (-{config.NII_LIMIT:.0%})")
    ax.set_xticks(list(x)); ax.set_xticklabels(n.scenario, rotation=20)
    ax.set_ylabel("% of base NII"); ax.set_title("12 month net interest income sensitivity")
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.3)
    _save(fig, "04_nii_scenarios.png")

    k, kh = r["key_rate"], r["key_rate_hedged"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    lab = [f"{t:g}y" for t in k.tenor_yrs]
    xs = range(len(k))
    ax.bar([i - 0.2 for i in xs], k.dv01_mm, 0.4, color=GREY, label="Unhedged")
    ax.bar([i + 0.2 for i in xs], kh.dv01_mm, 0.4, color=BLUE, label="With recommended swap")
    ax.set_xticks(list(xs)); ax.set_xticklabels(lab); ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("C$ millions per 1bp"); ax.set_title("Key rate DV01 of EVE: where the mismatch sits")
    ax.legend(); ax.grid(axis="y", alpha=0.3)
    _save(fig, "05_key_rate_dv01.png")

    f = r["frontier"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for t, grp in f.groupby("tenor_yrs"):
        ax.plot(grp.worst_eve_pct, grp.worst_nii_pct, lw=1.3, label=f"{t}y swap")
    ax.scatter([r["hedge_table"].worst_eve_before_pct.iloc[0]], [r["hedge_table"].worst_nii_before_pct.iloc[0]],
               color="black", zorder=5, label="No hedge")
    best = r["hedge_table"].set_index("tenor_yrs").loc[r["hedge"]["tenor"]]
    ax.scatter([best.worst_eve_after_pct], [best.worst_nii_after_pct], color=RED, s=60, zorder=6, label="Recommended")
    ax.axvline(config.EVE_TARGET * 100, color=RED, ls="--", lw=1); ax.axhline(config.NII_LIMIT * 100, color=RED, ls="--", lw=1)
    ax.set_xlim(0, max(25, config.EVE_TARGET * 250)); ax.set_ylim(0, max(30, config.NII_LIMIT * 250))
    ax.set_xlabel("Worst EVE loss (% of Tier 1)"); ax.set_ylabel("Worst 12m NII loss (% of base NII)")
    ax.set_title("Hedge trade-off: each line sweeps swap notional from pay fixed to receive fixed")
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    _save(fig, "06_hedge_frontier.png")

    lc = r["lcr"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(lc.case, lc.lcr_pct, color=[BLUE, GREY])
    ax.axhline(config.LCR_MIN * 100, color=RED, lw=1, label="Regulatory minimum 100%")
    ax.axhline(config.LCR_TARGET * 100, color=RED, ls="--", lw=1, label=f"Internal target {config.LCR_TARGET:.0%}")
    for i, v in enumerate(lc.lcr_pct):
        ax.text(i, v + 2, f"{v:.0f}%", ha="center")
    ax.set_ylabel("LCR (%)"); ax.set_title("Liquidity Coverage Ratio"); ax.legend(fontsize=8)
    _save(fig, "07_lcr.png")

    bh = r.get("basis_history")
    if bh:
        fig, ax = plt.subplots(figsize=(8, 3.5))
        bh["series"].plot(ax=ax, color=BLUE, lw=1)
        ax.set_ylabel("bp"); ax.set_title("Prime minus CORRA spread (basis)"); ax.grid(alpha=0.3)
        _save(fig, "08_basis_history.png")


def excel(r: dict, path: Path) -> None:
    sheets = {
        "Summary": summary_table(r),
        "Curve and shocks": r["curves"],
        "Repricing gap": r["gap"],
        "EVE": r["eve"].merge(r["eve_hedged"], on="scenario", suffixes=("_unhedged", "_hedged")),
        "NII": r["nii"].merge(r["nii_hedged"], on="scenario", suffixes=("_unhedged", "_hedged")),
        "Key rate DV01": r["key_rate"].merge(r["key_rate_hedged"], on="tenor_yrs", suffixes=("_unhedged", "_hedged")),
        "Hedge options": r["hedge_table"],
        "Basis risk": r["basis"],
        "LCR": r["lcr"],
        "Structural FX": r["fx"],
        "Balance sheet": r["balance_sheet"].drop(columns=["sign", "coupon"]),
    }
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.book[name]
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", start_color="0079C1")
            for i, col in enumerate(df.columns, 1):
                width = max(len(str(col)), *(len(f"{v:.2f}" if isinstance(v, float) else str(v)) for v in df[col].head(50))) + 2
                ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
                if pd.api.types.is_float_dtype(df[col]):
                    for cell in ws[get_column_letter(i)][1:]:
                        cell.number_format = "0.00"
            ws.freeze_panes = "A2"


def summary_table(r: dict) -> pd.DataFrame:
    h, ht = r["hedge"], r["hedge_table"].set_index("tenor_yrs").loc[r["hedge"]["tenor"]]
    lc = r["lcr"]
    fxr = r["fx"].set_index("case")
    rows = [
        ("Curve date", f"{r['curve_date']:%Y-%m-%d}"),
        ("Total assets (C$B)", f"{r['totals']['assets']:,.0f}"),
        ("Base NII, 12 months (C$B)", f"{r['nii_base_bn']:.2f}"),
        ("EVE DV01, unhedged (C$MM per bp)", f"{r['eve_dv01_mm']:.1f}"),
        ("Worst EVE loss, unhedged (% Tier 1)", f"{ht.worst_eve_before_pct:.1f}"),
        ("Worst NII loss, unhedged (% base NII)", f"{ht.worst_nii_before_pct:.1f}"),
        ("Recommended hedge", f"{ht.direction} {h['tenor']}y swap, C${h['notional']:.1f}B at {h['fixed_rate']*100:.2f}%"),
        ("Worst EVE loss, hedged (% Tier 1)", f"{ht.worst_eve_after_pct:.1f}"),
        ("Worst NII loss, hedged (% base NII)", f"{ht.worst_nii_after_pct:.1f}"),
        ("Hedge first year carry (C$MM)", f"{ht.annual_carry_mm:,.0f}"),
        ("LCR base / stress (%)", f"{lc.lcr_pct.iloc[0]:.0f} / {lc.lcr_pct.iloc[1]:.0f}"),
        ("CET1 move for USD +10%, current hedge (bp)", f"{fxr.loc['Current hedge','cet1_change_usd_up_bp']:.1f}"),
        ("Ratio neutral unhedged USD (C$B)", f"{r['fx_neutral_unhedged_bn']:.1f}"),
    ]
    return pd.DataFrame(rows, columns=["metric", "value"])


def _chg(bn: float) -> str:
    return f"{'falls' if bn < 0 else 'rises'} by C${abs(bn)*1000:,.0f}MM"


def memo_lines(r: dict) -> list[str]:
    p = r["profile"]
    ht = r["hedge_table"].set_index("tenor_yrs")
    h = r["hedge"]
    best = ht.loc[h["tenor"]]
    e, n = r["eve"].set_index("scenario"), r["nii"].set_index("scenario")
    worst_e = e.delta_eve_pct_tier1.idxmin()
    worst_n = n.delta_nii_pct.idxmin()
    kr = r["key_rate"].set_index("tenor_yrs").dv01_mm
    g = r["gap"]
    lines = []
    lines.append(
        f"**Rate position.** EVE falls by C${r['eve_dv01_mm']*-1:,.1f}MM for every 1bp rise in rates"
        if r["eve_dv01_mm"] < 0 else
        f"**Rate position.** EVE rises by C${r['eve_dv01_mm']:,.1f}MM for every 1bp rise in rates")
    lines[-1] += (f". The worst EVE scenario is {worst_e}, a loss of {-e.loc[worst_e,'delta_eve_pct_tier1']*100:.1f}% of Tier 1 capital "
                  f"(internal limit {config.EVE_TARGET:.0%}, supervisory outlier test {config.EVE_OUTLIER_LIMIT:.0%}).")
    lines.append(f"**Where the mismatch sits.** The largest key rate exposure is at {kr.abs().idxmax():g} years "
                 f"({kr.loc[kr.abs().idxmax()]:+.1f}MM per bp). The repricing gap is largest in the "
                 f"{g.loc[g.gap_bn.abs().idxmax(),'bucket']} bucket ({g.gap_bn.abs().max():.0f}B).")
    lines.append(f"**Earnings.** 12 month NII is most exposed to {worst_n}: a loss of {-n.loc[worst_n,'delta_nii_pct']*100:.1f}% of base NII "
                 f"(C${-n.loc[worst_n,'delta_nii_bn']:.2f}B), against an internal limit of {config.NII_LIMIT:.0%}. "
                 "Floating rate loans reprice faster than deposits, so income falls when rates fall even though value falls when rates rise.")
    if h["notional"] > 0:
        lines.append(f"**Recommended hedge.** {best.direction} a {h['tenor']} year swap, C${h['notional']:.1f}B notional at "
                     f"{h['fixed_rate']*100:.2f}%. Worst EVE loss moves from {best.worst_eve_before_pct:.1f}% to "
                     f"{best.worst_eve_after_pct:.1f}% of Tier 1 and worst NII loss from {best.worst_nii_before_pct:.1f}% to "
                     f"{best.worst_nii_after_pct:.1f}%. First year carry is C${best.annual_carry_mm:,.0f}MM.")
        others = ht.drop(index=h["tenor"])
        if len(others):
            lines.append("**Why this tenor.** " + "; ".join(
                f"{t}y: {'inside' if o.within_limits else 'outside'} limits, carry C${o.annual_carry_mm:,.0f}MM"
                for t, o in others.iterrows()) + ". A shorter swap gives the same income protection with less added duration.")
    else:
        lines.append("**Hedge.** The balance sheet is inside both limits with no swap, so no hedge is recommended.")
    b = r["basis"]
    lines.append(f"**Basis risk.** If CORRA linked funding costs rise {config.BASIS_SHOCK_BP}bp while Prime stays put, NII {_chg(b.delta_nii_bn.iloc[0])}; "
                 f"if Prime falls {config.BASIS_SHOCK_BP}bp with CORRA flat, NII {_chg(b.delta_nii_bn.iloc[1])}.")
    bh = r.get("basis_history")
    if bh:
        lines[-1] += (f" Over {bh['start'][:4]} to {bh['end'][:4]} the Prime minus CORRA spread averaged {bh['mean_bp']:.0f}bp "
                      f"and ranged from {bh['min_bp']:.0f}bp to {bh['max_bp']:.0f}bp.")
    lc = r["lcr"]
    lines.append(f"**Liquidity.** LCR is {lc.lcr_pct.iloc[0]:.0f}% in the base case and {lc.lcr_pct.iloc[1]:.0f}% when run-off rates rise "
                 f"{config.LCR_STRESS_MULTIPLIER}x. " + (
                     f"Holding the {config.LCR_TARGET:.0%} target in stress needs C${lc.additional_hqla_for_target_bn.iloc[1]:.1f}B more Level 1 HQLA, "
                     f"costing about C${lc.carry_cost_of_addition_mm.iloc[1]:,.0f}MM a year in negative carry."
                     if lc.additional_hqla_for_target_bn.iloc[1] > 0 else "The target holds in stress."))
    fxr = r["fx"].set_index("case")
    lines.append(f"**Structural FX.** With C${p['usd_net_investment_hedged_bn']:.0f}B of the C${p['usd_net_investment_bn']:.0f}B USD net investment hedged, "
                 f"a 10% USD rise moves the CET1 ratio by {fxr.loc['Current hedge','cet1_change_usd_up_bp']:+.1f}bp. Leaving "
                 f"C${r['fx_neutral_unhedged_bn']:.1f}B unhedged keeps the ratio steady, because capital and RWA then move by the same percentage.")
    return lines


def memo(r: dict, path: Path, sample: bool) -> None:
    banner = "> **SAMPLE DATA: synthetic rates that only show the format.**\n\n" if sample else ""
    md = [
        "# Bank Treasury ALM Report: Interest Rate, Liquidity and FX Risk", "",
        banner + f"Curve: Government of Canada, {r['curve_date']:%d %B %Y} (Bank of Canada). "
        "Balance sheet: illustrative C$1.0T Canadian bank (inputs/balance_sheet.csv). "
        "Scenarios: BCBS IRRBB standardised shocks for CAD (200bp parallel, 300bp short, 150bp long).", "",
        "## Key findings", "", *[f"- {l}" for l in memo_lines(r)], "",
        "## Summary", "", summary_table(r).to_markdown(index=False), "",
        "## Hedge options by tenor", "",
        r["hedge_table"].round(2).to_markdown(index=False), "",
        "## Charts", "",
        *[f"![{n}](charts/{n}.png)" for n in ["01_curve_scenarios", "02_repricing_gap", "03_eve_scenarios",
                                             "04_nii_scenarios", "05_key_rate_dv01", "06_hedge_frontier", "07_lcr"]],
        *(["![basis](charts/08_basis_history.png)"] if r.get("basis_history") else []), "",
        "## Method notes", "",
        "- Constant balance sheet: maturing positions are replaced like for like.",
        "- Par yields are used as zero rates; one curve discounts all cash flows and prices swaps.",
        "- Core non-maturity deposits are slotted over 1 to 5 years; non-core deposits reprice overnight with a 0.4 beta.",
        "- Post-shock rates are floored per BCBS (-100bp at the short end, rising 5bp a year).",
        "- LCR factors follow the Basel III standard; the balance sheet and LCR inputs are illustrative, not any bank's actual figures.",
    ]
    path.write_text("\n".join(md))


def write_all(r: dict, sample: bool) -> dict:
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    charts(r)
    suffix = "_sample" if sample else ""
    xlsx = config.OUTPUTS / f"alm_report{suffix}.xlsx"
    md = config.OUTPUTS / f"alm_memo{suffix}.md"
    excel(r, xlsx)
    memo(r, md, sample)
    js = config.OUTPUTS / f"summary{suffix}.json"
    js.write_text(json.dumps(dict(summary_table(r).values), indent=2))
    return {"excel": xlsx, "memo": md, "json": js}
