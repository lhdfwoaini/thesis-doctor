# Selfcheck Guide

`selfcheck` is a local pre-delivery check for v0.2 reference-format reports.

## Scope

It checks:

- Python executable and project import status.
- Required project folders and privacy documents.
- Optional reference-format `.docx` readability and reference profile extraction.
- Optional report directory files and `summary.json` privacy fields.
- Optional delivery package zip readability and `.docx` exclusion.

It does not:

- Upload customer documents.
- Save full thesis text.
- Save full reference-format text.
- Rewrite, polish, reduce similarity, or modify thesis content.
- Promise school approval, blind-review success, publication, or duplicate-check results.

## Command

```powershell
$env:PYTHONPATH='src'
python -m thesis_doctor selfcheck `
  --reference-format path\to\reference_format.docx `
  --report-dir output\compare_report `
  --delivery-pack output\delivery_pack.zip `
  --out output\selfcheck
```

Strict mode returns a non-zero exit code when any failed check exists:

```powershell
$env:PYTHONPATH='src'
python -m thesis_doctor selfcheck --delivery-pack output\delivery_pack.zip --out output\selfcheck --strict
```

## Outputs

- `selfcheck_report.md`
- `selfcheck_summary.json`

## Status Meaning

- `pass`: usable for delivery.
- `warning`: review before delivery, but not always blocking.
- `fail`: fix before delivery, especially if a `.docx` appears in the delivery package.

## XLSX Action Columns

`issues.xlsx` includes customer-readable action columns:

- `action_priority`: `P0`, `P1`, `P2`, or `P3`.
- `recommended_action`: short next action.
- `reference_basis`: short reference-format basis or general rule.
- `manual_review_hint`: why and how to review manually.
- `customer_visible_group`: report-facing group.
- `checkability`: `auto`, `partial`, `manual`, `unsupported`, or blank.
- `source_rule_id`: source issue/rule id when available.
- `source_preview`: short reference-format preview only.

Priority guidance:

- `P0`: urgent delivery, privacy, parsing, or high-risk blocking item.
- `P1`: important format issue to review first.
- `P2`: manual or partial review item.
- `P3`: informational hint.

## Trial-run

`trial-run` chains compare, package, and strict selfcheck for the final local rehearsal:

```powershell
$env:PYTHONPATH='src'
python -m thesis_doctor trial-run `
  --thesis path\to\thesis.docx `
  --reference-format path\to\reference_format.docx `
  --out output\trial_run `
  --strict
```

It writes `TRIAL_RUN_SUMMARY.md` and `trial_run_summary.json`. It does not package original `.docx` files.
