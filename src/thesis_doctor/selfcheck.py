from __future__ import annotations

import importlib
import json
import sys
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from thesis_doctor.reference_rule_extractor import build_reference_profile


REQUIRED_REPORT_FILES = ("report.md", "report.html", "issues.xlsx", "summary.json")
OPTIONAL_REFERENCE_REPORT_FILES = ("reference_profile.json", "reference_profile_audit.md")
REQUIRED_DELIVERY_FILES = (
    "report.md",
    "report.html",
    "issues.xlsx",
    "summary.json",
    "customer_report_readme.md",
    "issue_code_dictionary.md",
    "privacy_delivery_checklist.md",
    "DELIVERY_PACKAGE_MANIFEST.md",
)
REFERENCE_DELIVERY_FILES = (
    "reference_profile.json",
    "reference_profile_audit.md",
    "customer_faq_reference_compare.md",
    "v02_pretrial_checklist.md",
)
SUMMARY_PRIVACY_FIELDS = (
    "mode",
    "report_version",
    "privacy_mode",
    "content_saved",
    "reference_content_saved",
    "customer_readiness",
    "outputs",
)


@dataclass(frozen=True)
class SelfcheckResult:
    name: str
    status: str
    message: str
    details: dict[str, Any]


def run_selfcheck(
    *,
    reference_format: Path | None = None,
    report_dir: Path | None = None,
    delivery_pack: Path | None = None,
    out_dir: Path = Path("output/selfcheck"),
    strict: bool = False,
    project_root: Path | None = None,
) -> dict[str, Any]:
    root = project_root or Path.cwd()
    checks: list[SelfcheckResult] = []
    checks.extend(_check_environment(root))
    if reference_format is not None:
        checks.extend(_check_reference_format(reference_format, strict))
    if report_dir is not None:
        checks.extend(_check_report_dir(report_dir))
    docx_count = 0
    if delivery_pack is not None:
        pack_checks, docx_count = _check_delivery_pack(delivery_pack)
        checks.extend(pack_checks)

    summary = _build_summary(
        checks,
        strict=strict,
        reference_format=reference_format,
        report_dir=report_dir,
        delivery_pack=delivery_pack,
        docx_count=docx_count,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "selfcheck_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "selfcheck_report.md").write_text(_format_report(summary), encoding="utf-8")
    return summary


def _check_environment(root: Path) -> list[SelfcheckResult]:
    checks = [
        _pass(
            "python_environment",
            "Python executable and version detected.",
            {
                "executable": sys.executable,
                "version": sys.version.split()[0],
                "cwd": str(root),
            },
        )
    ]
    try:
        module = importlib.import_module("thesis_doctor")
        checks.append(_pass("import_thesis_doctor", "thesis_doctor can be imported.", {"module": str(module)}))
    except Exception as exc:  # pragma: no cover - defensive environment guard
        checks.append(_fail("import_thesis_doctor", f"Cannot import thesis_doctor: {exc}", {}))
    for directory in ("src", "docs", "rules"):
        path = root / directory
        checks.append(_pass(f"directory_{directory}", f"{directory}/ exists.", {}) if path.is_dir() else _warn(f"directory_{directory}", f"{directory}/ is missing.", {}))
    for document in ("README.md", "docs/privacy_delivery_checklist.md"):
        path = root / document
        checks.append(_pass(f"document_{document}", f"{document} exists.", {}) if path.is_file() else _warn(f"document_{document}", f"{document} is missing.", {}))
    return checks


def _check_reference_format(path: Path, strict: bool) -> list[SelfcheckResult]:
    if not path.exists():
        result = _fail if strict else _warn
        return [result("reference_format_exists", f"reference format file does not exist: {path}", {"path": str(path)})]
    checks = [_pass("reference_format_exists", "Reference format file exists.", {"path": str(path), "file_name": path.name})]
    if path.suffix.lower() != ".docx":
        checks.append(_fail("reference_format_suffix", "Reference format must be a .docx file.", {"suffix": path.suffix}))
        return checks
    checks.append(_pass("reference_format_suffix", "Reference format suffix is .docx.", {}))
    try:
        profile = build_reference_profile(path, source_type="auto")
    except Exception as exc:
        checks.append(_fail("reference_profile_extract", f"Failed to build reference profile: {exc}", {}))
        return checks
    counts: dict[str, int] = {"auto": 0, "partial": 0, "manual": 0, "unsupported": 0}
    for rule in profile.rules:
        counts[rule.checkability] = counts.get(rule.checkability, 0) + 1
    checks.append(
        _pass(
            "reference_profile_extract",
            "Reference profile extracted without saving full reference text.",
            {
                "reference_kind": profile.reference_kind or profile.source_type,
                "reference_kind_confidence": profile.reference_kind_confidence,
                "rule_count": len(profile.rules),
                "checkability_counts": counts,
            },
        )
    )
    return checks


def _check_report_dir(path: Path) -> list[SelfcheckResult]:
    if not path.exists() or not path.is_dir():
        return [_fail("report_dir_exists", f"report directory does not exist: {path}", {"path": str(path)})]
    checks = [_pass("report_dir_exists", "Report directory exists.", {"path": str(path)})]
    for name in REQUIRED_REPORT_FILES:
        file_path = path / name
        checks.append(_pass(f"report_file_{name}", f"{name} exists.", {}) if file_path.is_file() else _fail(f"report_file_{name}", f"{name} is missing.", {}))
    for name in OPTIONAL_REFERENCE_REPORT_FILES:
        file_path = path / name
        checks.append(_pass(f"report_file_{name}", f"{name} exists.", {}) if file_path.is_file() else _warn(f"report_file_{name}", f"{name} is missing; non-reference reports may not include it.", {}))
    summary_path = path / "summary.json"
    if summary_path.is_file():
        checks.extend(_check_summary_json(summary_path))
    return checks


def _check_summary_json(path: Path) -> list[SelfcheckResult]:
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [_fail("summary_json_parse", f"summary.json cannot be parsed: {exc}", {})]
    checks = [_pass("summary_json_parse", "summary.json parsed.", {})]
    for field in SUMMARY_PRIVACY_FIELDS:
        if field in summary:
            checks.append(_pass(f"summary_field_{field}", f"summary field {field} exists.", {}))
        else:
            checks.append(_warn(f"summary_field_{field}", f"summary field {field} is missing.", {}))
    if summary.get("content_saved") is False:
        checks.append(_pass("summary_content_saved_false", "content_saved=false.", {}))
    else:
        checks.append(_fail("summary_content_saved_false", "content_saved is not false.", {"value": summary.get("content_saved")}))
    if "reference_content_saved" in summary:
        if summary.get("reference_content_saved") is False:
            checks.append(_pass("summary_reference_content_saved_false", "reference_content_saved=false.", {}))
        else:
            checks.append(_fail("summary_reference_content_saved_false", "reference_content_saved is not false.", {"value": summary.get("reference_content_saved")}))
    return checks


def _check_delivery_pack(path: Path) -> tuple[list[SelfcheckResult], int]:
    if not path.exists():
        return [_fail("delivery_pack_exists", f"delivery pack does not exist: {path}", {"path": str(path)})], 0
    if path.suffix.lower() != ".zip":
        return [_fail("delivery_pack_zip", "delivery pack must be a zip file for selfcheck.", {"path": str(path)})], 0
    checks = [_pass("delivery_pack_exists", "Delivery pack exists.", {"path": str(path)})]
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except Exception as exc:
        return checks + [_fail("delivery_pack_readable", f"delivery pack is not readable: {exc}", {})], 0
    checks.append(_pass("delivery_pack_readable", "Delivery pack zip is readable.", {"file_count": len(names)}))
    docx_files = [name for name in names if name.lower().endswith(".docx")]
    if docx_files:
        checks.append(_fail("delivery_pack_docx_excluded", "Delivery pack contains .docx files.", {"docx_files": docx_files}))
    else:
        checks.append(_pass("delivery_pack_docx_excluded", "Delivery pack contains no .docx files.", {}))
    for name in REQUIRED_DELIVERY_FILES:
        checks.append(_pass(f"delivery_file_{name}", f"{name} exists in delivery pack.", {}) if name in names else _fail(f"delivery_file_{name}", f"{name} is missing from delivery pack.", {}))
    for name in REFERENCE_DELIVERY_FILES:
        checks.append(_pass(f"delivery_file_{name}", f"{name} exists in delivery pack.", {}) if name in names else _warn(f"delivery_file_{name}", f"{name} is missing; non-reference packs may not include it.", {}))
    return checks, len(docx_files)


def _build_summary(
    checks: list[SelfcheckResult],
    *,
    strict: bool,
    reference_format: Path | None,
    report_dir: Path | None,
    delivery_pack: Path | None,
    docx_count: int,
) -> dict[str, Any]:
    passed = sum(1 for item in checks if item.status == "pass")
    warnings = sum(1 for item in checks if item.status == "warning")
    failed = sum(1 for item in checks if item.status == "fail")
    return {
        "ok": failed == 0,
        "strict": strict,
        "passed_count": passed,
        "warning_count": warnings,
        "failed_count": failed,
        "checks": [asdict(item) for item in checks],
        "privacy_note": "selfcheck reads metadata, summary fields, zip entries, and short reference-rule previews only; it does not save full thesis or reference-format text.",
        "docx_in_delivery_pack_count": docx_count,
        "report_dir": str(report_dir) if report_dir else "",
        "delivery_pack": str(delivery_pack) if delivery_pack else "",
        "reference_format": str(reference_format) if reference_format else "",
    }


def _format_report(summary: dict[str, Any]) -> str:
    checks = summary["checks"]
    lines = [
        "# Selfcheck Report",
        "",
        f"- check_time: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`",
        f"- ok: `{summary['ok']}`",
        f"- strict: `{summary['strict']}`",
        f"- passed_count: `{summary['passed_count']}`",
        f"- warning_count: `{summary['warning_count']}`",
        f"- failed_count: `{summary['failed_count']}`",
        "",
        "## Environment Check",
        "",
        *_format_check_group(checks, ("python_", "import_", "directory_", "document_")),
        "",
        "## Reference Format Check",
        "",
        *_format_check_group(checks, ("reference_",)),
        "",
        "## Report Directory Check",
        "",
        *_format_check_group(checks, ("report_", "summary_")),
        "",
        "## Delivery Pack Check",
        "",
        *_format_check_group(checks, ("delivery_",)),
        "",
        "## Next Suggestions",
        "",
        "- Fix failed items before trial delivery.",
        "- Review warning items when they apply to reference compare delivery.",
        "- Re-run package if any .docx file appears in the delivery zip.",
        "",
        "## Privacy Note",
        "",
        str(summary["privacy_note"]),
        "",
    ]
    return "\n".join(lines)


def _format_check_group(checks: list[dict[str, Any]], prefixes: tuple[str, ...]) -> list[str]:
    rows = []
    for item in checks:
        if not str(item["name"]).startswith(prefixes):
            continue
        rows.append(f"- `{item['status']}` {item['name']}: {item['message']}")
    return rows or ["- not checked"]


def _pass(name: str, message: str, details: dict[str, Any]) -> SelfcheckResult:
    return SelfcheckResult(name=name, status="pass", message=message, details=details)


def _warn(name: str, message: str, details: dict[str, Any]) -> SelfcheckResult:
    return SelfcheckResult(name=name, status="warning", message=message, details=details)


def _fail(name: str, message: str, details: dict[str, Any]) -> SelfcheckResult:
    return SelfcheckResult(name=name, status="fail", message=message, details=details)

