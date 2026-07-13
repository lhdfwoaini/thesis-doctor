from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import LONG_PARAGRAPH, create_docx_from_paragraphs, create_minimal_docx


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


class ReportExportsTest(unittest.TestCase):
    def test_analyze_generates_all_delivery_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "demo.docx"
            create_minimal_docx(docx_path)
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(docx_path), "--out", str(out_dir))

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out_dir / "report.md").exists())
            self.assertTrue((out_dir / "report.html").exists())
            self.assertTrue((out_dir / "issues.xlsx").exists())
            self.assertTrue((out_dir / "summary.json").exists())
            self.assertIn("report.html", result.stdout)
            self.assertIn("issues.xlsx", result.stdout)

    def test_report_html_escapes_preview_and_omits_full_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "privacy_html.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "第一章 绪论",
                    "<script><b>& private marker [99]",
                    LONG_PARAGRAPH,
                    "参考文献",
                    "[1] 张三. 论文格式研究.",
                ],
            )
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(docx_path), "--out", str(out_dir))
            self.assertEqual(result.returncode, 0, result.stderr)
            html = (out_dir / "report.html").read_text(encoding="utf-8")

        self.assertIn("论文格式体检报告", html)
        self.assertIn("问题明细", html)
        self.assertIn("隐私与合规声明", html)
        self.assertIn("&lt;script&gt;&lt;b&gt;&amp;", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>", html)
        self.assertNotIn(LONG_PARAGRAPH, html)

    def test_issues_xlsx_is_valid_zip_with_headers_and_short_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "issues.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "第一章 绪论",
                    LONG_PARAGRAPH + " [99]",
                    "参考文献",
                    "[1] 张三. 论文格式研究.",
                ],
            )
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(docx_path), "--out", str(out_dir))
            self.assertEqual(result.returncode, 0, result.stderr)
            xlsx_path = out_dir / "issues.xlsx"

            self.assertTrue(zipfile.is_zipfile(xlsx_path))
            with zipfile.ZipFile(xlsx_path) as workbook:
                names = set(workbook.namelist())
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("xl/workbook.xml", names)
        self.assertIn("xl/worksheets/sheet1.xml", names)
        self.assertIn("xl/worksheets/sheet2.xml", names)
        for header in ["问题位置", "问题说明", "证据片段", "修改建议"]:
            self.assertIn(header, customer_sheet)
        self.assertNotIn("修改优先级", customer_sheet)
        for header in ["severity", "category", "code", "location", "message", "evidence_preview", "suggestion"]:
            self.assertIn(header, technical_sheet)
        self.assertNotIn(LONG_PARAGRAPH, customer_sheet)
        self.assertNotIn(LONG_PARAGRAPH, technical_sheet)

    def test_summary_json_contains_delivery_outputs_and_category_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "summary.docx"
            create_minimal_docx(docx_path)
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(docx_path), "--out", str(out_dir))
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual(summary["outputs"]["report_md"], "report.md")
        self.assertEqual(summary["outputs"]["report_html"], "report.html")
        self.assertEqual(summary["outputs"]["issues_xlsx"], "issues.xlsx")
        self.assertEqual(summary["outputs"]["summary_json"], "summary.json")
        self.assertIn("category_counts", summary)
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertFalse(summary["content_saved"])


if __name__ == "__main__":
    unittest.main()
