from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.models import Issue
from thesis_doctor.xlsx_writer import write_issues_xlsx


class XlsxWriterTest(unittest.TestCase):
    def test_writes_customer_sheet_first_and_technical_sheet_second(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, [])

            self.assertTrue(zipfile.is_zipfile(path))
            with zipfile.ZipFile(path) as workbook:
                workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn('name="客户问题清单"', workbook_xml)
        self.assertIn('name="技术明细"', workbook_xml)
        self.assertIn("问题位置", customer_sheet)
        self.assertIn("未发现", customer_sheet)
        self.assertIn("severity", technical_sheet)
        self.assertIn("NO_ISSUE", technical_sheet)

    def test_escapes_xml_cells(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    Issue(
                        id="HTML_ESCAPE_TEST",
                        severity="warning",
                        category="general",
                        location="第 1 段附近",
                        message="<script>&",
                        suggestion="<b>&",
                        evidence="<tag>&",
                    )
                ],
            )

            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("&lt;script&gt;&amp;", customer_sheet)
        self.assertIn("&lt;tag&gt;&amp;", customer_sheet)
        self.assertIn("&lt;script&gt;&amp;", technical_sheet)
        self.assertNotIn("<script>", customer_sheet)


if __name__ == "__main__":
    unittest.main()
