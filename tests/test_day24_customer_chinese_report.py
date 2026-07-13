from __future__ import annotations

import re
import sys
import tempfile
import unittest
import zipfile
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare
from thesis_doctor.cli import handle_compare
from thesis_doctor.delivery_pack import create_delivery_package


class _CompareArgs:
    def __init__(self, thesis: Path, reference_format: Path, out_dir: Path) -> None:
        self.thesis = thesis
        self.reference_format = reference_format
        self.out_dir = out_dir
        self.reference_source_type = "auto"


FORBIDDEN_CUSTOMER_TERMS = (
    "source_rule_id",
    "source_preview",
    "reference_basis",
    "checkability",
    "technical_details",
    "evidence_preview",
    "recommended_action",
    "customer visible group",
    "manual review",
    "privacy note",
    "footer PAGE field",
    "expected",
    "detected",
    "mismatch",
    "missing",
    "parser",
    "heuristic",
    "run-level",
    "XML",
)


def _html_text(value: str) -> str:
    value = re.sub(r"<script.*?</script>|<style.*?</style>", " ", value, flags=re.S | re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return unescape(value)


class Day24CustomerChineseReportTest(unittest.TestCase):
    def test_customer_report_and_xlsx_first_sheet_are_chinese_and_non_programmatic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn("论文格式体检报告", report_html)
        self.assertIn("检查结论", report_html)
        self.assertIn("问题清单", report_html)
        self.assertIn("论文格式体检报告", report_md)
        self.assertIn('name="客户问题清单"', workbook_xml)
        self.assertIn('name="技术明细"', workbook_xml)
        for header in ("序号", "问题位置", "问题说明", "证据片段", "修改建议"):
            self.assertIn(header, sheet1)
        self.assertNotIn("修改优先级", sheet1)
        customer_visible = _html_text(report_html) + "\n" + report_md + "\n" + sheet1
        for term in FORBIDDEN_CUSTOMER_TERMS:
            self.assertNotIn(term, customer_visible)
        self.assertIn("source_rule_id", sheet2)

    def test_delivery_package_customer_docs_are_chinese_and_keep_docx_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            package = root / "delivery_pack.zip"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            create_delivery_package(out_dir, package, project_root=ROOT)
            with zipfile.ZipFile(package) as archive:
                names = archive.namelist()
                manifest = archive.read("DELIVERY_PACKAGE_MANIFEST.md").decode("utf-8")
                readme = archive.read("customer_report_readme.md").decode("utf-8")

        self.assertEqual(exit_code, 0)
        self.assertFalse([name for name in names if name.lower().endswith(".docx")])
        self.assertIn("交付包清单", manifest)
        self.assertIn("客户报告阅读说明", readme)
        visible_docs = manifest + "\n" + readme
        for term in ("warning", "error", "privacy note", "summary", "technical_details"):
            self.assertNotIn(term, visible_docs.lower())


if __name__ == "__main__":
    unittest.main()
