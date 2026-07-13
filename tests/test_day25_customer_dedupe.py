from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.report_writer import _format_customer_rows_md, _html_customer_table
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(code: str, location: str, evidence: str, *, category: str = "citations") -> dict[str, str]:
    return {
        "severity": "warning",
        "category": category,
        "code": code,
        "location": location,
        "message": "参考文献或正文引用存在需要人工核对的项目。",
        "evidence_preview": evidence,
        "suggestion": "请核对参考文献。",
        "action_priority": "P1",
        "recommended_action": "请核对参考文献。",
        "reference_basis": "",
        "manual_review_hint": "",
        "customer_visible_group": "建议优先处理",
        "checkability": "",
        "source_rule_id": "",
        "source_preview": "",
    }


class Day25CustomerDedupeTest(unittest.TestCase):
    def test_same_location_citation_family_is_shown_once_in_customer_report(self) -> None:
        rows = [
            _row("CITATION_NUMBER_OUT_OF_RANGE", "paragraph 114", "[99]"),
            _row("CITATION_WITHOUT_REFERENCE_ITEM", "paragraph 114", "[99]"),
        ]

        md = "\n".join(_format_customer_rows_md(rows, empty_text="none"))
        html = _html_customer_table(rows)

        self.assertEqual(md.count("第 114 段附近"), 1)
        self.assertEqual(html.count("第 114 段附近"), 1)
        self.assertEqual(md.count("正文引用 [99] 超出当前识别到的参考文献编号范围"), 1)
        self.assertEqual(html.count("正文引用 [99] 超出当前识别到的参考文献编号范围"), 1)

    def test_xlsx_customer_sheet_is_deduped_but_technical_sheet_keeps_all_rows(self) -> None:
        rows = [
            _row("CITATION_NUMBER_OUT_OF_RANGE", "paragraph 114", "[99]"),
            _row("CITATION_WITHOUT_REFERENCE_ITEM", "paragraph 114", "[99]"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, rows)
            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn('ref="A1:E2"', customer_sheet)
        self.assertIn('ref="A1:O3"', technical_sheet)
        self.assertEqual(customer_sheet.count("第 114 段附近"), 1)
        self.assertEqual(technical_sheet.count("paragraph 114"), 2)

    def test_different_locations_are_not_merged(self) -> None:
        rows = [
            _row("CITATION_NUMBER_OUT_OF_RANGE", "paragraph 114", "[99]"),
            _row("CITATION_WITHOUT_REFERENCE_ITEM", "paragraph 118", "[99]"),
        ]

        md = "\n".join(_format_customer_rows_md(rows, empty_text="none"))

        self.assertIn("第 114 段附近", md)
        self.assertIn("第 118 段附近", md)
        self.assertEqual(md.count("请核对正文引用 [99]"), 2)

    def test_caption_grouping_is_not_removed_by_reference_dedupe(self) -> None:
        rows = [
            _row(
                "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                f"table {index}",
                f"table {index}",
                category="reference_table_caption_position",
            )
            for index in range(1, 4)
        ]

        md = "\n".join(_format_customer_rows_md(rows, empty_text="none"))

        self.assertNotIn("同类问题汇总", md)
        self.assertIn("表题位置需要人工复核", md)
        self.assertNotIn("P2 建议复核", md)


if __name__ == "__main__":
    unittest.main()
