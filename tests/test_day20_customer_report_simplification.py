from __future__ import annotations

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


class Day20CustomerReportSimplificationTest(unittest.TestCase):
    def test_report_html_shows_customer_checklist_without_technical_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn("论文格式体检报告", report_html)
        for heading in ("问题位置", "问题说明", "证据片段", "修改建议"):
            self.assertIn(heading, report_html)
        self.assertNotIn("修改优先级", report_html)
        for technical_label in (
            "source_rule_id",
            "checkability",
            "source_preview",
            "reference_basis",
            "Issue Code",
            "internal category",
            "raw XML",
        ):
            self.assertNotIn(technical_label, report_html)

    def test_issues_xlsx_opens_on_customer_sheet_and_keeps_technical_details_second(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn('name="客户问题清单"', workbook_xml)
        self.assertIn('name="技术明细"', workbook_xml)
        for header in ("序号", "问题位置", "问题说明", "证据片段", "修改建议"):
            self.assertIn(header, sheet1)
        self.assertNotIn("修改优先级", sheet1)
        for technical_header in (
            "source_rule_id",
            "checkability",
            "source_preview",
            "reference_basis",
            "category",
            "code",
        ):
            self.assertNotIn(technical_header, sheet1)
            self.assertIn(technical_header, sheet2)

    def test_customer_actions_avoid_programmer_terms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        customer_text = report_html + sheet1
        self.assertIn("Word/WPS", customer_text)
        for term in ("XML", "run-level", "checkability", "source_rule_id", "heuristic", "parser"):
            self.assertNotIn(term, customer_text)


if __name__ == "__main__":
    unittest.main()
