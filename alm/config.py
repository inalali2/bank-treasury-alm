"""Project settings: paths, data series, buckets, regulatory shock sizes and limits."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "inputs"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"
CHARTS = OUTPUTS / "charts"

# Bank of Canada Valet API
VALET = "https://www.bankofcanada.ca/valet"
HISTORY_START = "2015-01-01"

# Government of Canada curve: tenor in years -> candidate Valet series (first one that works is used)
CURVE_SERIES = {
    0.083: ["TB.CDN.30D.MID"],
    0.25: ["TB.CDN.90D.MID"],
    0.5: ["TB.CDN.180D.MID"],
    1.0: ["TB.CDN.1Y.MID"],
    2.0: ["BD.CDN.2YR.DQ.YLD"],
    3.0: ["BD.CDN.3YR.DQ.YLD"],
    5.0: ["BD.CDN.5YR.DQ.YLD"],
    7.0: ["BD.CDN.7YR.DQ.YLD"],
    10.0: ["BD.CDN.10YR.DQ.YLD"],
    30.0: ["BD.CDN.LONG.DQ.YLD"],
}
CORRA_SERIES = ["AVG.INTWO"]        # Canadian Overnight Repo Rate Average
PRIME_SERIES = ["V80691311"]        # Chartered bank prime business rate
POLICY_SERIES = ["V39079"]          # Bank of Canada target for the overnight rate
MIN_CURVE_POINTS = 5

# Repricing buckets: name, lower bound (yrs), upper bound (yrs), midpoint (yrs)
BUCKETS = [
    ("O/N", 0.0, 0.0056, 0.0028),
    ("0-3m", 0.0056, 0.25, 0.125),
    ("3-6m", 0.25, 0.5, 0.375),
    ("6-12m", 0.5, 1.0, 0.75),
    ("1-2y", 1.0, 2.0, 1.5),
    ("2-3y", 2.0, 3.0, 2.5),
    ("3-5y", 3.0, 5.0, 4.0),
    ("5-7y", 5.0, 7.0, 6.0),
    ("7-10y", 7.0, 10.0, 8.5),
    ("10y+", 10.0, 30.0, 15.0),
]
BUCKET_MID = {b[0]: b[3] for b in BUCKETS}
BUCKET_ORDER = [b[0] for b in BUCKETS]

# BCBS IRRBB standardised shock sizes for CAD (basis points)
SHOCK_BP = {"parallel": 200, "short": 300, "long": 150}
SCENARIOS = ["Parallel up", "Parallel down", "Steepener", "Flattener", "Short up", "Short down"]

# Risk appetite
EVE_OUTLIER_LIMIT = 0.15     # supervisory outlier test: EVE loss vs Tier 1 capital
EVE_TARGET = 0.10            # internal EVE limit, inside the 15% supervisory outlier test
NII_LIMIT = 0.15             # internal limit: 12 month NII decline vs base NII
NII_HORIZON = 1.0            # years
BASIS_SHOCK_BP = 25          # CORRA moves vs Prime
KEY_RATE_TENORS = [0.25, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 30.0]

# Hedging
HEDGE_TENORS = [2, 3, 5, 7, 10]
SWAP_SPREAD_BP = 0.0         # swap rate over the Government of Canada par rate

# Liquidity
LCR_MIN = 1.00
LCR_TARGET = 1.20
LCR_STRESS_MULTIPLIER = 1.5  # extra run-off on stressable outflows

# Structural FX
FX_SHOCK = 0.10              # 10% move in USD/CAD
