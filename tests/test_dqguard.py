import unittest

import pandas as pd

from dqguard.checks import analyze
from dqguard.compare import compare
from dqguard.report import render_html, render_text


def messy() -> pd.DataFrame:
    return pd.DataFrame({
        "city": ["Sanaa", "sanaa ", "Aden", "Aden", None, "Sanaa"],
        "sales": ["100", "200", "oops", "300", "400", "100"],
        "profit": [10.0, 20.0, 5.0, 15.0, 8.0, 10.0],
        "country": ["Yemen"] * 6,
    })


class TestAnalyze(unittest.TestCase):
    def setUp(self):
        self.r = analyze(messy())

    def test_missing_detected(self):
        cols = {m["column"] for m in self.r["missing"]}
        self.assertIn("city", cols)

    def test_numbers_as_text_detected(self):
        issues = {t["column"]: t for t in self.r["type_issues"]}
        self.assertEqual(issues["sales"]["issue"], "numbers stored as text")
        self.assertIn("oops", issues["sales"]["examples"])

    def test_inconsistent_categories_detected(self):
        cols = {c["column"] for c in self.r["category_issues"]}
        self.assertIn("city", cols)  # Sanaa vs 'sanaa '

    def test_constant_column_detected(self):
        cols = {c["column"] for c in self.r["column_issues"]}
        self.assertIn("country", cols)

    def test_score_between_0_and_100(self):
        self.assertGreaterEqual(self.r["quality"]["score"], 0)
        self.assertLessEqual(self.r["quality"]["score"], 100)

    def test_clean_data_scores_high(self):
        clean = pd.DataFrame({"a": range(100), "b": [x * 1.5 for x in range(100)]})
        self.assertGreaterEqual(analyze(clean)["quality"]["score"], 90)

    def test_duplicates_counted(self):
        df = pd.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
        self.assertEqual(analyze(df)["duplicates"]["duplicate_rows"], 1)

    def test_outliers_detected(self):
        df = pd.DataFrame({"v": [10] * 50 + [10000]})
        out = analyze(df)["outliers"]
        self.assertTrue(any(o["column"] == "v" for o in out))

    def test_reports_render(self):
        self.assertIn("Quality score", render_text("x.csv", self.r))
        self.assertIn("Data Quality Report", render_html("x.csv", self.r))


class TestCompare(unittest.TestCase):
    def test_schema_drift(self):
        old = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
        new = pd.DataFrame({"a": [1, 2], "c": ["x", "z"]})
        r = compare(old, new)
        self.assertEqual(r["columns_added"], ["c"])
        self.assertEqual(r["columns_removed"], ["b"])

    def test_category_disappeared(self):
        old = pd.DataFrame({"region": ["West", "East", "South"]})
        new = pd.DataFrame({"region": ["West", "East", "North"]})
        r = compare(old, new)
        shift = r["category_shifts"][0]
        self.assertIn("South", shift["disappeared"])
        self.assertIn("North", shift["appeared"])

    def test_mean_shift(self):
        old = pd.DataFrame({"sales": [100.0, 100.0]})
        new = pd.DataFrame({"sales": [150.0, 150.0]})
        r = compare(old, new)
        self.assertEqual(r["numeric_shifts"][0]["mean_change_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
