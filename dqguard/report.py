"""Render an analysis result as terminal text or a standalone HTML report."""

from __future__ import annotations

import html


def render_text(name: str, r: dict) -> str:
    q = r["quality"]
    lines = [
        f"=== dqguard: {name} ===",
        f"Rows {r['rows']:,} | Columns {r['columns']} | "
        f"Quality score {q['score']}/100 (grade {q['grade']})",
        f"Deductions: missing -{q['deductions']['missing_values']}, "
        f"duplicates -{q['deductions']['duplicate_rows']}, "
        f"outliers -{q['deductions']['outliers']}",
        "",
    ]
    if r["missing"]:
        lines.append("Missing values:")
        lines += [f"  {m['column']}: {m['missing']:,} ({m['missing_pct']}%)"
                  + (f" tokens {m['tokens']}" if m.get("tokens") else "")
                  for m in r["missing"][:10]]
    else:
        lines.append("Missing values: none")
    d = r["duplicates"]
    lines.append(f"Duplicate rows: {d['duplicate_rows']:,} "
                 f"({d['duplicate_pct']}%)")
    if r["type_issues"]:
        lines.append("Type issues:")
        lines += [f"  {t['column']}: {t['issue']} "
                  f"({t['convertible_pct']}% convertible, "
                  f"bad examples: {t['examples']})"
                  for t in r["type_issues"]]
    if r["outliers"]:
        lines.append("Outliers (IQR rule):")
        lines += [f"  {o['column']}: {o['outliers']:,} "
                  f"({o['outlier_pct']}%), range {o['range']}"
                  for o in r["outliers"][:10]]
    if r["category_issues"]:
        lines.append("Inconsistent categories:")
        lines += [f"  {c['column']}: {c['inconsistent_groups']} groups, "
                  f"e.g. {c['examples']}" for c in r["category_issues"]]
    if r["column_issues"]:
        lines.append("Column issues:")
        lines += [f"  {c['column']}: {'; '.join(c['issues'])}"
                  for c in r["column_issues"]]
    return "\n".join(lines)


def render_compare_text(old_name: str, new_name: str, r: dict) -> str:
    lines = [
        f"=== dqguard compare: {old_name} -> {new_name} ===",
        f"Rows {r['old_rows']:,} -> {r['new_rows']:,} "
        f"({r['row_change_pct']:+}%)",
    ]
    if r["columns_added"]:
        lines.append(f"Columns added: {r['columns_added']}")
    if r["columns_removed"]:
        lines.append(f"Columns REMOVED: {r['columns_removed']}")
    if r["numeric_shifts"]:
        lines.append("Numeric distribution shifts (by mean change):")
        lines += [
            f"  {s['column']}: mean {s['old_mean']} -> {s['new_mean']} "
            f"({s['mean_change_pct']:+}%), missing "
            f"{s['old_missing_pct']}% -> {s['new_missing_pct']}%"
            for s in r["numeric_shifts"]]
    if r["category_shifts"]:
        lines.append("Category shifts:")
        for c in r["category_shifts"]:
            if c["appeared"]:
                lines.append(f"  {c['column']} appeared: {c['appeared']}")
            if c["disappeared"]:
                lines.append(f"  {c['column']} DISAPPEARED: {c['disappeared']}")
    if not (r["columns_added"] or r["columns_removed"]
            or r["category_shifts"]):
        lines.append("No schema or category drift detected.")
    return "\n".join(lines)


def _table(headers: list[str], rows: list[list]) -> str:
    if not rows:
        return "<p class='ok'>None found.</p>"
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row)
        + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def render_html(name: str, r: dict) -> str:
    q = r["quality"]
    color = {"A": "#1B9AAA", "B": "#3568D4", "C": "#E9C46A",
             "D": "#F4A261", "F": "#EF476F"}[q["grade"]]
    sections = [
        ("Missing values", _table(
            ["Column", "Missing", "Missing %", "Tokens"],
            [[m["column"], f"{m['missing']:,}", m["missing_pct"]]
             for m in r["missing"]])),
        ("Duplicate rows", _table(
            ["Duplicate rows", "Duplicate %"],
            [[f"{r['duplicates']['duplicate_rows']:,}",
              r["duplicates"]["duplicate_pct"]]])),
        ("Type issues", _table(
            ["Column", "Issue", "Convertible %", "Bad examples"],
            [[t["column"], t["issue"], t["convertible_pct"],
              ", ".join(map(str, t["examples"]))]
             for t in r["type_issues"]])),
        ("Outliers (IQR rule)", _table(
            ["Column", "Outliers", "Outlier %", "Range", "IQR bounds"],
            [[o["column"], f"{o['outliers']:,}", o["outlier_pct"],
              o["range"], o["iqr_bounds"]] for o in r["outliers"]])),
        ("Inconsistent categories", _table(
            ["Column", "Groups", "Examples"],
            [[c["column"], c["inconsistent_groups"], str(c["examples"])]
             for c in r["category_issues"]])),
        ("Column profile", _table(
            ["Column", "Type", "Unique", "Missing %", "Min", "Max", "Mean"],
            [[p["column"], p["dtype"], f"{p['unique']:,}", p["missing_pct"],
              p.get("min", "—"), p.get("max", "—"), p.get("mean", "—")]
             for p in r["profile"]])),
    ]
    body = "".join(f"<h2>{title}</h2>{content}" for title, content in sections)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>dqguard report — {html.escape(name)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:40px auto;max-width:900px;
color:#14264B;padding:0 20px}}
.score{{font-size:64px;font-weight:800;color:{color}}}
table{{border-collapse:collapse;width:100%;margin:8px 0 24px}}
th,td{{border:1px solid #d7deea;padding:6px 10px;text-align:left;
font-size:14px}}
th{{background:#EEF3FC}}
.ok{{color:#1B9AAA}}
</style></head><body>
<h1>Data Quality Report</h1>
<p><b>{html.escape(name)}</b> — {r['rows']:,} rows × {r['columns']} columns</p>
<div class="score">{q['score']}/100 <small>(grade {q['grade']})</small></div>
<p>Deductions: missing −{q['deductions']['missing_values']},
duplicates −{q['deductions']['duplicate_rows']},
outliers −{q['deductions']['outliers']}</p>
{body}
<p><small>Generated by dqguard — github.com/sharifalmahmodi/data-quality-guardian</small></p>
</body></html>"""
