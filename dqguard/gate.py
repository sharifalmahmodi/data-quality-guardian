"""Rules-weakening gate: a candidate rules file may not quietly protect less.

dqguard 0.4.0 validates a rules document and fails CI when data breaks
it. But nothing compared a *candidate* rules file against a *baseline*:
deleting ``not_null``, widening ``min``/``max``, expanding ``allowed``,
dropping ``regex``/``unique``, lowering ``min_rows`` or raising
``max_duplicate_pct`` silently turned a failing check green (measured
live on 0.4.0, 27 Dec 2026: same 200-row CSV, baseline rules exit 1
with 5 violations, weakened rules "All custom rules passed" exit 0).

``compare_rules`` names every weakening dimension; strengthening is
listed and allowed. Residuals, declared: rules-vs-rules only (no data
is scanned); a changed ``regex`` counts as weakening unless identical,
because pattern containment is undecidable in general; ``allowed`` is
compared as string sets, matching ``check_rules`` semantics.
"""

from __future__ import annotations

from .rules import validate_rules


def _fmt(value) -> str:
    return "absent" if value is None else repr(value)


def compare_rules(baseline: dict, candidate: dict) -> dict:
    """Return {"weakenings": [...], "strengthenings": [...]} by name."""
    validate_rules(baseline)
    validate_rules(candidate)
    weak: list[str] = []
    strong: list[str] = []
    bcols = baseline.get("columns") or {}
    ccols = candidate.get("columns") or {}

    for col in sorted(set(bcols) - set(ccols)):
        weak.append(f"columns.{col}: column rules removed entirely "
                    f"({sorted(bcols[col])})")
    for col in sorted(set(ccols) - set(bcols)):
        strong.append(f"columns.{col}: column rules added "
                      f"({sorted(ccols[col])})")

    for col in sorted(set(bcols) & set(ccols)):
        b, c = bcols[col], ccols[col]
        for flag in ("not_null", "unique"):
            if b.get(flag) and not c.get(flag):
                weak.append(f"columns.{col}.{flag}: true -> "
                            f"{_fmt(c.get(flag))} (check dropped)")
            elif c.get(flag) and not b.get(flag):
                strong.append(f"columns.{col}.{flag}: "
                              f"{_fmt(b.get(flag))} -> true")
        # min: lower or removed weakens; raised or added strengthens.
        if "min" in b and ("min" not in c or c["min"] < b["min"]):
            weak.append(f"columns.{col}.min: {b['min']} -> "
                        f"{_fmt(c.get('min'))} (lower bound widened)")
        elif "min" in c and ("min" not in b or c["min"] > b["min"]):
            strong.append(f"columns.{col}.min: {_fmt(b.get('min'))} "
                          f"-> {c['min']}")
        if "max" in b and ("max" not in c or c["max"] > b["max"]):
            weak.append(f"columns.{col}.max: {b['max']} -> "
                        f"{_fmt(c.get('max'))} (upper bound widened)")
        elif "max" in c and ("max" not in b or c["max"] < b["max"]):
            strong.append(f"columns.{col}.max: {_fmt(b.get('max'))} "
                          f"-> {c['max']}")
        if "allowed" in b and "allowed" not in c:
            weak.append(f"columns.{col}.allowed: {b['allowed']} -> absent "
                        "(any value now passes)")
        elif "allowed" in c and "allowed" not in b:
            strong.append(f"columns.{col}.allowed: absent -> "
                          f"{c['allowed']}")
        elif "allowed" in b and "allowed" in c:
            bset = {str(v) for v in b["allowed"]}
            cset = {str(v) for v in c["allowed"]}
            if cset - bset:
                weak.append(f"columns.{col}.allowed: expanded with "
                            f"{sorted(cset - bset)}")
            if bset - cset:
                strong.append(f"columns.{col}.allowed: narrowed, "
                              f"removed {sorted(bset - cset)}")
        if "regex" in b and "regex" not in c:
            weak.append(f"columns.{col}.regex: {b['regex']!r} -> absent "
                        "(format check dropped)")
        elif "regex" in c and "regex" not in b:
            strong.append(f"columns.{col}.regex: absent -> "
                          f"{c['regex']!r}")
        elif "regex" in b and b["regex"] != c.get("regex"):
            weak.append(f"columns.{col}.regex: changed {b['regex']!r} -> "
                        f"{c['regex']!r} (containment undecidable; "
                        "treated as weakening)")

    btab = baseline.get("table") or {}
    ctab = candidate.get("table") or {}
    if "min_rows" in btab and ("min_rows" not in ctab
                               or ctab["min_rows"] < btab["min_rows"]):
        weak.append(f"table.min_rows: {btab['min_rows']} -> "
                    f"{_fmt(ctab.get('min_rows'))}")
    elif "min_rows" in ctab and ("min_rows" not in btab
                                 or ctab["min_rows"] > btab["min_rows"]):
        strong.append(f"table.min_rows: {_fmt(btab.get('min_rows'))} "
                      f"-> {ctab['min_rows']}")
    if "max_duplicate_pct" in btab and (
            "max_duplicate_pct" not in ctab
            or ctab["max_duplicate_pct"] > btab["max_duplicate_pct"]):
        weak.append(f"table.max_duplicate_pct: "
                    f"{btab['max_duplicate_pct']} -> "
                    f"{_fmt(ctab.get('max_duplicate_pct'))}")
    elif "max_duplicate_pct" in ctab and (
            "max_duplicate_pct" not in btab
            or ctab["max_duplicate_pct"] < btab["max_duplicate_pct"]):
        strong.append(f"table.max_duplicate_pct: "
                      f"{_fmt(btab.get('max_duplicate_pct'))} -> "
                      f"{ctab['max_duplicate_pct']}")

    return {"weakenings": weak, "strengthenings": strong,
            "passed": not weak}
