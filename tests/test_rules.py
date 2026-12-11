import unittest

import pandas as pd

from dqguard.rules import check_referential, check_rules


class TestRules(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame({
            "sales": [100.0, -5.0, None, 200.0],
            "region": ["West", "East", "Mars", "West"],
            "email": ["a@x.com", "bad", "b@y.com", "a@x.com"],
        })
        self.rules = {"columns": {
            "sales": {"not_null": True, "min": 0},
            "region": {"allowed": ["West", "East"]},
            "email": {"regex": r"^[^@]+@[^@]+\.[^@]+$", "unique": True},
        }, "table": {"min_rows": 10}}

    def test_all_violation_kinds(self):
        v = check_rules(self.df, self.rules)
        found = {(x["column"], x["rule"].split()[0]) for x in v}
        self.assertIn(("sales", "not_null"), found)
        self.assertIn(("sales", "min"), found)
        self.assertIn(("region", "allowed"), found)
        self.assertIn(("email", "regex"), found)
        self.assertIn(("email", "unique"), found)
        self.assertIn(("(table)", "min_rows"), found)

    def test_clean_data_passes(self):
        df = pd.DataFrame({"sales": [1.0, 2.0], "region": ["West", "East"],
                           "email": ["a@x.com", "b@y.com"]})
        rules = {"columns": self.rules["columns"]}
        self.assertEqual(check_rules(df, rules), [])

    def test_missing_column_reported(self):
        v = check_rules(self.df, {"columns": {"nope": {"not_null": True}}})
        self.assertEqual(v[0]["rule"], "column exists")


class TestReferential(unittest.TestCase):
    def test_orphans_found(self):
        child = pd.DataFrame({"customer_id": [1, 2, 99, 98]})
        parent = pd.DataFrame({"customer_id": [1, 2, 3]})
        r = check_referential(child, "customer_id", parent, "customer_id")
        self.assertEqual(r["orphans"], 2)
        self.assertEqual(sorted(r["examples"]), [98, 99])

    def test_no_orphans(self):
        child = pd.DataFrame({"k": [1, 2]})
        parent = pd.DataFrame({"k": [1, 2, 3]})
        self.assertEqual(
            check_referential(child, "k", parent, "k")["orphans"], 0)


if __name__ == "__main__":
    unittest.main()
