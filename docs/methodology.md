# Methodology

## Curve

Government of Canada yields from the Bank of Canada (T-bills at 1, 3, 6 and 12 months; benchmark bonds at 2, 3, 5, 7, 10 years and long). The latest date with at least five tenors is used. Rates are interpolated linearly and held flat beyond the ends. Discount factor: DF(t) = (1 + r(t))^-t.

## Shock scenarios (BCBS IRRBB, CAD)

Parallel P = 200bp, short S = 300bp, long L = 150bp.

| Scenario | Shift at tenor t |
|---|---|
| Parallel up / down | +P / -P |
| Short up / down | ±S·e^(-t/4) |
| Steepener | -0.65·S·e^(-t/4) + 0.9·L·(1 - e^(-t/4)) |
| Flattener | +0.8·S·e^(-t/4) - 0.6·L·(1 - e^(-t/4)) |

Post-shock floor: -100bp at t = 0, rising 5bp a year to 0% at 20 years. If today's rate is already below the floor, today's rate is the floor.

## Repricing gap

For each bucket: rate sensitive assets minus rate sensitive liabilities. The beta adjusted gap counts each balance at its pass-through beta.

## EVE

Each rate sensitive position pays annual coupons back from its repricing date (bucket midpoint) and returns principal at that date. Assets are positive, liabilities negative, equity and non-rate items excluded. EVE = Σ CF·DF(t). ΔEVE = EVE(shocked) - EVE(base), reported as a share of Tier 1 capital. Supervisory outlier test: 15%. Internal limit: 10%.

## NII

12 month horizon, constant balance sheet. A position repricing at time t ≤ 1 earns:

ΔNII = sign × balance × beta × Δr(reprice tenor) × (1 - t)

where Δr is read at the tenor of the rate it reprices to. Internal limit: 15% of base NII in the worst scenario.

## Key rate DV01

1bp triangular bumps centred on 0.25, 1, 2, 3, 5, 7, 10 and 30 years. The bumps add up to a 1bp parallel shift, so the key rate DV01s add up to total DV01.

## Basis risk

CORRA linked balances shifted +25bp with Prime flat, and Prime -25bp with CORRA flat. The Prime minus CORRA spread history comes from the Bank of Canada.

## Swaps and hedge search

Par swap rate K = (1 - DF(T)) / Σ DF(i), i = 1..T. Receive fixed value = N·K·Σ DF(i) - N·(1 - DF(T)). The floating leg resets quarterly and enters NII at the 3 month rate change.

For each tenor, the search sweeps signed notional from pay fixed to receive fixed and records the worst EVE loss and worst NII loss across the six scenarios. Among notionals inside both limits it picks the highest first year carry (fixed rate minus the 3 month rate). If none is inside, it picks the one closest to the limits.

## LCR

HQLA: Level 1 at 100%, Level 2A at 85%, Level 2B at 50%. Level 2 at most 40% of HQLA, Level 2B at most 15%. Net cash outflows = outflows - min(inflows, 75% of outflows). Stress multiplies run-off on deposits and facilities by 1.5 (capped at 100%). Cost of extra HQLA = amount × (marginal funding cost - HQLA yield).

## Structural FX

CET1 ratio after a USD move s: (CET1 + U·s) / (RWA + RWA_USD·s), where U is the unhedged USD net investment. The ratio does not move when U = CET1 × RWA_USD / RWA.
