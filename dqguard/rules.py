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
import math
import re
from pathlib import Path

import pandas as pd

from .missing import missing_mask, normalize_missing


def load_rules(path: str) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    try:
        if Path(path).suffix.lower() == ".json":
            rules = json.loads(text)
        else:
            import yaml  # PyYAML, declared dependency
            rules = yaml.safe_load(text) or {}
    except Exception as exc:
        raise RulesContractError(f"rules file {path}: cannot parse ({exc})") from exc
    return validate_rules(rules)


class RulesContractError(ValueError):
    """A rules document that cannot mean what its author wrote.

    Raised by field name instead of silently ignoring a typo'd key
    (``notnull``), treating ``"false"`` as true, iterating a bare
    string ``allowed: West`` character by character, or crashing with
    an unnamed TypeError deep inside a comparison. A CI gate that
    passes because its rule was never applied is worse than no gate.
    """


_COLUMN_RULES = {"not_null", "unique", "min", "max", "allowed", "regex"}
_TABLE_RULES = {"min_rows", "max_duplicate_pct"}


def _finite_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def validate_rules(rules) -> dict:
    """Validate a rules document; return it unchanged or raise by name."""
    if not isinstance(rules, dict):
        raise RulesContractError(
            f"rules: must be a mapping with 'columns'/'table', "
            f"got {type(rules).__name__}")
    unknown = set(rules) - {"columns", "table"}
    if unknown:
        raise RulesContractError(
            f"rules: unknown top-level key(s) {sorted(map(str, unknown))}; "
            "expected 'columns' and/or 'table'")
    columns = rules.get("columns") or {}
    if not isinstance(columns, dict):
        raise RulesContractError("columns: must be a mapping of column -> rules")
    for col, spec in columns.items():
        if not isinstance(col, str) or not col:
            raise RulesContractError(f"columns: column name {col!r} is not a non-empty string")
        if not isinstance(spec, dict):
            raise RulesContractError(f"columns.{col}: rules must be a mapping")
        unknown = set(spec) - _COLUMN_RULES
        if unknown:
            raise RulesContractError(
                f"columns.{col}: unknown rule(s) {sorted(map(str, unknown))}; "
                f"expected subset of {sorted(_COLUMN_RULES)}")
        for flag in ("not_null", "unique"):
            if flag in spec and not isinstance(spec[flag], bool):
                raise RulesContractError(
                    f"columns.{col}.{flag}: must be true/false, got {spec[flag]!r}")
        for bound in ("min", "max"):
            if bound in spec and not _finite_number(spec[bound]):
                raise RulesContractError(
                    f"columns.{col}.{bound}: must be a finite number, got {spec[bound]!r}")
        if "min" in spec and "max" in spec and spec["min"] > spec["max"]:
            raise RulesContractError(
                f"columns.{col}: min {spec['min']} is greater than max {spec['max']}")
        if "allowed" in spec:
            allowed = spec["allowed"]
            if not isinstance(allowed, list) or not allowed:
                raise RulesContractError(
                    f"columns.{col}.allowed: must be a non-empty list, got {allowed!r}")
            for item in allowed:
                if not isinstance(item, (str, int, float, bool)) or \
                        (isinstance(item, float) and not math.isfinite(item)):
                    raise RulesContractError(
                        f"columns.{col}.allowed: item {item!r} is not a scalar value")
        if "regex" in spec:
            if not isinstance(spec["regex"], str) or not spec["regex"]:
                raise RulesContractError(
                    f"columns.{col}.regex: must be a non-empty string")
            try:
                re.compile(spec["regex"])
            except re.error as exc:
                raise RulesContractError(
                    f"columns.{col}.regex: invalid pattern ({exc})") from exc
    table = rules.get("table") or {}
    if not isinstance(table, dict):
        raise RulesContractError("table: must be a mapping")
    unknown = set(table) - _TABLE_RULES
    if unknown:
        raise RulesContractError(
            f"table: unknown rule(s) {sorted(map(str, unknown))}; "
            f"expected subset of {sorted(_TABLE_RULES)}")
    if "min_rows" in table:
        value = table["min_rows"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise RulesContractError(
                f"table.min_rows: must be a non-negative integer, got {value!r}")
    if "max_duplicate_pct" in table:
        value = table["max_duplicate_pct"]
        if not _finite_number(value) or not 0 <= value <= 100:
            raise RulesContractError(
                f"table.max_duplicate_pct: must be a number in [0, 100], got {value!r}")
    return rules


def _violation(column, rule, count, examples=None):
    return {"column": column, "rule": rule, "violations": int(count),
            "examples": (examples or [])[:3]}


def check_rules(df: pd.DataFrame, rules: dict) -> list[dict]:
    validate_rules(rules)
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
