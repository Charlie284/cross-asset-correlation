from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import REGISTRY
from .data import DataAccessError, load_registry_series, validate_user_csv
from .report import generate_report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="crossasset", description="Local cross-asset correlation research CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("download", help="download and cache configured public series")
    p.add_argument("--refresh", action="store_true", help="download even when a cache exists")
    p.add_argument("--cache-dir", default="data/raw")

    p = sub.add_parser("report", help="generate CSVs, interactive HTML charts, and a markdown report")
    p.add_argument("--out", default="reports/latest")
    p.add_argument("--demo", action="store_true", help="generate synthetic data without network or market cache")
    p.add_argument("--cache-dir", default="data/raw")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--method", choices=["pearson", "spearman"], default="pearson")
    p.add_argument("--window", type=int, default=63)
    p.add_argument("--min-periods", type=int, default=30)
    p.add_argument("--start")
    p.add_argument("--end")

    p = sub.add_parser("validate-csv", help="validate user import CSV schema: date,value")
    p.add_argument("csv")

    p = sub.add_parser("smoke", help="end-to-end offline real-data smoke check using cached public data")
    p.add_argument("--out", default="reports/smoke")
    p.add_argument("--cache-dir", default="data/raw")

    p = sub.add_parser("dashboard", help="print the local dashboard command")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--demo", action="store_true", help="print the offline synthetic dashboard command")

    args = parser.parse_args(argv)
    try:
        if args.command == "download":
            frames, meta = load_registry_series(REGISTRY, cache_dir=args.cache_dir, refresh=args.refresh)
            for key, frame in frames.items():
                clean = frame.dropna(subset=["value"])
                print(f"{key}: {len(clean)} observations, {clean.date.min().date()} to {clean.date.max().date()}")
            if "_errors" in meta:
                print("warnings:", "; ".join(meta["_errors"]["errors"]), file=sys.stderr)
            return 0
        if args.command == "report":
            result = generate_report(
                args.out,
                cache_dir=args.cache_dir,
                refresh=args.refresh,
                offline=args.offline,
                method=args.method,
                window=args.window,
                min_periods=args.min_periods,
                start=args.start,
                end=args.end,
                demo=args.demo,
            )
            if args.demo:
                print("Synthetic demo; no market observations used.")
            print(f"report written: {Path(result['out_dir']).resolve()}")
            print(f"series={len(result['series'])} rows={result['rows']} asof={result['asof_date']}")
            print(f"highest={result['strongest']} lowest={result['weakest']}")
            return 0
        if args.command == "validate-csv":
            frame = validate_user_csv(args.csv)
            print(f"valid: {len(frame)} rows, {frame.date.min().date()} to {frame.date.max().date()}")
            return 0
        if args.command == "smoke":
            result = generate_report(args.out, cache_dir=args.cache_dir, offline=True, start="2015-01-01")
            required = {"equities", "fx", "rates", "commodities"}
            groups = {REGISTRY[key].group for key in result["series"]}
            missing_groups = required - groups
            if missing_groups:
                raise ValueError(f"smoke failed: missing groups {sorted(missing_groups)}")
            if result["rows"] < 1000:
                raise ValueError(f"smoke failed: only {result['rows']} aligned rows")
            strongest = result["strongest"]
            if strongest["pair"] is None or strongest["observations"] < 1000:
                raise ValueError(f"smoke failed: insufficient strongest-pair evidence {strongest}")
            for name in ["REPORT.md", "asof_heatmap.html", "rolling_pair_chart.html", "rolling_correlations.csv", "predeclared_regime_comparison.csv"]:
                path = Path(args.out) / name
                if not path.exists() or path.stat().st_size == 0:
                    raise ValueError(f"smoke failed: missing/empty {path}")
            print("END-TO-END REAL-DATA SMOKE: PASS")
            print(f"groups={sorted(groups)} rows={result['rows']} series={len(result['series'])} asof={result['asof_date']}")
            print(f"highest={strongest} lowest={result['weakest']}")
            print(f"report={Path(args.out).resolve()}")
            return 0
        if args.command == "dashboard":
            flag = " -- --demo" if args.demo else " -- --offline" if args.offline else ""
            print(f"Run: .venv/bin/streamlit run app.py{flag}")
            return 0
    except (DataAccessError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
