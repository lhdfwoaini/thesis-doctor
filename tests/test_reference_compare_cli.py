from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_reference_format_docx, create_thesis_for_reference_compare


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


class ReferenceCompareCliTest(unittest.TestCase):
    def test_help_lists_compare_command(self) -> None:
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("compare", result.stdout)

    def test_compare_reports_missing_thesis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "reference.docx"
            create_reference_format_docx(reference_docx)

            result = run_cli(
                "compare",
                "--thesis",
                str(Path(tmp) / "missing.docx"),
                "--reference-format",
                str(reference_docx),
                "--out",
                str(Path(tmp) / "out"),
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("thesis", result.stderr.lower())

    def test_compare_reports_missing_reference_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            thesis_docx = Path(tmp) / "thesis.docx"
            create_thesis_for_reference_compare(thesis_docx)

            result = run_cli(
                "compare",
                "--thesis",
                str(thesis_docx),
                "--reference-format",
                str(Path(tmp) / "missing_reference.docx"),
                "--out",
                str(Path(tmp) / "out"),
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reference", result.stderr.lower())

    def test_compare_generates_reference_mode_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            reference_docx = tmp_path / "reference.docx"
            thesis_docx = tmp_path / "thesis.docx"
            out_dir = tmp_path / "reference_report"
            create_reference_format_docx(reference_docx)
            create_thesis_for_reference_compare(thesis_docx)

            result = run_cli(
                "compare",
                "--thesis",
                str(thesis_docx),
                "--reference-format",
                str(reference_docx),
                "--out",
                str(out_dir),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            for name in ["report.md", "report.html", "issues.xlsx", "summary.json", "reference_profile.json"]:
                self.assertTrue((out_dir / name).exists(), name)

            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            profile = json.loads((out_dir / "reference_profile.json").read_text(encoding="utf-8"))

        self.assertTrue(summary["reference_mode"])
        self.assertEqual(summary["reference_source_file"], "reference.docx")
        self.assertGreater(summary["reference_rule_count"], 0)
        self.assertGreater(summary["template_issue_count"], 0)
        self.assertFalse(summary["content_saved"])
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertIn("PAGE_MARGIN_MISMATCH_BY_REFERENCE", summary["issue_code_counts"])
        self.assertIn("REQUIRED_SECTION_MISSING_BY_REFERENCE", summary["issue_code_counts"])
        self.assertEqual(profile["source_file"], "reference.docx")
        self.assertGreater(len(profile["rules"]), 0)


if __name__ == "__main__":
    unittest.main()
