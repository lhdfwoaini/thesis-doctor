from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.delivery_pack import create_delivery_package


class DeliveryPackReferencePrivacyTest(unittest.TestCase):
    def test_package_includes_reference_audit_and_excludes_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report_dir = root / "report"
            docs_dir = root / "docs"
            report_dir.mkdir()
            docs_dir.mkdir()
            for name in ("report.md", "report.html", "summary.json", "reference_profile.json", "reference_profile_audit.md"):
                (report_dir / name).write_text("short preview only", encoding="utf-8")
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
                names = package.namelist()

        self.assertIn("reference_profile_audit.md", result.included_files)
        self.assertIn("reference_profile_audit.md", names)
        self.assertNotIn("original.docx", names)
        self.assertEqual(result.skipped_docx_files, ("original.docx",))


if __name__ == "__main__":
    unittest.main()
