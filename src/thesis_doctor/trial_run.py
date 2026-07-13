from __future__ import annotations

import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from thesis_doctor.delivery_pack import create_delivery_package
from thesis_doctor.docx_reader import read_docx_snapshot
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.reference_rule_extractor import build_reference_profile
from thesis_doctor.report_writer import write_reference_compare_report
from thesis_doctor.rule_engine import run_checks
from thesis_doctor.selfcheck import run_selfcheck
from thesis_doctor.style_extractor import extract_docx_style_profile


def run_trial_run(
    *,
    thesis_path: Path,
    reference_format_path: Path,
    out_dir: Path,
    strict: bool = True,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    compare_dir = out_dir / "compare_report"
    delivery_pack_path = out_dir / "delivery_pack.zip"
    selfcheck_dir = out_dir / "selfcheck"

    thesis_snapshot = read_docx_snapshot(thesis_path)
    reference_profile = build_reference_profile(reference_format_path, source_type="auto")
    thesis_style = extract_docx_style_profile(thesis_path)
    base_issues = run_checks(thesis_snapshot)
    reference_issues, reference_stats = compare_to_reference_profile(
        thesis_snapshot,
        thesis_style,
        reference_profile,
    )
    write_reference_compare_report(
        compare_dir,
        thesis_snapshot,
        base_issues + reference_issues,
        reference_profile,
        reference_stats,
    )

    package_result = create_delivery_package(compare_dir, delivery_pack_path)
    selfcheck_summary = run_selfcheck(
        reference_format=reference_format_path,
        report_dir=compare_dir,
        delivery_pack=delivery_pack_path,
        out_dir=selfcheck_dir,
        strict=strict,
    )
    docx_count = _count_docx_in_zip(delivery_pack_path)
    privacy_passed = docx_count == 0 and bool(selfcheck_summary.get("ok"))
    strict_passed = bool(selfcheck_summary.get("ok")) if strict else True
    ready_for_trial_delivery = privacy_passed and strict_passed

    summary: dict[str, Any] = {
        "trial_run_version": "v0.2-final-trial-run",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "thesis_file": thesis_path.name,
        "reference_format_file": reference_format_path.name,
        "compare_report_dir": "compare_report",
        "delivery_pack_path": "delivery_pack.zip",
        "selfcheck_report_dir": "selfcheck",
        "ready_for_trial_delivery": ready_for_trial_delivery,
        "privacy_passed": privacy_passed,
        "strict": strict,
        "strict_passed": strict_passed,
        "docx_in_delivery_pack_count": docx_count,
        "selfcheck": {
            "ok": bool(selfcheck_summary.get("ok")),
            "passed_count": int(selfcheck_summary.get("passed_count", 0)),
            "warning_count": int(selfcheck_summary.get("warning_count", 0)),
            "failed_count": int(selfcheck_summary.get("failed_count", 0)),
        },
        "included_delivery_files": list(package_result.included_files),
        "skipped_docx_files": list(package_result.skipped_docx_files),
        "privacy_note": (
            "preview_only; content_saved=false; reference_content_saved=false; "
            "original thesis and reference-format docx are not packaged."
        ),
    }
    (out_dir / "trial_run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "TRIAL_RUN_SUMMARY.md").write_text(_format_trial_run_report(summary), encoding="utf-8")
    return summary


def _count_docx_in_zip(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        return sum(1 for name in archive.namelist() if name.lower().endswith(".docx"))


def _format_trial_run_report(summary: dict[str, Any]) -> str:
    ready = "yes" if summary["ready_for_trial_delivery"] else "no"
    lines = [
        "# Final Trial Run Summary",
        "",
        f"- created_at: `{summary['created_at']}`",
        f"- thesis_file: `{summary['thesis_file']}`",
        f"- reference_format_file: `{summary['reference_format_file']}`",
        f"- compare_report_dir: `{summary['compare_report_dir']}`",
        f"- delivery_pack_path: `{summary['delivery_pack_path']}`",
        f"- selfcheck_report_dir: `{summary['selfcheck_report_dir']}`",
        f"- strict: `{summary['strict']}`",
        f"- strict_passed: `{summary['strict_passed']}`",
        f"- privacy_passed: `{summary['privacy_passed']}`",
        f"- docx_in_delivery_pack_count: `{summary['docx_in_delivery_pack_count']}`",
        f"- ready_for_trial_delivery: `{summary['ready_for_trial_delivery']}`",
        "",
        "## Selfcheck Result",
        "",
        f"- passed_count: `{summary['selfcheck']['passed_count']}`",
        f"- warning_count: `{summary['selfcheck']['warning_count']}`",
        f"- failed_count: `{summary['selfcheck']['failed_count']}`",
        "",
        "## Recommendation",
        "",
        f"- enter_trial_delivery: `{ready}`",
        "- Open `compare_report/report.html` first and review the sections: 建议优先处理、建议人工复核、低优先级提示.",
        "- Open `compare_report/issues.xlsx`; the first sheet is the customer issue list, and the second sheet keeps technical details.",
        "- Open `compare_report/reference_profile_audit.md` for manual, partial, and unsupported rules.",
        "- Send only `delivery_pack.zip` after confirming it contains no `.docx` files.",
        "",
        "## Privacy Boundary",
        "",
        str(summary["privacy_note"]),
        "This command does not upload files, rewrite thesis content, or save full thesis/reference-format text.",
        "",
    ]
    return "\n".join(lines)
