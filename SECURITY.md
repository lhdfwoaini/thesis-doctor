# Security Policy

## Supported Version

This project is in early MVP development. Security fixes are applied to the `main` branch.

## Reporting a Vulnerability

Please open a private report or contact the maintainer through the repository's configured security channel once the public GitHub repository is created.

Do not include real thesis documents, customer files, secrets, cookies, certificates, or full report contents in a public issue. A minimal reproduction with synthetic DOCX files is preferred.

## Data Handling Expectations

- Do not commit `private_inputs/`, `local_runs/`, `output/`, generated reports, delivery packs, or real customer documents.
- Do not paste thesis text, reference-format text, or long evidence snippets into issues.
- Do not attach secrets, payment credentials, certificates, or local absolute paths.
- Use `scripts/check_repository_safety.py` before committing.

This project is a local formatting checker. It is not designed to store sensitive documents long term.
