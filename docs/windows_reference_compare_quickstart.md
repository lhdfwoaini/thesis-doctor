# Windows Reference Compare Quickstart

This guide is for local v0.2 reference-format comparison.

## Scope

- Checks thesis formatting against a school, college, or teacher reference-format `.docx`.
- Runs locally and writes short previews only.
- Does not upload documents, rewrite thesis content, reduce similarity, generate references, or promise school approval.

## Command

```powershell
$env:PYTHONPATH = "src"
python -m thesis_doctor compare `
  --thesis "path\to\customer_thesis.docx" `
  --reference-format "path\to\reference_format.docx" `
  --out "output\reference_compare_report"
```

If you installed the package in a virtual environment, use the virtual environment Python executable instead:

```powershell
.\.venv\Scripts\python.exe -m thesis_doctor compare --thesis "path\to\customer_thesis.docx" --reference-format "path\to\reference_format.docx" --out "output\reference_compare_report"
```

## Expected Outputs

- `report.md`
- `report.html`
- `issues.xlsx`
- `summary.json`
- `reference_profile.json`
- `reference_profile_audit.md`

## Before Delivery

1. Open `report.html` and check that Customer Summary appears at the top.
2. Confirm `summary.json` has `content_saved=false` and `reference_content_saved=false`.
3. Confirm no original `.docx` is inside the report output or delivery package.
4. Review `reference_profile_audit.md` for manual, partial, and unsupported rules.
5. Package only the report files and customer docs.

## Selfcheck

After compare and package, run:

```powershell
$env:PYTHONPATH = "src"
python -m thesis_doctor selfcheck `
  --reference-format "path\to\reference_format.docx" `
  --report-dir "output\reference_compare_report" `
  --delivery-pack "output\reference_delivery_pack.zip" `
  --out "output\reference_selfcheck"
```

Open `issues.xlsx` and sort/filter by `action_priority`: `P0` first, then `P1`, `P2`, and `P3`.

## Final Trial Run

For the last check before a real trial delivery, use:

```powershell
$env:PYTHONPATH = "src"
python -m thesis_doctor trial-run `
  --thesis "path\to\customer_thesis.docx" `
  --reference-format "path\to\reference_format.docx" `
  --out "output\final_trial_run" `
  --strict
```

Then open `output\final_trial_run\TRIAL_RUN_SUMMARY.md` and confirm `docx_in_delivery_pack_count=0`.
