# Contributing

Thanks for considering a contribution.

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .[dev]
```

## Before Opening a Pull Request

```powershell
python scripts/check_repository_safety.py
python -m unittest discover -s tests -v
$env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP "thesis_doctor_pycache"
python -m compileall src tests scripts
```

## Privacy Rules

- Use synthetic or demo DOCX files only.
- Do not commit real thesis documents, reference-format originals, generated customer reports, local order metadata, payment events, deletion logs, task event logs, or delivery packs.
- Do not add features for ghostwriting, rewriting, similarity reduction, fabricated references, fabricated data, or bypassing academic integrity checks.
- Keep logs and metadata limited to status, filenames, rule IDs, counts, and short summaries.

## Code Style

- Prefer small, focused modules with standard-library-first implementations.
- Keep local Web behavior compatible with existing tests.
- Add tests for service-boundary changes and privacy-sensitive behavior.
