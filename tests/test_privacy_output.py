from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import LONG_PARAGRAPH, create_docx_from_paragraphs


ROOT = Path(__file__).resolve().parents[1]


class PrivacyOutputTest(unittest.TestCase):
    def test_report_and_summary_do_not_contain_full_long_paragraph(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "privacy.docx"
            create_docx_from_paragraphs(
                docx_path,
                ["第1章 绪论", LONG_PARAGRAPH, "摘要", "关键词", "图1-1 模型", "参考文献"],
            )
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

            self.assertEqual(result.returncode, 0, result.stderr)
            report = (out_dir / "report.md").read_text(encoding="utf-8")
            summary_text = (out_dir / "summary.json").read_text(encoding="utf-8")
            summary = json.loads(summary_text)

        self.assertNotIn(LONG_PARAGRAPH, report)
        self.assertNotIn(LONG_PARAGRAPH, summary_text)
        self.assertIn("这是一个用于测试隐私截断的普通段落", report)
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertFalse(summary["content_saved"])

    def test_reference_checks_do_not_save_private_full_text(self) -> None:
        private_sentence = LONG_PARAGRAPH + " [99]"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "privacy_reference.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "第1章 绪论",
                    private_sentence,
                    "参考文献",
                    "[1] 张三. 论文格式研究.",
                ],
            )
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

            self.assertEqual(result.returncode, 0, result.stderr)
            report = (out_dir / "report.md").read_text(encoding="utf-8")
            summary_text = (out_dir / "summary.json").read_text(encoding="utf-8")

        self.assertNotIn(private_sentence, report)
        self.assertNotIn(private_sentence, summary_text)


if __name__ == "__main__":
    unittest.main()
