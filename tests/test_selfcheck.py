from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare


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


class SelfcheckCliTest(unittest.TestCase):
    def test_selfcheck_writes_report_and_summary_for_reference_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            report_dir = root / "report"
            delivery_pack = root / "delivery.zip"
            selfcheck_dir = root / "selfcheck"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            compare = run_cli(
                "compare",
                "--thesis",
                str(thesis),
                "--reference-format",
                str(reference),
                "--out",
                str(report_dir),
            )
            self.assertEqual(compare.returncode, 0, compare.stderr)
            package = run_cli("package", str(report_dir), "--out", str(delivery_pack))
            self.assertEqual(package.returncode, 0, package.stderr)

            result = run_cli(
                "selfcheck",
                "--reference-format",
                str(reference),
                "--report-dir",
                str(report_dir),
                "--delivery-pack",
                str(delivery_pack),
                "--out",
                str(selfcheck_dir),
            )
            summary = json.loads((selfcheck_dir / "selfcheck_summary.json").read_text(encoding="utf-8"))
            report = (selfcheck_dir / "selfcheck_report.md").read_text(encoding="utf-8")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(summary["ok"])
        self.assertFalse(summary["strict"])
        self.assertEqual(summary["docx_in_delivery_pack_count"], 0)
        self.assertGreater(summary["passed_count"], 0)
        self.assertIn("reference_format", summary)
        self.assertIn("report_dir", summary)
        self.assertIn("delivery_pack", summary)
        self.assertIn("Privacy Note", report)
        self.assertIn("Delivery Pack Check", report)

    def test_selfcheck_strict_fails_when_delivery_pack_contains_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_zip = root / "bad_delivery.zip"
            out_dir = root / "selfcheck"
            with zipfile.ZipFile(bad_zip, "w") as archive:
                archive.writestr("report.md", "ok")
                archive.writestr("original.docx", b"must fail")

            result = run_cli(
                "selfcheck",
                "--delivery-pack",
                str(bad_zip),
                "--out",
                str(out_dir),
                "--strict",
            )
            summary = json.loads((out_dir / "selfcheck_summary.json").read_text(encoding="utf-8"))

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(summary["ok"])
        self.assertEqual(summary["docx_in_delivery_pack_count"], 1)
        self.assertGreater(summary["failed_count"], 0)


if __name__ == "__main__":
    unittest.main()
