"""dqguard command-line interface.

    dqguard check data.csv [--html report.html] [--json]
    dqguard compare old.csv new.csv [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .checks import analyze
from .compare import compare
from .report import render_compare_text, render_html, render_text


def _load(path: str) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(p)
    if p.suffix.lower() == ".json":
        return pd.read_json(p)
    try:
        return pd.read_csv(p, encoding="utf-8")
    except UnicodeDecodeError:
        return pd.read_csv(p, encoding="latin-1")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dqguard",
        description="Catch data-quality problems before they reach "
                    "your dashboard.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="profile one dataset")
    p_check.add_argument("file")
    p_check.add_argument("--html", metavar="PATH",
                         help="also write a standalone HTML report")
    p_check.add_argument("--json", action="store_true",
                         help="print machine-readable JSON")

    p_cmp = sub.add_parser("compare",
                           help="detect drift between two dataset versions")
    p_cmp.add_argument("old")
    p_cmp.add_argument("new")
    p_cmp.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "check":
        df = _load(args.file)
        result = analyze(df)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(render_text(Path(args.file).name, result))
        if args.html:
            Path(args.html).write_text(
                render_html(Path(args.file).name, result), encoding="utf-8")
            print(f"\nHTML report written to {args.html}")
        # Non-zero exit when quality is poor: usable as a CI gate.
        return 0 if result["quality"]["score"] >= 60 else 1

    old, new = _load(args.old), _load(args.new)
    result = compare(old, new)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(render_compare_text(Path(args.old).name,
                                  Path(args.new).name, result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
