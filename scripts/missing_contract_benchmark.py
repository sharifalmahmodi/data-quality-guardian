"""Missingness-contract benchmark on real public data (0.3.0).

Reproduces the 0.2.0 behaviour (NULL/empty only, max(na, empty)
arithmetic, token-blind rules) next to the 0.3.0 contract on:
- UCI Adult (train+test, 48,842 rows; documented " ?" unknowns)
- UCI Heart Disease, Cleveland (303 rows; "?" in ca/thal)

Downloads the two datasets into --data-dir if absent. Writes
docs/missing-contract.json. Convenience sample, declared.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dqguard.checks import analyze, check_duplicates, check_outliers, quality_score
from dqguard.rules import check_rules

ADULT_COLS = ("age,workclass,fnlwgt,education,education-num,"
              "marital-status,occupation,relationship,race,sex,"
              "capital-gain,capital-loss,hours-per-week,"
              "native-country,income").split(",")
HEART_COLS = ("age,sex,cp,trestbps,chol,fbs,restecg,thalach,exang,"
              "oldpeak,slope,ca,thal,target").split(",")
SOURCES = {
    "adult.data": "https://archive.ics.uci.edu/ml/machine-learning-"
                  "databases/adult/adult.data",
    "adult.test": "https://archive.ics.uci.edu/ml/machine-learning-"
                  "databases/adult/adult.test",
    "heart.data": "https://archive.ics.uci.edu/ml/machine-learning-"
                  "databases/heart-disease/processed.cleveland.data",
}


def load(data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (data_dir / name).exists():
            urllib.request.urlretrieve(url, data_dir / name)
    adult = pd.concat([
        pd.read_csv(data_dir / "adult.data", header=None,
                    names=ADULT_COLS, skipinitialspace=True),
        pd.read_csv(data_dir / "adult.test", header=None,
                    names=ADULT_COLS, skipinitialspace=True, skiprows=1),
    ], ignore_index=True)
    heart = pd.read_csv(data_dir / "heart.data", header=None,
                        names=HEART_COLS)
    return adult, heart


def before_missing(df: pd.DataFrame) -> dict:
    """0.2.0 check_missing arithmetic, verbatim logic."""
    out = {}
    for col in df.columns:
        missing = int(df[col].isna().sum())
        if df[col].dtype == object:
            missing += int((df[col].astype(str).str.strip() == "").sum()
                           - df[col].isna().sum())
            missing = max(missing, int(df[col].isna().sum()))
        if missing:
            out[str(col)] = missing
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="benchmark-data")
    ap.add_argument("--out", default="docs/missing-contract.json")
    args = ap.parse_args()
    adult, heart = load(Path(args.data_dir))
    result = {}
    for name, df, rule in (
            ("adult", adult,
             {"columns": {"occupation": {"not_null": True}}}),
            ("heart", heart,
             {"columns": {"ca": {"not_null": True, "min": 0}}})):
        after = analyze(df)
        result[name] = {
            "rows": len(df), "columns": len(df.columns),
            "before_missing_by_column": before_missing(df),
            "after_missing": after["missing"],
            "missed_cells": sum(m["missing"] for m in after["missing"])
            - sum(before_missing(df).values()),
            "before_quality": quality_score(
                df,
                [{"column": c, "missing": n}
                 for c, n in before_missing(df).items()],
                {"duplicate_pct": after["duplicates"]["duplicate_pct"]},
                check_outliers(df)),
            "after_quality": after["quality"],
            "after_duplicates": after["duplicates"],
            "rule_violations_after": check_rules(df, rule),
        }
    Path(args.out).write_text(json.dumps(result, indent=2),
                              encoding="utf-8")
    for name, r in result.items():
        print(f"{name}: {r['rows']:,} rows, missed missing cells "
              f"{r['missed_cells']:,}, after quality "
              f"{r['after_quality']['score']} ({r['after_quality']['grade']})")
        for m in r["after_missing"]:
            print(f"  {m['column']}: {m['missing']:,} "
                  f"({m['missing_pct']}%) tokens {m.get('tokens')}")
        print(f"  rule violations after: {r['rule_violations_after']}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
