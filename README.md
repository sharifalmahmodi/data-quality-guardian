# dqguard — Data Quality Guardian

[![tests](https://github.com/sharifalmahmodi/data-quality-guardian/actions/workflows/tests.yml/badge.svg)](https://github.com/sharifalmahmodi/data-quality-guardian/actions/workflows/tests.yml)

**Catch data-quality problems before they reach your dashboard.**

Every analyst knows the pain: you build the dashboard, present the
numbers, and *then* discover the export had duplicate rows, numbers
stored as text, a category spelled three ways, and 800 silently empty
rows. dqguard profiles a dataset in seconds and tells you exactly what
is wrong — with a transparent quality score you can gate a pipeline on.

```bash
git clone https://github.com/sharifalmahmodi/data-quality-guardian.git && cd data-quality-guardian && pip install .  # PyPI publication pending
dqguard check sales.csv --html report.html
dqguard compare yesterday.csv today.csv
```

## What it checks

| Check | Why it matters |
|---|---|
| Missing values per column | Silent NULLs distort every average |
| Duplicate rows | Double-counted revenue is the classic dashboard lie |
| Numbers/dates stored as text | `"1,200"` and `"oops"` break sums and sorts |
| Outliers (IQR rule) | One $22,638 order can bend a whole trend line |
| Inconsistent categories | `Sanaa`, `sanaa `, `SANAA` become three cities |
| Constant / all-unique columns | Dead columns and IDs mistaken for categories |
| **Drift between versions** (`compare`) | A column vanished, a category disappeared, a mean jumped 40% overnight |

## Real example — it caught what I missed

Running dqguard on the public Sample Superstore mirror (10,800 rows):

```
=== dqguard: superstore.csv ===
Rows 10,800 | Columns 21 | Quality score 69.7/100 (grade C)
Missing values: Postal Code 817 (7.56%), Order Date 806 (7.46%), ...
Duplicate rows: 504 (4.67%)
Type issues:
  Row ID: numbers stored as text (92.5% convertible,
          bad examples: ['Person', 'Anna Andreadi', 'Chuck Magee'])
Outliers (IQR rule): Profit 1,881 (18.82%), Sales 1,167 (11.68%)
```

The `Row ID` finding exposed 806 **shifted rows** in the mirror —
customer names sitting in the ID column — a corruption invisible in a
spreadsheet scroll. Full HTML report: `examples/superstore-report.html`.

On the global layoffs dataset it scores 75.5/100 (grade B) and flags
that `percentage_laid_off` is 33.25% missing — exactly why any analysis
must handle those NULLs explicitly instead of averaging blindly.

## Screenshots — real runs on real METAR data

dqguard run on 88,467 real hourly METAR rows from Riyadh (OERK) and
17,597 from Aden (OYAA), 20 Dec 2026. It flagged 91.96% missing weather
codes in Riyadh, visibility outliers, constant coordinate columns, and —
with custom YAML rules on Aden — 50 null-visibility rows, failing the
gate with exit code 1. Rules file: `examples/metar-rules.yaml`.

![dqguard check on Riyadh METAR](docs/screenshots/01-check-riyadh-metar.png)
![dqguard compare Riyadh to Aden](docs/screenshots/02-compare-riyadh-aden.png)
![dqguard rules gate on Aden METAR](docs/screenshots/03-rules-aden-metar.png)

## 0.5.0 — the rules-weakening gate + GitHub Action

0.4.0 validated a rules document; nothing stopped a *candidate* rules
file from quietly protecting less than the baseline. Measured live on
0.4.0 (27 Dec 2026): the same 200-row CSV failed with 5 violations
under baseline rules (exit 1) and printed "All custom rules passed"
(exit 0) under weakened rules — `not_null` deleted, `min` 0 -> -100,
`max` dropped, `allowed` expanded, a whole column's rules removed,
`min_rows` 100 -> 1, `max_duplicate_pct` 1.0 -> 50.0, no warning.

```bash
dqguard gate --baseline rules.yaml --candidate rules.new.yaml
# WEAKENED: columns.sales.not_null: true -> absent (check dropped)
# ... every weakening named; exit 1. Strengthening is listed, allowed.
```

`gate` names every weakening dimension (column removed, flag dropped,
bound widened/removed, `allowed` expanded/removed, `regex`
removed/changed, table thresholds loosened); invalid or missing files
are refused by name, exit 2; `--allow-weakening` downgrades to
warnings. Residuals, declared: rules-vs-rules only, no data is
scanned; a changed `regex` counts as weakening unless identical
(pattern containment is undecidable in general); `allowed` compares
as string sets, matching `check` semantics. Fixtures in
`examples/ci-gate/`; reproduce with
`python scripts/ci_gate_benchmark.py` (results: `docs/ci-gate.json`:
identical 0, regressed 1, allowed 0, strengthened 0, missing/invalid
2). Headline checks are unchanged (declared, not re-run).

0.5.0 also ships the first **GitHub Action** (`action.yml`): check a
dataset in CI, or run the gate with `baseline-rules`/`candidate-rules`
inputs. This repo's CI runs the shipped action on identical rules and
asserts weakened rules exit 1.

![dqguard 0.5.0 rules gate output](docs/screenshots/06-rules-gate.png)

## 0.4.0 — the rules contract

A CI gate that passes because its rule was never applied is worse than
no gate. Before 0.4.0 the rules document itself was never validated:
a typo'd key (`notnull`, `minimum`, `min_row`) was silently ignored
and reported **zero violations** on data with a null and a negative
sale; `not_null: "false"` was truthy and enforced the rule anyway;
`allowed: West` iterated the string character by character; `min: NaN`
disabled the bound; and ten malformed shapes crashed with unnamed
TypeErrors. Measured live on 0.3.0 over a fixed 24-document invalid
grid: **14 silently accepted, 10 unnamed crashes, 0 refused by name**.

0.4.0 validates the whole document in one place
(`validate_rules`, shared by file loading, the API and the CLI):
unknown keys at any level, non-boolean flags, non-finite or inverted
bounds, empty/non-list `allowed`, uncompilable `regex`, and
out-of-range table rules are refused by field name; the CLI exits 2
with the field named instead of a traceback or a silent pass. After:
**24/24 refused by name**, valid controls byte-identical. Headline
checks and the missingness contract are unchanged (declared, not
re-run). Reproduce with `python scripts/rules_contract_benchmark.py`
(results: `docs/rules-contract.json`).

![dqguard 0.4.0 rules contract benchmark](docs/screenshots/05-rules-contract.png)

## 0.3.0 — the missingness contract

Real exports spell "missing" many ways, and 0.2.0 only counted some of
them. On the UCI Adult dataset (48,842 rows) it reported **zero missing
values** while 6,465 cells held the documented unknown marker `?`
(occupation 5.75% of rows, workclass 5.73%, native-country 1.75%) —
and a `not_null` rule on occupation passed cleanly. Quality score was
92.0; counting the tokens honestly gives 90.2. UCI Heart Disease
(Cleveland) hid 6 more `?` cells in `ca`/`thal` (97.6 -> 97.3). A
second bug undercounted columns mixing NaN and empty strings
(`max(na, empty)` instead of their union), and `min`/`max` rules
silently passed non-numeric text like `"abc"`.

0.3.0 defines one contract (`dqguard/missing.py`): NULL/NaN,
empty/whitespace strings, and text tokens (`?`, `-`, `N/A`, `null`,
`unknown`, `غير معروف`, ...) are missing — each row counted once, with
a per-column token breakdown so you can see exactly what was counted.
Tokens no longer pose as categories, rows differing only by missing
spelling are duplicates, and numeric bounds flag non-numeric text.
Numeric sentinels (`-999` and friends) are deliberately **not**
guessed: without dataset documentation they are indistinguishable
from real measurements. Reproduce the numbers with
`python scripts/missing_contract_benchmark.py`
(results: `docs/missing-contract.json`).

![dqguard 0.3.0 missingness contract benchmark](docs/screenshots/04-missing-contract.png)

## Quality score — transparent by design

Start at 100, deduct: missing cells % × 2 (max −40), duplicate rows %
× 2 (max −30), outlier cells % (max −15). Grades: A ≥ 90, B ≥ 75,
C ≥ 60, D ≥ 40, F below. `dqguard check` exits non-zero below 60, so
it works as a CI gate:

```yaml
- run: dqguard check data/export.csv   # fails the build on bad data
```

## Usage

```bash
dqguard check data.csv                # terminal report (CSV/Excel/JSON)
dqguard check data.csv --html r.html  # + standalone HTML report
dqguard check data.csv --json         # machine-readable output
dqguard check data.csv --rules rules.yaml  # + your own YAML rules
dqguard ref orders.csv customer_id customers.csv id  # orphan foreign keys
dqguard compare old.csv new.csv       # schema + distribution drift
dqguard gate --baseline a.yaml --candidate b.yaml  # rules may not weaken
```

## Roadmap

- [x] Custom rules file (YAML): ranges, regex, allowed categories
- [x] Referential checks across two tables (orphan foreign keys)
- [ ] Great Expectations / Soda export
- [ ] Publish to PyPI

## Development

```bash
python -m unittest discover -s tests   # 34 tests
```

Built by [Sharif AL-Mahmodi](https://github.com/sharifalmahmodi) —
data analyst who got tired of discovering dirty data *after* the
presentation. MIT licensed.
