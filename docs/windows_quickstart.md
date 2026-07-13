# Windows Quickstart

This guide explains how to run Thesis Doctor locally on Windows.

## 1. Install Python

Install Python 3.10 or newer. During installation, enable:

```text
Add Python to PATH
```

Verify in PowerShell:

```powershell
py -3 --version
```

## 2. Enter the Project Directory

```powershell
Set-Location "<PROJECT_ROOT>"
```

If the path contains spaces or non-ASCII characters, keep the quotes.

## 3. Create a Virtual Environment

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

## 4. Run Without Installation During Development

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m thesis_doctor --help
.\.venv\Scripts\python.exe -m thesis_doctor demo --out output\demo_report
```

## 5. Analyze a DOCX

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m thesis_doctor analyze "<PATH_TO_INPUT_DOCX>" --out "output\report_out"
```

The output directory usually contains:

- `report.md`
- `report.html`
- `issues.xlsx`
- `summary.json`

## 6. Common Issues

- `py` is not recognized: reinstall Python and enable `Add Python to PATH`.
- Path contains spaces: wrap the path in double quotes.
- `.doc` cannot be analyzed: save it as `.docx` in Word or WPS first.
- Existing output files: use a fresh output directory if you want to keep older reports.

## 7. Privacy Reminder

- Process customer documents locally by default.
- Do not upload customer theses to unrelated third-party tools.
- Review reports before delivery.
- Delete or archive original DOCX files according to the agreed retention policy.
- This tool checks formatting and structure only; it does not write, rewrite, polish, or alter academic content.
