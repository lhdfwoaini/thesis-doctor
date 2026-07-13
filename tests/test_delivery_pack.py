from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "thesis_doctor", *args],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def create_report_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for name in ["report.md", "report.html", "issues.xlsx", "summary.json"]:
        (path / name).write_text(f"placeholder for {name}\n", encoding="utf-8")
    (path / "original_customer.docx").write_bytes(b"must not be packaged")


class DeliveryPackTest(unittest.TestCase):
    def test_help_lists_package_command(self) -> None:
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("package", result.stdout)

    def test_package_generates_zip_with_reports_and_customer_docs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            report_dir = tmp_path / "report"
            create_report_dir(report_dir)
            output_zip = tmp_path / "delivery_pack.zip"

            result = run_cli("package", str(report_dir), "--out", str(output_zip))

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_zip.exists())
            self.assertIn("skipped original docx", result.stdout.lower())
            with zipfile.ZipFile(output_zip) as package:
                names = set(package.namelist())

        self.assertIn("report.md", names)
        self.assertIn("report.html", names)
        self.assertIn("issues.xlsx", names)
        self.assertIn("summary.json", names)
        self.assertIn("customer_report_readme.md", names)
        self.assertIn("issue_code_dictionary.md", names)
        self.assertIn("privacy_delivery_checklist.md", names)
        self.assertIn("DELIVERY_PACKAGE_MANIFEST.md", names)
        self.assertFalse(any(name.lower().endswith(".docx") for name in names))

    def test_package_fails_when_required_report_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            report_dir = tmp_path / "report"
            create_report_dir(report_dir)
            (report_dir / "report.html").unlink()
            output_zip = tmp_path / "delivery_pack.zip"

            result = run_cli("package", str(report_dir), "--out", str(output_zip))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("report.html", result.stderr)

    def test_package_can_write_directory_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            report_dir = tmp_path / "report"
            create_report_dir(report_dir)
            output_dir = tmp_path / "delivery_pack"

            result = run_cli("package", str(report_dir), "--out", str(output_dir))

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((output_dir / "report.md").exists())
            self.assertTrue((output_dir / "customer_report_readme.md").exists())
            self.assertTrue((output_dir / "issue_code_dictionary.md").exists())
            self.assertTrue((output_dir / "privacy_delivery_checklist.md").exists())
            self.assertFalse((output_dir / "original_customer.docx").exists())


if __name__ == "__main__":
    unittest.main()
