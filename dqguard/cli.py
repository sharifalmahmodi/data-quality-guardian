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
from .gate import compare_rules
from .report import render_compare_text, render_html, render_text
from .rules import (RulesContractError, check_referential,
                    check_rules, load_rules)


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
    p_check.add_argument("--rules", metavar="PATH",
                         help="YAML/JSON file with custom validation rules")

    p_ref = sub.add_parser(
        "ref", help="find orphan foreign keys between two tables")
    p_ref.add_argument("child")
    p_ref.add_argument("child_key")
    p_ref.add_argument("parent")
    p_ref.add_argument("parent_key")
    p_ref.add_argument("--json", action="store_true")

    p_cmp = sub.add_parser("compare",
                           help="detect drift between two dataset versions")
    p_cmp.add_argument("old")
    p_cmp.add_argument("new")
    p_cmp.add_argument("--json", action="store_true")

    p_gate = sub.add_parser(
        "gate", help="fail if candidate rules protect less than baseline")
    p_gate.add_argument("--baseline", required=True,
                        help="baseline rules file (YAML/JSON)")
    p_gate.add_argument("--candidate", required=True,
                        help="candidate rules file (YAML/JSON)")
    p_gate.add_argument("--allow-weakening", action="store_true",
                        help="report weakenings as warnings, exit 0")
    p_gate.add_argument("--format", choices=["text", "json"],
                        default="text")

    args = parser.parse_args(argv)

    if args.command == "ref":
        result = check_referential(_load(args.child), args.child_key,
                                   _load(args.parent), args.parent_key)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(f"Orphan keys {args.child_key} -> {args.parent_key}: "
                  f"{result['orphans']:,} ({result['orphan_pct']}%)")
            if result["examples"]:
                print(f"Examples: {result['examples']}")
        return 0 if result["orphans"] == 0 else 1

    if args.command == "check":
        df = _load(args.file)
        result = analyze(df)
        violations = []
        if args.rules:
            try:
                violations = check_rules(df, load_rules(args.rules))
            except RulesContractError as exc:
                print(f"Invalid rules file: {exc}", file=sys.stderr)
                return 2
            result["rule_violations"] = violations
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(render_text(Path(args.file).name, result))
            if args.rules:
                if violations:
                    print("\nRule violations:")
                    for v in violations:
                        print(f"  {v['column']} [{v['rule']}]: "
                              f"{v['violations']:,} rows"
                              + (f" e.g. {v['examples']}"
                                 if v["examples"] else ""))
                else:
                    print("\nAll custom rules passed.")
        if args.html:
            Path(args.html).write_text(
                render_html(Path(args.file).name, result), encoding="utf-8")
            print(f"\nHTML report written to {args.html}")
        # Non-zero exit when quality is poor: usable as a CI gate.
        ok = result["quality"]["score"] >= 60 and not violations
        return 0 if ok else 1

    if args.command == "gate":
        try:
            result = compare_rules(load_rules(args.baseline),
                                   load_rules(args.candidate))
        except (RulesContractError, FileNotFoundError, OSError) as exc:
            print(f"Invalid rules file: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(result, indent=2))
        else:
            for item in result["strengthenings"]:
                print(f"  strengthened: {item}")
            for item in result["weakenings"]:
                print(f"  WEAKENED: {item}")
            if result["passed"]:
                print("Rules gate PASS: candidate protects at least as "
                      "much as baseline.")
            elif args.allow_weakening:
                print(f"Rules gate: {len(result['weakenings'])} "
                      "weakening(s) allowed by --allow-weakening.")
            else:
                print(f"Rules gate FAIL: {len(result['weakenings'])} "
                      "weakening(s) vs baseline.")
        return 0 if result["passed"] or args.allow_weakening else 1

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
