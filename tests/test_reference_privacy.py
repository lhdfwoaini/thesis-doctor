from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import LONG_PARAGRAPH, create_reference_format_docx, create_thesis_for_reference_compare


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


class ReferencePrivacyTest(unittest.TestCase):
    def test_compare_outputs_do_not_save_thesis_full_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            reference_docx = tmp_path / "reference.docx"
            thesis_docx = tmp_path / "thesis.docx"
            out_dir = tmp_path / "reference_report"
            create_reference_format_docx(reference_docx)
            create_thesis_for_reference_compare(thesis_docx, include_long_private_paragraph=True)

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
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            profile = (out_dir / "reference_profile.json").read_text(encoding="utf-8")

        self.assertNotIn(LONG_PARAGRAPH, report_md)
        self.assertNotIn(LONG_PARAGRAPH, report_html)
        self.assertNotIn(LONG_PARAGRAPH, json.dumps(summary, ensure_ascii=False))
        self.assertNotIn(LONG_PARAGRAPH, profile)
        self.assertFalse(summary["content_saved"])
        self.assertEqual(summary["privacy_mode"], "preview_only")


if __name__ == "__main__":
    unittest.main()
