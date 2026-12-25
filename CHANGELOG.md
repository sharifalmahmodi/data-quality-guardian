# Changelog

## 0.4.0 — 2026-12-26
- Rules contract (`validate_rules` in `dqguard/rules.py`): the rules
  document is validated whole before any check runs. Unknown keys at
  any level (typo'd `notnull`/`minimum`/`min_row` previously reported
  zero violations), `"false"` strings for boolean flags, bare-string
  or empty `allowed`, string/bool/NaN bounds, `min > max`, invalid
  `regex`, and out-of-range table rules are refused by field name
  (`RulesContractError`); CLI exits 2 naming the field.
- Benchmark: `scripts/rules_contract_benchmark.py`, results in
  `docs/rules-contract.json` — legacy 0.3.0 measured live: 14/24
  invalid documents silently accepted, 10 unnamed crashes; fixed
  24/24 refused by name, valid controls identical.
- Headline checks/missingness contract unchanged (declared, not re-run).

## 0.3.0 — 2026-12-24
- Missingness contract (`dqguard/missing.py`): NULL/NaN, empty/whitespace
  strings, and text tokens (`?`, `-`, `N/A`, `null`, `unknown`,
  `غير معروف`, ...) all count as missing, each row once, with a per-column
  token breakdown. Fixes the 0.2.0 undercount when NaN and empty strings
  shared a column (it reported `max(na, empty)`).
- Missing tokens no longer pose as categories/unique/top values, rows
  differing only by missing spelling count as duplicates, `not_null`
  catches tokens, and `min`/`max` rules flag non-numeric text instead of
  silently passing it. `allowed`/`regex` exempt missing values.
- Benchmark on real UCI Adult + Heart Disease data:
  `scripts/missing_contract_benchmark.py`, results in
  `docs/missing-contract.json` (6,465 previously missed missing cells in
  Adult; quality 92.0 -> 90.2).
- Numeric sentinels (-999 etc.) are deliberately not guessed.

## 0.2.0
- Custom YAML/JSON rules, referential (orphan key) checks, real METAR
  screenshots.

## 0.1.0
- Initial checks, quality score, compare/drift, HTML report.
