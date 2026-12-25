"""Rules-contract benchmark: legacy 0.3.0 (measured live) vs fixed.

The legacy column below was measured live on the unmodified 0.3.0 code
on 2026-12-26 with this exact frame and grid, before the fix was written
(preregistration: bars B1-B4). This script re-runs the fixed code on the
same grid and writes docs/rules-contract.json.
"""
import json
from pathlib import Path

import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dqguard.rules import RulesContractError, check_rules

DF = pd.DataFrame({
    "sales": [10.0, None, -5.0, 20.0],
    "region": ["West", "East", "North", "West"],
    "email": ["a@x.io", "b@x.io", "a@x.io", "bad"],
})

VALID = {
    "valid_full": {"columns": {"sales": {"not_null": True, "min": 0},
                               "region": {"allowed": ["West", "East"]},
                               "email": {"unique": True, "regex": "^[^@]+@[^@]+$"}},
                   "table": {"min_rows": 100, "max_duplicate_pct": 1.0}},
    "valid_empty": {},
    "valid_minmax": {"columns": {"sales": {"min": -10, "max": 100}}},
}

INVALID = {
    "typo_notnull": {"columns": {"sales": {"notnull": True}}},
    "typo_minimum": {"columns": {"sales": {"minimum": 0}}},
    "typo_table_min_row": {"table": {"min_row": 100}},
    "typo_top_level": {"column": {"sales": {"not_null": True}}},
    "not_null_false_string": {"columns": {"sales": {"not_null": "false"}}},
    "unique_false_string": {"columns": {"email": {"unique": "false"}}},
    "allowed_bare_string": {"columns": {"region": {"allowed": "West"}}},
    "allowed_empty": {"columns": {"region": {"allowed": []}}},
    "min_string": {"columns": {"sales": {"min": "0"}}},
    "min_bool": {"columns": {"sales": {"min": True}}},
    "min_nan": {"columns": {"sales": {"min": float("nan")}}},
    "min_gt_max": {"columns": {"sales": {"min": 10, "max": 0}}},
    "regex_invalid": {"columns": {"email": {"regex": "["}}},
    "regex_nonstring": {"columns": {"email": {"regex": 5}}},
    "spec_string": {"columns": {"sales": "not_null"}},
    "spec_list": {"columns": {"sales": ["not_null"]}},
    "columns_list": {"columns": ["sales"]},
    "table_string": {"table": "min_rows"},
    "min_rows_string": {"table": {"min_rows": "100"}},
    "min_rows_negative": {"table": {"min_rows": -5}},
    "max_dup_pct_over100": {"table": {"max_duplicate_pct": 150}},
    "max_dup_pct_string": {"table": {"max_duplicate_pct": "1"}},
    "rules_list": ["columns"],
    "unknown_rule_key": {"columns": {"sales": {"positive": True}}},
}

# Measured live on unmodified 0.3.0 (2026-12-26), same frame and grid.
LEGACY = {'valid': {'valid_full': {'outcome': 'accepted', 'violations': 6, 'detail': ['sales:not_null:1', 'sales:min >= 0:1', 'region:allowed values:1', 'email:unique:1', 'email:regex ^[^@]+@[^@]+$:1', '(table):min_rows >= 100:96']}, 'valid_empty': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'valid_minmax': {'outcome': 'accepted', 'violations': 0, 'detail': []}}, 'invalid': {'typo_notnull': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'typo_minimum': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'typo_table_min_row': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'typo_top_level': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'not_null_false_string': {'outcome': 'accepted', 'violations': 1, 'detail': ['sales:not_null:1']}, 'unique_false_string': {'outcome': 'accepted', 'violations': 1, 'detail': ['email:unique:1']}, 'allowed_bare_string': {'outcome': 'accepted', 'violations': 1, 'detail': ['region:allowed values:4']}, 'allowed_empty': {'outcome': 'accepted', 'violations': 1, 'detail': ['region:allowed values:4']}, 'min_string': {'outcome': 'crash', 'error': 'TypeError: Invalid comparison between dtype=float64 and str'}, 'min_bool': {'outcome': 'accepted', 'violations': 1, 'detail': ['sales:min >= True:1']}, 'min_nan': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'min_gt_max': {'outcome': 'accepted', 'violations': 2, 'detail': ['sales:min >= 10:1', 'sales:max <= 0:2']}, 'regex_invalid': {'outcome': 'crash', 'error': 'error: unterminated character set at position 0'}, 'regex_nonstring': {'outcome': 'crash', 'error': 'TypeError: first argument must be string or compiled pattern'}, 'spec_string': {'outcome': 'crash', 'error': "AttributeError: 'str' object has no attribute 'get'"}, 'spec_list': {'outcome': 'crash', 'error': "AttributeError: 'list' object has no attribute 'get'"}, 'columns_list': {'outcome': 'crash', 'error': "AttributeError: 'list' object has no attribute 'items'"}, 'table_string': {'outcome': 'crash', 'error': "TypeError: string indices must be integers, not 'str'"}, 'min_rows_string': {'outcome': 'crash', 'error': "TypeError: '<' not supported between instances of 'int' and 'str'"}, 'min_rows_negative': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'max_dup_pct_over100': {'outcome': 'accepted', 'violations': 0, 'detail': []}, 'max_dup_pct_string': {'outcome': 'crash', 'error': "UFuncTypeError: ufunc 'greater' did not contain a loop with signature matching types (<class 'numpy.dtypes.Float64DType'>, <class 'numpy.dtypes.StrDType'>) -> None"}, 'rules_list': {'outcome': 'crash', 'error': "AttributeError: 'list' object has no attribute 'get'"}, 'unknown_rule_key': {'outcome': 'accepted', 'violations': 0, 'detail': []}}}


def fixed(rules):
    try:
        v = check_rules(DF, rules)
        return {"outcome": "accepted", "violations": len(v),
                "detail": [f"{x['column']}:{x['rule']}:{x['violations']}" for x in v]}
    except RulesContractError as exc:
        return {"outcome": "refused_by_name", "error": str(exc)}


def main():
    rows = {}
    for name, rules in INVALID.items():
        rows[name] = {"legacy_0_3_0": LEGACY["invalid"][name],
                      "fixed": fixed(rules)}
    controls = {name: {"legacy_0_3_0": LEGACY["valid"][name],
                       "fixed": fixed(rules),
                       "identical": LEGACY["valid"][name] == fixed(rules)}
                for name, rules in VALID.items()}
    legacy_accepted = sum(1 for r in rows.values()
                          if r["legacy_0_3_0"]["outcome"] == "accepted")
    legacy_crashed = sum(1 for r in rows.values()
                         if r["legacy_0_3_0"]["outcome"] == "crash")
    fixed_refused = sum(1 for r in rows.values()
                        if r["fixed"]["outcome"] == "refused_by_name")
    result = {
        "grid": f"{len(INVALID)} invalid rules documents, {len(VALID)} valid controls",
        "legacy_0_3_0": {"silently_accepted": legacy_accepted,
                         "unnamed_crashes": legacy_crashed,
                         "refused_by_name": 0},
        "fixed": {"refused_by_name": fixed_refused,
                  "controls_identical": all(c["identical"] for c in controls.values())},
        "harm_example": ("typo_notnull / typo_minimum / typo_table_min_row / "
                         "unknown_rule_key: legacy reported 0 violations on data "
                         "with a null and a negative sale; the correctly spelled "
                         "rules flag both. The CI gate passed because the rule "
                         "was never applied."),
        "rows": rows, "controls": controls,
    }
    out = Path(__file__).resolve().parent.parent / "docs" / "rules-contract.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"legacy 0.3.0: {legacy_accepted}/{len(INVALID)} invalid silently "
          f"accepted, {legacy_crashed} unnamed crashes, 0 refused by name")
    print(f"fixed: {fixed_refused}/{len(INVALID)} refused by field name; "
          f"valid controls identical: {result['fixed']['controls_identical']}")
    for name, r in rows.items():
        print(f"  {name}: legacy={r['legacy_0_3_0']['outcome']} "
              f"-> fixed={r['fixed'].get('error', r['fixed']['outcome'])}")


if __name__ == "__main__":
    main()
