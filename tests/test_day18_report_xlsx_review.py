from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare
from thesis_doctor.cli import handle_compare


class _CompareArgs:
    def __init__(self, thesis: Path, reference_format: Path, out_dir: Path) -> None:
        self.thesis = thesis
        self.reference_format = reference_format
        self.out_dir = out_dir
        self.reference_source_type = "auto"


class Day18ReportXlsxReviewTest(unittest.TestCase):
    def test_reference_report_uses_customer_reading_order_and_chinese_headings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis, include_long_private_paragraph=True)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        expected_order = [
            "## 检查结论",
            "## 问题清单",
            "## 交付边界",
            "## 输出文件说明",
        ]
        positions = [report_md.index(title) for title in expected_order]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("Customer Summary", report_md)
        self.assertNotIn("Action Priority", report_md)
        self.assertNotIn("修改优先级说明", report_md)
        self.assertNotIn("Customer Summary", report_html)
        self.assertNotIn("Action Priority", report_html)
        self.assertNotIn("修改优先级说明", report_html)
        self.assertIn("检查结论", report_html)
        self.assertIn("建议人工复核", report_html)

    def test_issues_xlsx_opens_with_customer_columns_and_keeps_technical_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        customer_headers = ["序号", "问题位置", "问题说明", "证据片段", "修改建议"]
        positions = [customer_sheet.index(f"<t>{header}</t>") for header in customer_headers]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("修改优先级", customer_sheet)
        technical_headers = [
            "action_priority",
            "customer_visible_group",
            "severity",
            "code",
            "location",
            "message",
            "evidence_preview",
            "reference_basis",
            "recommended_action",
            "manual_review_hint",
            "checkability",
            "source_rule_id",
            "source_preview",
        ]
        technical_positions = [technical_sheet.index(f"<t>{header}</t>") for header in technical_headers]
        self.assertEqual(technical_positions, sorted(technical_positions))
        self.assertIn("建议", customer_sheet)
        self.assertIn("复核", customer_sheet)
        self.assertIn("issues", summary)


if __name__ == "__main__":
    unittest.main()
