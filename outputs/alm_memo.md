# Bank Treasury ALM Report: Interest Rate, Liquidity and FX Risk

Curve: Government of Canada, 01 December 2026 (Bank of Canada). Balance sheet: illustrative C$1.0T Canadian bank (inputs/balance_sheet.csv). Scenarios: BCBS IRRBB standardised shocks for CAD (200bp parallel, 300bp short, 150bp long).

## Key findings

- **Rate position.** EVE falls by C$18.6MM for every 1bp rise in rates. The worst EVE scenario is Parallel up, a loss of 6.0% of Tier 1 capital (internal limit 10%, supervisory outlier test 15%).
- **Where the mismatch sits.** The largest key rate exposure is at 3 years (-10.1MM per bp). The repricing gap is largest in the 3-5y bucket (81B).
- **Earnings.** 12 month NII is most exposed to Short down: a loss of 21.7% of base NII (C$4.96B), against an internal limit of 15%. Floating rate loans reprice faster than deposits, so income falls when rates fall even though value falls when rates rise.
- **Recommended hedge.** Receive fixed a 2 year swap, C$63.7B notional at 3.39%. Worst EVE loss moves from 6.0% to 9.9% of Tier 1 and worst NII loss from 21.7% to 14.8%. First year carry is C$386MM.
- **Why this tenor.** 3y: outside limits, carry C$370MM; 5y: outside limits, carry C$309MM; 7y: outside limits, carry C$272MM; 10y: outside limits, carry C$257MM. A shorter swap gives the same income protection with less added duration.
- **Basis risk.** If CORRA linked funding costs rise 25bp while Prime stays put, NII falls by C$393MM; if Prime falls 25bp with CORRA flat, NII falls by C$773MM. Over 2015 to 2026 the Prime minus CORRA spread averaged 220bp and ranged from 123bp to 280bp.
- **Liquidity.** LCR is 148% in the base case and 106% when run-off rates rise 1.5x. Holding the 120% target in stress needs C$27.1B more Level 1 HQLA, costing about C$434MM a year in negative carry.
- **Structural FX.** With C$15B of the C$30B USD net investment hedged, a 10% USD rise moves the CET1 ratio by -10.8bp. Leaving C$19.5B unhedged keeps the ratio steady, because capital and RWA then move by the same percentage.

## Summary

| metric                                     | value                                   |
|:-------------------------------------------|:----------------------------------------|
| Curve date                                 | 2026-12-01                              |
| Total assets (C$B)                         | 1,000                                   |
| Base NII, 12 months (C$B)                  | 22.87                                   |
| EVE DV01, unhedged (C$MM per bp)           | -18.6                                   |
| Worst EVE loss, unhedged (% Tier 1)        | 6.0                                     |
| Worst NII loss, unhedged (% base NII)      | 21.7                                    |
| Recommended hedge                          | Receive fixed 2y swap, C$63.7B at 3.39% |
| Worst EVE loss, hedged (% Tier 1)          | 9.9                                     |
| Worst NII loss, hedged (% base NII)        | 14.8                                    |
| Hedge first year carry (C$MM)              | 386                                     |
| LCR base / stress (%)                      | 148 / 106                               |
| CET1 move for USD +10%, current hedge (bp) | -10.8                                   |
| Ratio neutral unhedged USD (C$B)           | 19.5                                    |

## Hedge options by tenor

|   tenor_yrs | direction     |   swap_rate_pct |   notional_bn |   worst_eve_before_pct |   worst_eve_after_pct |   worst_nii_before_pct |   worst_nii_after_pct | within_limits   |   annual_carry_mm |   eve_dv01_after_mm |
|------------:|:--------------|----------------:|--------------:|-----------------------:|----------------------:|-----------------------:|----------------------:|:----------------|------------------:|--------------------:|
|           2 | Receive fixed |            3.39 |         63.71 |                   5.95 |                  9.88 |                  21.69 |                 14.82 | True            |            386.21 |              -30.77 |
|           3 | Receive fixed |            3.47 |         53.24 |                   5.95 |                 10.74 |                  21.69 |                 15.95 | False           |            369.62 |              -33.57 |
|           5 | Receive fixed |            3.55 |         40    |                   5.95 |                 11.63 |                  21.69 |                 17.38 | False           |            308.77 |              -36.67 |
|           7 | Receive fixed |            3.62 |         32.5  |                   5.95 |                 12.08 |                  21.69 |                 18.19 | False           |            272.23 |              -38.42 |
|          10 | Receive fixed |            3.76 |         26.25 |                   5.95 |                 12.46 |                  21.69 |                 18.86 | False           |            257.14 |              -40.16 |

## Charts

![01_curve_scenarios](charts/01_curve_scenarios.png)
![02_repricing_gap](charts/02_repricing_gap.png)
![03_eve_scenarios](charts/03_eve_scenarios.png)
![04_nii_scenarios](charts/04_nii_scenarios.png)
![05_key_rate_dv01](charts/05_key_rate_dv01.png)
![06_hedge_frontier](charts/06_hedge_frontier.png)
![07_lcr](charts/07_lcr.png)
![basis](charts/08_basis_history.png)

## Method notes

- Constant balance sheet: maturing positions are replaced like for like.
- Par yields are used as zero rates; one curve discounts all cash flows and prices swaps.
- Core non-maturity deposits are slotted over 1 to 5 years; non-core deposits reprice overnight with a 0.4 beta.
- Post-shock rates are floored per BCBS (-100bp at the short end, rising 5bp a year).
- LCR factors follow the Basel III standard; the balance sheet and LCR inputs are illustrative, not any bank's actual figures.