"""Custom validation rules — the analyst defines what 'good' means.

Rules file (YAML or JSON):

    columns:
      sales:
        not_null: true
        min: 0
        max: 100000
      region:
        allowed: [West, East, Central, South]
      email:
        regex: "^[^@]+@[^@]+\\.[^@]+$"
        unique: true
    table:
      min_rows: 100
      max_duplicate_pct: 1.0

Every violation reports how many rows broke the rule and examples,
so the report is actionable instead of a bare pass/fail.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from .missing import missing_mask, normalize_missing


def load_rules(path: str) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix.lower() == ".json":
        return json.loads(text)
    import yaml  # PyYAML, declared dependency
    return yaml.safe_load(text) or {}


def _violation(column, rule, count, examples=None):
    return {"column": column, "rule": rule, "violations": int(count),
            "examples": (examples or [])[:3]}


def check_rules(df: pd.DataFrame, rules: dict) -> list[dict]:
    out = []
    for col, spec in (rules.get("columns") or {}).items():
        if col not in df.columns:
            out.append(_violation(col, "column exists", len(df),
                                  ["column missing from dataset"]))
            continue
        s = df[col]
        missing = missing_mask(s)
        if spec.get("not_null") and missing.any():
            out.append(_violation(col, "not_null", missing.sum()))
        if spec.get("unique"):
            dup = s[~missing].duplicated().sum()
            if dup:
                out.append(_violation(
                    col, "unique", dup,
                    s[s.duplicated(keep=False)].unique().tolist()))
        numeric = pd.to_numeric(s, errors="coerce")
        # Non-missing text that is not a number must not silently pass a
        # numeric bound: NaN comparisons are False, so count it as a
        # violation of the bound it cannot satisfy.
        not_numeric = ~missing & numeric.isna()
        if "min" in spec:
            bad = (numeric < spec["min"]) | not_numeric
            if bad.any():
                out.append(_violation(col, f"min >= {spec['min']}",
                                      bad.sum(), s[bad].tolist()))
        if "max" in spec:
            bad = (numeric > spec["max"]) | not_numeric
            if bad.any():
                out.append(_violation(col, f"max <= {spec['max']}",
                                      bad.sum(), s[bad].tolist()))
        if spec.get("allowed") is not None:
            allowed = set(map(str, spec["allowed"]))
            bad = ~missing & ~s.astype(str).isin(allowed)
            if bad.any():
                out.append(_violation(col, "allowed values", bad.sum(),
                                      s[bad].unique().tolist()))
        if spec.get("regex"):
            pattern = re.compile(spec["regex"])
            bad = ~missing & ~s.astype(str).str.match(pattern)
            if bad.any():
                out.append(_violation(col, f"regex {spec['regex']}",
                                      bad.sum(), s[bad].tolist()))

    table = rules.get("table") or {}
    if "min_rows" in table and len(df) < table["min_rows"]:
        out.append(_violation("(table)", f"min_rows >= {table['min_rows']}",
                              table["min_rows"] - len(df)))
    if "max_duplicate_pct" in table and len(df):
        pct = 100 * normalize_missing(df).duplicated().sum() / len(df)
        if pct > table["max_duplicate_pct"]:
            out.append(_violation(
                "(table)",
                f"max_duplicate_pct <= {table['max_duplicate_pct']}",
                normalize_missing(df).duplicated().sum(), [f"actual {pct:.2f}%"]))
    return out


def check_referential(child: pd.DataFrame, child_key: str,
                      parent: pd.DataFrame, parent_key: str) -> dict:
    """Orphan foreign keys: child rows pointing at parents that don't exist."""
    parent_values = set(parent[parent_key][~missing_mask(parent[parent_key])])
    mask = ~missing_mask(child[child_key]) & \
        ~child[child_key].isin(parent_values)
    return {
        "child_key": child_key, "parent_key": parent_key,
        "orphans": int(mask.sum()),
        "orphan_pct": round(100 * float(mask.mean()), 2) if len(child) else 0.0,
        "examples": child.loc[mask, child_key].unique().tolist()[:5],
    }
