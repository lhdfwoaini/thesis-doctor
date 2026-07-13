from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare
from thesis_doctor.cli import handle_compare
from thesis_doctor.delivery_pack import create_delivery_package


class _CompareArgs:
    def __init__(self, thesis: Path, reference_format: Path, out_dir: Path) -> None:
        self.thesis = thesis
        self.reference_format = reference_format
        self.out_dir = out_dir
        self.reference_source_type = "auto"


class V02StabilizationOutputsTest(unittest.TestCase):
    def test_compare_summary_contains_v02_delivery_readiness_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual(exit_code, 0)
        self.assertEqual(summary["report_version"], "v0.2-reference-compare")
        self.assertEqual(summary["mode"], "reference_compare")
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertFalse(summary["content_saved"])
        self.assertFalse(summary["reference_content_saved"])
        self.assertFalse(summary["original_docx_packaged"])
        self.assertFalse(summary["reference_docx_packaged"])
        self.assertIn("customer_readiness", summary)
        self.assertIn("ready_for_trial_delivery", summary["customer_readiness"])
        self.assertIn("manual_review_count", summary["customer_readiness"])
        self.assertIn("unsupported_count", summary["customer_readiness"])
        self.assertIn("high_priority_count", summary["customer_readiness"])
        self.assertIn("medium_priority_count", summary["customer_readiness"])
        self.assertIn("info_count", summary["customer_readiness"])
        self.assertIn("reference_profile_audit_md", summary["outputs"])

    def test_compare_report_and_audit_are_customer_readable_without_full_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis, include_long_private_paragraph=True)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")
            audit_md = (out_dir / "reference_profile_audit.md").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn("检查结论", report_md)
        self.assertIn("建议优先处理", report_md)
        self.assertIn("交付边界", report_md)
        self.assertIn("建议人工复核", report_md)
        self.assertIn("检查结论", report_html)
        self.assertIn("Auto-checkable Rules", audit_md)
        self.assertIn("Partially Checkable Rules", audit_md)
        self.assertIn("Manual Review Rules", audit_md)
        self.assertIn("Unsupported Rules", audit_md)
        self.assertIn("manual_review_tip", audit_md)
        self.assertNotIn("DAY10_FULL_REFERENCE_PARAGRAPH_SHOULD_NOT_BE_SAVED", audit_md)

    def test_delivery_pack_includes_v02_customer_docs_and_excludes_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report_dir = root / "report"
            docs_dir = root / "docs"
            report_dir.mkdir()
            docs_dir.mkdir()
            for name in (
                "report.md",
                "report.html",
                "summary.json",
                "reference_profile.json",
                "reference_profile_audit.md",
            ):
                (report_dir / name).write_text("preview only", encoding="utf-8")
            (report_dir / "issues.xlsx").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            (report_dir / "original.docx").write_bytes(b"not included")
            for name in (
                "customer_report_readme.md",
                "issue_code_dictionary.md",
                "privacy_delivery_checklist.md",
                "customer_faq_reference_compare.md",
                "v02_pretrial_checklist.md",
            ):
                (docs_dir / name).write_text("customer doc", encoding="utf-8")

            zip_path = root / "pack.zip"
            result = create_delivery_package(report_dir, zip_path, project_root=root)
            with zipfile.ZipFile(zip_path) as package:
                names = set(package.namelist())
                manifest = package.read("DELIVERY_PACKAGE_MANIFEST.md").decode("utf-8")

        self.assertIn("customer_faq_reference_compare.md", result.included_files)
        self.assertIn("v02_pretrial_checklist.md", result.included_files)
        self.assertIn("customer_faq_reference_compare.md", names)
        self.assertIn("v02_pretrial_checklist.md", names)
        self.assertIn("交付包清单", manifest)
        self.assertIn("不包含客户原始论文 docx", manifest)
        self.assertFalse(any(name.lower().endswith(".docx") for name in names))


if __name__ == "__main__":
    unittest.main()
