# Final Trial Run SOP

This SOP is for the v0.2 reference-format trial delivery. It is a local format-risk workflow only.

## Scope

- Check thesis formatting, structure, styles, numbering, and consistency against a reference-format `.docx`.
- Keep customer thesis and reference-format files local.
- Do not rewrite thesis content, reduce similarity, fabricate references, upload documents, or promise school approval.

## 1. Prepare Customer Thesis

- Confirm the customer file is `.docx`.
- Keep the original file outside the delivery package.
- Use a local working folder such as `output/client_001/`.

## 2. Prepare Reference Format

- Use the school, college, teacher, or journal reference-format `.docx`.
- Prefer a real official file over a screenshot or copied text.
- Do not send the reference-format `.docx` inside the customer delivery package.

## 3. Run Compare

```powershell
$env:PYTHONPATH='src'
python -m thesis_doctor compare --thesis "path\to\customer_thesis.docx" --reference-format "path\to\reference_format.docx" --out "output\client_001\compare_report"
```

## 4. Run Package

```powershell
python -m thesis_doctor package "output\client_001\compare_report" --out "output\client_001\delivery_pack.zip"
```

## 5. Run Selfcheck Strict

```powershell
python -m thesis_doctor selfcheck --reference-format "path\to\reference_format.docx" --report-dir "output\client_001\compare_report" --delivery-pack "output\client_001\delivery_pack.zip" --out "output\client_001\selfcheck" --strict
```

## 6. Optional One-command Trial Run

```powershell
python -m thesis_doctor trial-run --thesis "path\to\customer_thesis.docx" --reference-format "path\to\reference_format.docx" --out "output\client_001\trial_run" --strict
```

The command writes `compare_report/`, `delivery_pack.zip`, `selfcheck/`, `TRIAL_RUN_SUMMARY.md`, and `trial_run_summary.json`.

## 7. Check report.html

- Open `compare_report/report.html`.
- Read Customer Summary first.
- Confirm privacy status says `content_saved=false` and `reference_content_saved=false`.
- Review high-priority issues before sending files.

## 8. Check issues.xlsx

- Open `compare_report/issues.xlsx`.
- Use the frozen header and filter by `action_priority`.
- Review in this order: `P0`, `P1`, `P2`, `P3`.
- Treat partial, manual, and unsupported items as review prompts, not automatic official judgments.

## 9. Confirm Delivery Pack Privacy

- Open `selfcheck/selfcheck_summary.json`.
- Confirm `docx_in_delivery_pack_count=0`.
- Confirm the zip contains report files and customer docs only.
- Do not include the original thesis `.docx` or reference-format `.docx`.

## 10. Customer Message Before Sending

```text
本次交付只包含论文格式体检报告和问题清单，不包含原始论文或参考格式文件。本服务只做格式、结构、样式、编号和一致性风险提示，不代写、不降重、不润色正文、不伪造参考文献，也不承诺通过学校审查、查重、盲审或发表。请优先查看 report.html，再按 issues.xlsx 的 action_priority 复核。
```

## 11. Record Feedback

- Record customer file name, reference-format file name, output folder, delivery time, issue count, manual review count, and customer feedback.
- Record obvious false positives and confusing report wording.
- After the agreed retention period, delete or archive original `.docx` files according to the privacy checklist.
