# Thesis Doctor

A local-first, privacy-conscious DOCX thesis formatting checker and report generator.

Thesis Doctor reads Word documents, checks structural formatting risks such as heading levels, figure/table numbering, reference numbering, and common pre-submission issues, then generates local reports. It is a formatting and consistency assistant only. It does not write, rewrite, polish, fabricate data, fabricate references, or help bypass academic integrity checks.

## Highlights

- **Local-first workflow**: documents are processed on the user's machine by default.
- **DOCX structure checks**: paragraphs, tables, styles, numbering, captions, and reference sections.
- **Reference-format comparison**: compare a thesis DOCX against a school or advisor reference-format DOCX.
- **Report outputs**: `report.html`, `issues.xlsx`, `summary.json`, `selfcheck_report.md`, and delivery packages.
- **Local web MVP**: upload, role precheck, simulated payment state, async background queue, progress polling, order history, and cleanup.
- **Privacy boundaries**: original DOCX files are excluded from delivery packages, and logs/metadata avoid full thesis text.

## Scope

Good fits:

- Local pre-submission formatting checks for theses, course papers, and manuscripts.
- Private local report generation.
- A portfolio-ready Python productization project that moves from CLI to local web workflows.

Out of scope:

- Ghostwriting, rewriting, similarity reduction, or prose polishing.
- Fabricating data, conclusions, experiments, or references.
- Promising duplicate-check, blind-review, defense, publication, or school approval.
- Keeping, sharing, or training on user documents without authorization.

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

Run the demo:

```powershell
python -m thesis_doctor demo --out output/demo_report
```

Analyze one DOCX:

```powershell
python -m thesis_doctor analyze "path\to\thesis.docx" --out "output\report"
```

Compare against a reference-format DOCX:

```powershell
python -m thesis_doctor compare `
  --thesis "path\to\thesis.docx" `
  --reference-format "path\to\reference_format.docx" `
  --out "output\reference_report"
```

## Local Web

```powershell
$env:PYTHONPATH = "src"
python -m thesis_doctor local-web
```

Open:

- `http://127.0.0.1:7860`
- `http://127.0.0.1:7860/orders`
- `http://127.0.0.1:7860/queue`

The local web workflow is an MVP for local use and demos. It uses simulated payment, local storage, and a single-process background queue.

## Privacy

- Original DOCX files are used only for the current local check.
- Generated delivery packs do not include original DOCX files.
- Logs and metadata do not store full thesis text.
- No third-party AI service is called by default.

See [docs/privacy-design.md](docs/privacy-design.md).

## Tests

```powershell
python scripts/check_repository_safety.py
python -m unittest discover -s tests -v
$env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP "thesis_doctor_pycache"
python -m compileall src tests scripts
```

## Open Source Boundary

This repository should contain only source code, tests, sample rules, and public documentation. Do not commit customer documents, original DOCX files, local run directories, generated reports, payment events, deletion logs, task logs, secrets, certificates, or real personally identifiable information.

## License

MIT License. See [LICENSE](LICENSE).
