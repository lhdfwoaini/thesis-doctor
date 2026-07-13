from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import LONG_PARAGRAPH, create_minimal_docx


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


class AnalyzeDocxTest(unittest.TestCase):
    def test_rejects_non_docx_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "paper.txt"
            txt_path.write_text("not a docx", encoding="utf-8")

            result = run_cli("analyze", str(txt_path), "--out", str(Path(tmp) / "report"))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("仅支持 .docx 文件", result.stderr)

    def test_analyze_minimal_docx_outputs_report_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "demo.docx"
            create_minimal_docx(docx_path)
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(docx_path), "--out", str(out_dir))

            self.assertEqual(result.returncode, 0, result.stderr)
            report = (out_dir / "report.md").read_text(encoding="utf-8")
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual(summary["file_name"], "demo.docx")
        self.assertEqual(summary["paragraph_count"], 6)
        self.assertEqual(summary["table_count"], 1)
        self.assertEqual(summary["figure_caption_candidate_count"], 1)
        self.assertEqual(summary["table_caption_candidate_count"], 1)
        self.assertTrue(summary["reference_section_found"])
        self.assertEqual(summary["outputs"]["report_md"], "report.md")
        self.assertEqual(summary["outputs"]["report_html"], "report.html")
        self.assertEqual(summary["outputs"]["issues_xlsx"], "issues.xlsx")
        self.assertEqual(summary["outputs"]["summary_json"], "summary.json")
        self.assertNotIn(LONG_PARAGRAPH, report)
        self.assertIn("这是一个用于测试隐私截断的普通段落", report)
        self.assertIn("本报告只保存短定位片段", report)


if __name__ == "__main__":
    unittest.main()
