"""Compare two versions of a dataset: schema drift + distribution shift.

The use case: yesterday's export vs today's. Did a column disappear?
Did a category vanish? Did the mean of a measure jump 40% overnight?
"""

from __future__ import annotations

import pandas as pd

from .missing import missing_mask, present


def compare(old: pd.DataFrame, new: pd.DataFrame) -> dict:
    old_cols, new_cols = set(old.columns), set(new.columns)
    shared = sorted(old_cols & new_cols)

    numeric_shifts = []
    category_shifts = []
    for col in shared:
        if pd.api.types.is_numeric_dtype(old[col]) and \
                pd.api.types.is_numeric_dtype(new[col]):
            old_mean, new_mean = float(old[col].mean()), float(new[col].mean())
            change = (100 * (new_mean - old_mean) / abs(old_mean)
                      if old_mean else 0.0)
            numeric_shifts.append({
                "column": str(col),
                "old_mean": round(old_mean, 3),
                "new_mean": round(new_mean, 3),
                "mean_change_pct": round(change, 2),
                "old_missing_pct": round(100 * float(missing_mask(old[col]).mean()), 2),
                "new_missing_pct": round(100 * float(missing_mask(new[col]).mean()), 2),
            })
        elif (old[col].dtype == object
                or pd.api.types.is_string_dtype(old[col])) \
                and old[col].nunique() <= 200:
            old_cats = set(present(old[col]).astype(str))
            new_cats = set(present(new[col]).astype(str))
            if old_cats != new_cats:
                category_shifts.append({
                    "column": str(col),
                    "appeared": sorted(new_cats - old_cats)[:10],
                    "disappeared": sorted(old_cats - new_cats)[:10],
                })

    return {
        "old_rows": len(old), "new_rows": len(new),
        "row_change_pct": round(100 * (len(new) - len(old)) / max(len(old), 1), 2),
        "columns_added": sorted(new_cols - old_cols),
        "columns_removed": sorted(old_cols - new_cols),
        "numeric_shifts": sorted(
            numeric_shifts, key=lambda r: -abs(r["mean_change_pct"])),
        "category_shifts": category_shifts,
    }
