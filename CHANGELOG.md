# Changelog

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
