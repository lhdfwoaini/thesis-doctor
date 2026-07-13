from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs


ROOT = Path(__file__).resolve().parents[1]


def analyze_issue_codes(paragraphs: list[str]) -> tuple[set[str], dict[str, object]]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        docx_path = tmp_path / "cross_refs.docx"
        create_docx_from_paragraphs(docx_path, paragraphs)
        out_dir = tmp_path / "report"
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src")
        result = subprocess.run(
            [sys.executable, "-m", "thesis_doctor", "analyze", str(docx_path), "--out", str(out_dir)],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
        return {issue["code"] for issue in summary["issues"]}, summary


class CrossReferenceChecksTest(unittest.TestCase):
    def test_matching_figure_and_table_references_are_counted(self) -> None:
        issue_codes, summary = analyze_issue_codes(
            [
                "如图1-1所示，流程见表1-1。",
                "图1-1 论文格式体检流程",
                "表1-1 检查项列表",
                "参考文献",
                "[1] 张三. 论文格式研究.",
            ]
        )

        self.assertNotIn("FIGURE_REFERENCE_WITHOUT_CAPTION", issue_codes)
        self.assertNotIn("TABLE_REFERENCE_WITHOUT_CAPTION", issue_codes)
        self.assertEqual(summary["figure_reference_count"], 1)
        self.assertEqual(summary["table_reference_count"], 1)

    def test_missing_caption_references_are_reported(self) -> None:
        issue_codes, summary = analyze_issue_codes(
            [
                "正文提到图2-1，也提到表2-1。",
                "参考文献",
                "[1] 张三. 论文格式研究.",
            ]
        )

        self.assertIn("FIGURE_REFERENCE_WITHOUT_CAPTION", issue_codes)
        self.assertIn("TABLE_REFERENCE_WITHOUT_CAPTION", issue_codes)
        self.assertEqual(summary["missing_figure_caption_reference_count"], 1)
        self.assertEqual(summary["missing_table_caption_reference_count"], 1)


if __name__ == "__main__":
    unittest.main()
