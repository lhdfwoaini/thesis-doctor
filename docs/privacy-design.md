# Privacy Design

Thesis Doctor is designed as a local formatting checker, not a document hosting service.

## Principles

- Default to local processing.
- Use uploaded DOCX files only for the current check.
- Do not put original DOCX files into delivery packages.
- Do not save full thesis text in metadata, logs, queue status, or payment events.
- Keep evidence snippets short and only for locating formatting issues.
- Do not call third-party AI services by default.
- Do not promise absolute zero risk; document practical technical and workflow controls.

## Data Types

### Original DOCX Files

Original thesis and reference-format files are sensitive. They should stay outside the public repository and outside generated delivery packages.

### Reports

Reports may contain issue locations, short previews, counts, and recommendations. Real customer reports should not be committed to the public repository.

### Metadata and Logs

Metadata and logs may store:

- order id
- filenames
- timestamps
- statuses
- counts
- short error summaries

They should not store:

- thesis body
- reference-format body
- long evidence snippets
- secrets
- local absolute paths
- real payment credentials

## Repository Safety

Before committing, run:

```powershell
python scripts/check_repository_safety.py
```

The script checks for common local-only directories, generated artifacts, document files, task logs, payment events, and local absolute paths.
