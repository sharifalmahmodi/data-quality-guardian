import unittest

import pandas as pd

from dqguard.checks import analyze, check_missing
from dqguard.missing import missing_mask
from dqguard.rules import check_referential, check_rules


class TestMissingContract(unittest.TestCase):
    def test_nan_and_empty_both_counted(self):
        # 0.2.0 reported max(na, empty)=20 here, not 30.
        s = pd.Series([None] * 10 + [""] * 10 + ["  "] * 10 + ["x"] * 70)
        row = check_missing(pd.DataFrame({"a": s}))[0]
        self.assertEqual(row["missing"], 30)

    def test_tokens_counted_with_breakdown(self):
        df = pd.DataFrame({"a": ["?", " ? ", "N/A", "null", "Unknown",
                                 "غير معروف", "real", None]})
        row = check_missing(df)[0]
        self.assertEqual(row["missing"], 7)
        self.assertEqual(row["tokens"]["?"], 2)
        self.assertEqual(row["tokens"]["غير معروف"], 1)

    def test_token_not_a_category_or_unique(self):
        r = analyze(pd.DataFrame({"a": ["?", "West", "East", "?"]}))
        prof = r["profile"][0]
        self.assertEqual(prof["unique"], 2)
        self.assertEqual(prof["missing_pct"], 50.0)
        self.assertNotIn("?", prof["top_values"])

    def test_duplicates_normalise_missing_spelling(self):
        df = pd.DataFrame({"a": ["?", "", None, "x"], "b": [1, 1, 1, 1]})
        self.assertEqual(analyze(df)["duplicates"]["duplicate_rows"], 2)

    def test_not_null_catches_tokens_and_empty(self):
        df = pd.DataFrame({"a": ["", "?", None, "x"]})
        v = check_rules(df, {"columns": {"a": {"not_null": True}}})
        self.assertEqual(v[0]["violations"], 3)

    def test_min_max_flag_non_numeric_text(self):
        df = pd.DataFrame({"a": ["abc", "-5", "10", "?"]})
        v = check_rules(df, {"columns": {"a": {"min": 0}}})
        self.assertEqual(v[0]["violations"], 2)  # abc and -5; ? is missing
        self.assertIn("abc", v[0]["examples"])

    def test_allowed_and_regex_exempt_missing(self):
        df = pd.DataFrame({"a": ["West", "?", None]})
        rules = {"columns": {"a": {"allowed": ["West"],
                                   "regex": "^W.*$"}}}
        self.assertEqual(check_rules(df, rules), [])

    def test_referential_token_key_not_orphan(self):
        child = pd.DataFrame({"k": [1, "?", None, 99]})
        parent = pd.DataFrame({"k": [1, 2]})
        self.assertEqual(check_referential(child, "k", parent, "k")
                         ["orphans"], 1)

    def test_numeric_column_unchanged(self):
        s = pd.Series([1.0, None, -999.0])
        self.assertEqual(int(missing_mask(s).sum()), 1)


if __name__ == "__main__":
    unittest.main()
