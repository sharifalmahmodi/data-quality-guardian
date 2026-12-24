"""The missingness contract: what counts as a missing value.

Real exports spell "missing" many ways: true NULL/NaN, empty or
whitespace strings, and text tokens such as "?", "N/A", "null" or
"unknown" (UCI Adult alone hides 6,465 "?" cells). Before 0.3.0 only
NULL/empty counted — and even those undercounted when both appeared in
one column — so token-missing values posed as real categories, escaped
not_null rules, and kept the quality score artificially high.

A value is missing when it is NULL/NaN/NaT, or a string whose trimmed,
lower-cased form is in MISSING_TOKENS. The token list is deliberately
explicit and reported back per column (``tokens`` in check_missing) so
a dataset where e.g. "unknown" is a meaningful category can see exactly
what was counted. Numeric sentinels (-999, -200, ...) are NOT guessed:
without dataset documentation they are indistinguishable from real
measurements.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MISSING_TOKENS = frozenset({
    "", "?", "-", "--", ".",
    "n/a", "na", "n.a.", "null", "none", "nan", "nil",
    "unknown", "missing", "not available", "not reported",
    "غير معروف", "غير متوفر", "لا يوجد",
})


def _is_text(series: pd.Series) -> bool:
    return (series.dtype == object
            or pd.api.types.is_string_dtype(series))


def missing_mask(series: pd.Series) -> pd.Series:
    """Boolean mask: True where the value is missing under the contract."""
    mask = series.isna()
    if _is_text(series):
        tokens = series.astype(str).str.strip().str.lower()
        # astype(str) turns NaN into "nan", already covered by isna();
        # the union is what matters, each row counted once.
        mask = mask | tokens.isin(MISSING_TOKENS)
    return mask


def token_breakdown(series: pd.Series) -> dict:
    """Counts per missing-token spelling (true NULLs excluded)."""
    if not _is_text(series):
        return {}
    values = series[series.notna()].astype(str).str.strip()
    hits = values[values.str.lower().isin(MISSING_TOKENS)]
    if hits.empty:
        return {}
    return {str(k): int(v) for k, v in
            hits.value_counts().sort_index().items()}


def present(series: pd.Series) -> pd.Series:
    """The series with missing-contract values removed."""
    return series[~missing_mask(series)]


def normalize_missing(df: pd.DataFrame) -> pd.DataFrame:
    """Copy where every missing spelling becomes NaN.

    Used for duplicate detection: rows differing only by "?" vs "" vs
    NULL are the same row with the same holes.
    """
    out = df.copy()
    for col in out.columns:
        mask = missing_mask(out[col])
        if mask.any():
            out[col] = out[col].mask(mask, np.nan)
    return out
