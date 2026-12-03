"""Command line entry point.

    python -m alm.cli run            # download Bank of Canada data and build every output
    python -m alm.cli run --sample   # offline run on synthetic rates
    python -m alm.cli run --as-of 2024-06-28
    python -m alm.cli discover bond  # search Valet series names
"""
from __future__ import annotations

import argparse
import sys

from . import config, data, pipeline, report


def cmd_run(args) -> int:
    if args.sample:
        print("Using synthetic sample rates (offline).")
        rates = data.sample_history()
        db = config.DATA_PROCESSED / "sample.db"
    else:
        print("Downloading from the Bank of Canada Valet API ...")
        try:
            rates = data.fetch_all()
        except Exception as e:  # noqa: BLE001
            print(f"\nDownload failed: {e}\nTry `python -m alm.cli run --sample` to check the pipeline offline.")
            return 1
        db = config.DATA_PROCESSED / "alm.db"
    data.save(rates, db)
    print(f"Saved {len(rates):,} rate observations to {db.relative_to(config.ROOT)}")

    print("Running ALM analysis (the hedge search takes about 10 seconds) ...")
    r = pipeline.analyze(rates, args.as_of)
    paths = report.write_all(r, args.sample)

    print("\n" + report.summary_table(r).to_string(index=False))
    print("\nKey findings")
    for line in report.memo_lines(r):
        print(" -", line.replace("**", ""))
    print("\nOutputs:")
    for p in paths.values():
        print(" ", p.relative_to(config.ROOT))
    print("  outputs/charts/*.png")
    print("Dashboard: streamlit run dashboard/app.py")
    return 0


def cmd_discover(args) -> int:
    data.discover(args.keyword)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="alm")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build every output")
    r.add_argument("--sample", action="store_true", help="use synthetic rates, no internet needed")
    r.add_argument("--as-of", default=None, help="use the curve on or before this date (YYYY-MM-DD)")
    r.set_defaults(func=cmd_run)
    d = sub.add_parser("discover", help="search Bank of Canada series names")
    d.add_argument("keyword")
    d.set_defaults(func=cmd_discover)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
