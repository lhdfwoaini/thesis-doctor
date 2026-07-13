from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import LONG_PARAGRAPH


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


class DemoCommandTest(unittest.TestCase):
    def test_help_lists_demo_command(self) -> None:
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("demo", result.stdout)

    def test_demo_command_generates_docx_and_four_report_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "demo_report"

            result = run_cli("demo", "--out", str(out_dir))

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out_dir / "demo_input.docx").exists())
            self.assertTrue((out_dir / "report.md").exists())
            self.assertTrue((out_dir / "report.html").exists())
            self.assertTrue((out_dir / "issues.xlsx").exists())
            self.assertTrue((out_dir / "summary.json").exists())
            self.assertIn("demo_input.docx", result.stdout)
            self.assertIn("report.html", result.stdout)

            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.md").read_text(encoding="utf-8")
            html = (out_dir / "report.html").read_text(encoding="utf-8")

        self.assertEqual(summary["file_name"], "demo_input.docx")
        self.assertGreaterEqual(summary["paragraph_count"], 8)
        self.assertGreaterEqual(summary["table_count"], 1)
        self.assertIn("issue_count", summary)
        self.assertIn("outputs", summary)
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertFalse(summary["content_saved"])
        self.assertNotIn(LONG_PARAGRAPH, report)
        self.assertNotIn(LONG_PARAGRAPH, html)


if __name__ == "__main__":
    unittest.main()
