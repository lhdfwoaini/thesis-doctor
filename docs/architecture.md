# Architecture

Thesis Doctor is a local-first Python application with both CLI and local Web entry points.

## Components

- **CLI**: command-line workflows for demo, analyze, compare, package, selfcheck, trial-run, and local-web.
- **DOCX readers**: parse Word document XML, paragraph structure, tables, styles, captions, and references.
- **Rule engine**: runs formatting and structure checks.
- **Reference comparison**: extracts a lightweight profile from a reference-format document and compares the thesis against it.
- **Report writer**: generates Markdown, HTML, XLSX, and JSON summaries.
- **Local Web**: handles upload, precheck, simulated payment state, async background processing, order history, queue observability, and cleanup.
- **Local storage**: keeps run artifacts in local directories while avoiding original DOCX files in delivery packages.

## Local Web Boundary

The local Web app intentionally stays lightweight:

- No Flask, FastAPI, Redis, Celery, or database is required.
- Background jobs use a local single-process queue.
- Payment is simulated for local product-flow validation.
- Generated files stay on local disk.

This keeps the MVP easy to run for portfolio review while leaving clear service boundaries for a future online version.

## Privacy Boundary

The project avoids storing full thesis text in metadata, queue status, payment records, deletion logs, and task logs. Report evidence is kept short and intended for issue location, not content retention.

Generated delivery packages must not include original `.docx` files.

## Future Online Split

A production version can split the current local modules into:

- order service
- upload service
- precheck service
- payment service
- job service
- report service
- cleanup service

See the Day44 design document in local task notes for the longer deployment plan. That planning file is intentionally not required for a public source checkout.
