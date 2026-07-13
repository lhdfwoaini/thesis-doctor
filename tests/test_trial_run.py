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


class TrialRunCliTest(unittest.TestCase):
    def test_trial_run_chains_compare_package_and_strict_selfcheck(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "trial_run"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            result = run_cli(
                "trial-run",
                "--thesis",
                str(thesis),
                "--reference-format",
                str(reference),
                "--out",
                str(out_dir),
                "--strict",
            )

            summary = json.loads((out_dir / "trial_run_summary.json").read_text(encoding="utf-8"))
            report = (out_dir / "TRIAL_RUN_SUMMARY.md").read_text(encoding="utf-8")
            with zipfile.ZipFile(out_dir / "delivery_pack.zip") as archive:
                package_names = archive.namelist()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out_dir / "compare_report" / "report.md").is_file())
            self.assertTrue((out_dir / "compare_report" / "issues.xlsx").is_file())
            self.assertTrue((out_dir / "selfcheck" / "selfcheck_summary.json").is_file())
            self.assertTrue(summary["ready_for_trial_delivery"])
            self.assertTrue(summary["privacy_passed"])
            self.assertTrue(summary["strict_passed"])
            self.assertEqual(summary["docx_in_delivery_pack_count"], 0)
            self.assertEqual(summary["compare_report_dir"], "compare_report")
            self.assertEqual(summary["delivery_pack_path"], "delivery_pack.zip")
            self.assertIn("thesis.docx", report)
            self.assertIn("reference.docx", report)
            self.assertFalse(any(name.lower().endswith(".docx") for name in package_names))


if __name__ == "__main__":
    unittest.main()
