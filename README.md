# Bank Treasury ALM: Interest Rate, Liquidity and FX Risk

A treasury desk manages a bank's structural balance sheet: the interest rate risk created when loans and deposits reprice at different times, the liquidity buffer that must survive a run, and the FX exposure from foreign operations. This project models all three for an illustrative C$1.0 trillion Canadian bank, using the live Government of Canada yield curve from the Bank of Canada.

It answers four questions a treasury analyst gets asked:

1. **How exposed is the bank to rate moves?** Repricing gap, 12 month NII sensitivity, EVE sensitivity under the six BCBS IRRBB shock scenarios, and key rate DV01 by tenor.
2. **What is the cheapest hedge that keeps us inside limits?** A search over pay fixed and receive fixed swaps at 2, 3, 5, 7 and 10 years, scored against an EVE limit and an NII limit, ranked by carry.
3. **Do we hold enough liquidity, and what does extra HQLA cost?** Liquidity Coverage Ratio with Basel haircuts and caps, a run-off stress, and the negative carry of topping up the supplemental liquidity portfolio.
4. **How should we hedge structural FX?** The share of the USD net investment to leave unhedged so the CET1 ratio does not move when USD/CAD does.

![Hedge trade-off](outputs/charts/06_hedge_frontier.png)

## What it found (sample run)

Run `python -m alm.cli run` and the memo in `outputs/alm_memo.md` is rewritten from live data. On the bundled sample data:

- The bank loses value when rates rise (EVE DV01 of about -C$19MM per bp; the 3 year point holds the biggest mismatch), but loses **income** when rates fall, because Prime linked loans reprice faster than deposits. A 300bp short rate cut takes about 22% off 12 month NII, beyond the 15% limit.
- Hedging one side worsens the other. The search finds that a **2 year receive fixed swap** fixes NII while keeping EVE inside its 10% limit; longer swaps add too much duration for the same income protection. The trade-off chart above shows why.
- LCR is 148%, but falls to 106% if deposit run-off is 1.5x the Basel rates. Holding a 120% target in that stress needs about C$27B more Level 1 HQLA, at roughly C$430MM a year of negative carry.
- Leaving C$19.5B of the C$30B USD net investment unhedged makes the CET1 ratio insensitive to USD/CAD.

## How it works

```
Bank of Canada Valet API ──> SQLite (alm.db) ──> Government of Canada curve (T-bills, 2y to 30y)
  GoC curve, CORRA, Prime,                         │
  policy rate                                      ├─> IRRBB: 6 BCBS scenarios with post-shock floor
                                                   │      ├─ EVE: discounted repricing cash flows
inputs/balance_sheet.csv ──────────────────────────┤      ├─ NII: 12 month, deposit betas, repricing tenor
inputs/lcr.csv                                     │      ├─ Key rate DV01, Prime vs CORRA basis risk
inputs/bank_profile.json                           │      └─ Swap hedge search (EVE and NII limits, carry)
                                                   ├─> LCR: HQLA haircuts and caps, inflow cap, stress
                                                   └─> Structural FX: CET1 ratio neutral hedge
                                                          │
                              memo, Excel workbook, charts, JSON summary, Streamlit dashboard
```

| File | What's inside |
|---|---|
| `alm/curve.py` | Yield curve, BCBS shock shapes (parallel, short, long, steepener, flattener), post-shock floor, key rate bumps |
| `alm/balance_sheet.py` | Loads and checks the balance sheet, builds the repricing gap |
| `alm/irrbb.py` | Cash flows, EVE, NII, DV01, key rate DV01, swap pricing, basis risk |
| `alm/hedge.py` | Hedge search and EVE vs NII trade-off frontier |
| `alm/liquidity.py` | LCR, Level 2 caps, stress, cost of additional HQLA |
| `alm/fx.py` | Structural FX and the CET1 ratio neutral hedge |
| `alm/data.py` | Bank of Canada Valet client, SQLite store, offline sample data |
| `alm/report.py` | Charts, Excel workbook, generated memo |
| `dashboard/app.py` | Streamlit dashboard with sliders for shock size, deposit beta, stress and swap notional |
| `docs/methodology.md` | Formulas and assumptions |
| `tests/` | 22 tests, run in CI |

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m alm.cli run              # live Bank of Canada data
python -m alm.cli run --sample     # offline, synthetic rates
python -m alm.cli run --as-of 2023-10-31   # any past curve date
streamlit run dashboard/app.py
pytest
```

If the Bank of Canada renames a series, `python -m alm.cli discover bond` lists the current names; update `alm/config.py`.

## Key design choices

- **Two limits, not one.** Most simple ALM models hedge EVE only. Real treasury teams manage value and earnings together, and they often conflict, so the hedge search scores both and shows the frontier.
- **Deposits modelled by behaviour.** Core non-maturity deposits are spread over 1 to 5 years, and non-core balances pass through only 40% of a rate move (beta 0.4). Change these in `inputs/balance_sheet.csv` and see the hedge change.
- **Repricing tenor.** A 5 year mortgage that renews this year reprices to the new 5 year rate, not the overnight rate, so NII under a steepener or flattener depends on the right point of the curve.
- **Regulatory scenarios.** BCBS IRRBB standardised shocks for CAD (200bp parallel, 300bp short, 150bp long), with the post-shock rate floor.
- **Inputs are editable.** Every balance, rate, beta and LCR factor sits in a CSV or JSON file, so the model can be pointed at a real bank's annual report figures.

## Limitations

- The balance sheet and LCR inputs are illustrative, sized like a large Canadian bank. They are not any bank's reported figures.
- Par yields stand in for zero rates, and one curve both discounts cash flows and prices swaps.
- Constant balance sheet: maturing positions are replaced like for like, with no new business or prepayment model.
- Hedge accounting, convexity of mortgage prepayments and NSFR are out of scope.

## Data

Bank of Canada Valet API: Government of Canada treasury bill and benchmark bond yields, CORRA, the chartered bank prime rate, and the policy rate target. Free, no API key.
