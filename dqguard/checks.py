"""Core data-quality checks.

Every check returns plain dicts so results can be rendered as a
terminal summary, JSON, or an HTML report without recomputation.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series)


def _is_text(series: pd.Series) -> bool:
    """Text columns: object dtype on pandas 2, str dtype on pandas 3."""
    return (series.dtype == object
            or pd.api.types.is_string_dtype(series))


def check_missing(df: pd.DataFrame) -> list[dict]:
    out = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        # Empty / whitespace-only strings count as missing too.
        if _is_text(df[col]):
            missing += int((df[col].astype(str).str.strip() == "").sum()
                           - df[col].isna().sum())
            missing = max(missing, int(df[col].isna().sum()))
        if missing:
            out.append({
                "column": str(col),
                "missing": missing,
                "missing_pct": round(100 * missing / len(df), 2),
            })
    return sorted(out, key=lambda r: -r["missing_pct"])


def check_duplicates(df: pd.DataFrame) -> dict:
    dup = int(df.duplicated().sum())
    return {
        "duplicate_rows": dup,
        "duplicate_pct": round(100 * dup / len(df), 2) if len(df) else 0.0,
    }


def check_types(df: pd.DataFrame) -> list[dict]:
    """Numbers and dates hiding inside text columns."""
    out = []
    for col in df.columns:
        if not _is_text(df[col]):
            continue
        values = df[col].dropna().astype(str).str.strip()
        values = values[values != ""]
        if values.empty:
            continue
        numeric = pd.to_numeric(values.str.replace(",", "", regex=False),
                                errors="coerce")
        numeric_pct = 100 * numeric.notna().mean()
        if numeric_pct >= 80:
            out.append({
                "column": str(col), "issue": "numbers stored as text",
                "convertible_pct": round(float(numeric_pct), 1),
                "examples": values[numeric.isna()].head(3).tolist(),
            })
            continue
        date_like = values.str.match(
            r"^\d{4}-\d{2}-\d{2}|^\d{1,2}/\d{1,2}/\d{2,4}")
        if date_like.mean() >= 0.8:
            parsed = pd.to_datetime(values, errors="coerce")
            out.append({
                "column": str(col), "issue": "dates stored as text",
                "convertible_pct": round(100 * float(parsed.notna().mean()), 1),
                "examples": values[parsed.isna()].head(3).tolist(),
            })
    return out


def check_outliers(df: pd.DataFrame) -> list[dict]:
    """IQR rule per numeric column."""
    out = []
    for col in df.columns:
        if not _is_numeric(df[col]):
            continue
        s = df[col].dropna()
        if len(s) < 8:
            continue
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            # Near-constant column: anything off the median is an outlier.
            mask = s != s.median()
            bounds = [float(s.median()), float(s.median())]
        else:
            mask = (s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)
            bounds = [round(float(q1 - 1.5 * iqr), 2),
                      round(float(q3 + 1.5 * iqr), 2)]
        n = int(mask.sum())
        if n:
            out.append({
                "column": str(col), "outliers": n,
                "outlier_pct": round(100 * n / len(s), 2),
                "range": [float(s.min()), float(s.max())],
                "iqr_bounds": bounds,
            })
    return sorted(out, key=lambda r: -r["outlier_pct"])


def check_categories(df: pd.DataFrame) -> list[dict]:
    """Same category written several ways: 'Yemen', 'yemen ', 'YEMEN'."""
    out = []
    for col in df.columns:
        if not _is_text(df[col]):
            continue
        values = df[col].dropna().astype(str)
        if values.nunique() > 200:
            continue
        normalized = values.str.strip().str.lower()
        groups = {}
        for raw, norm in zip(values, normalized):
            groups.setdefault(norm, set()).add(raw)
        messy = {k: sorted(v) for k, v in groups.items() if len(v) > 1}
        if messy:
            out.append({
                "column": str(col),
                "inconsistent_groups": len(messy),
                "examples": list(messy.values())[:3],
            })
    return out


def check_columns(df: pd.DataFrame) -> list[dict]:
    out = []
    for col in df.columns:
        s = df[col]
        issues = []
        if s.nunique(dropna=True) <= 1:
            issues.append("constant column (one unique value)")
        if s.nunique(dropna=True) == len(s.dropna()) and len(s) > 20 \
                and not _is_numeric(s):
            issues.append("every value unique (likely an ID, not a category)")
        if issues:
            out.append({"column": str(col), "issues": issues})
    return out


def column_profile(df: pd.DataFrame) -> list[dict]:
    out = []
    for col in df.columns:
        s = df[col]
        row = {
            "column": str(col),
            "dtype": str(s.dtype),
            "unique": int(s.nunique(dropna=True)),
            "missing_pct": round(100 * float(s.isna().mean()), 2),
        }
        if _is_numeric(s) and s.notna().any():
            row.update({
                "min": float(s.min()), "max": float(s.max()),
                "mean": round(float(s.mean()), 3),
                "median": float(s.median()),
                "std": round(float(s.std()), 3) if s.notna().sum() > 1 else 0.0,
            })
        elif _is_text(s) and s.notna().any():
            top = s.value_counts().head(3)
            row["top_values"] = {str(k): int(v) for k, v in top.items()}
        out.append(row)
    return out


def quality_score(df: pd.DataFrame, missing: list[dict],
                  duplicates: dict, outliers: list[dict]) -> dict:
    """Transparent 0-100 score. Formula documented in README."""
    cells = max(len(df) * len(df.columns), 1)
    missing_cells = sum(m["missing"] for m in missing)
    missing_pct = 100 * missing_cells / cells
    outlier_cells = sum(o["outliers"] for o in outliers)
    numeric_cells = max(int(df.select_dtypes(include="number").size), 1)
    outlier_pct = 100 * outlier_cells / numeric_cells

    deductions = {
        "missing_values": round(min(missing_pct * 2, 40), 1),
        "duplicate_rows": round(min(duplicates["duplicate_pct"] * 2, 30), 1),
        "outliers": round(min(outlier_pct, 15), 1),
    }
    score = max(0.0, 100 - sum(deductions.values()))
    grade = ("A" if score >= 90 else "B" if score >= 75 else
             "C" if score >= 60 else "D" if score >= 40 else "F")
    return {"score": round(score, 1), "grade": grade,
            "deductions": deductions}


def analyze(df: pd.DataFrame) -> dict:
    missing = check_missing(df)
    duplicates = check_duplicates(df)
    outliers = check_outliers(df)
    return {
        "rows": len(df),
        "columns": len(df.columns),
        "quality": quality_score(df, missing, duplicates, outliers),
        "missing": missing,
        "duplicates": duplicates,
        "type_issues": check_types(df),
        "outliers": outliers,
        "category_issues": check_categories(df),
        "column_issues": check_columns(df),
        "profile": column_profile(df),
    }
