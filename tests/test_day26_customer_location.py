from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_location import enrich_customer_locations, format_customer_location
from thesis_doctor.models import DocumentSnapshot, ParagraphInfo
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _paragraph(index: int, text: str, *, heading: bool = False, figure: bool = False, table: bool = False) -> ParagraphInfo:
    return ParagraphInfo(
        index=index,
        text_preview=text,
        text_length=len(text),
        is_empty=not text,
        is_heading_candidate=heading,
        is_figure_caption_candidate=figure,
        is_table_caption_candidate=table,
        text_for_checks=text,
    )


def _snapshot() -> DocumentSnapshot:
    paragraphs = [
        _paragraph(1, "摘 要", heading=True),
        _paragraph(2, "摘要正文"),
        _paragraph(3, "3 模型设置", heading=True),
        _paragraph(4, "3.1 计算网格", heading=True),
        _paragraph(5, "第一个正文段落"),
        _paragraph(6, "第二个正文段落"),
        _paragraph(7, "2.2.2 洪枯水特征", heading=True),
        _paragraph(8, "图1-2 技术路线图", figure=True),
        _paragraph(9, "表3-7 模型参数", table=True),
    ]
    return DocumentSnapshot(
        file_name="demo.docx",
        file_size_bytes=1,
        paragraph_count=len(paragraphs),
        table_count=0,
        heading_candidate_count=3,
        figure_caption_candidate_count=1,
        table_caption_candidate_count=1,
        reference_section_found=False,
        parse_warnings=[],
        paragraphs=paragraphs,
    )


def _row(code: str, location: str, evidence: str, category: str = "general") -> dict[str, str]:
    return {
        "severity": "warning",
        "category": category,
        "code": code,
        "location": location,
        "message": "问题",
        "evidence_preview": evidence,
        "suggestion": "建议",
        "action_priority": "P1",
        "recommended_action": "建议",
        "reference_basis": "",
        "manual_review_hint": "",
        "customer_visible_group": "建议优先处理",
        "checkability": "",
        "source_rule_id": "",
        "source_preview": "",
    }


class Day26CustomerLocationTest(unittest.TestCase):
    def test_body_issue_uses_section_and_local_paragraph_number(self) -> None:
        row = _row("BODY_SIZE_MISMATCH_BY_REFERENCE", "paragraph 6", "第二个正文段落")

        self.assertEqual(format_customer_location(row, _snapshot()), "3.1 第 2 段")

    def test_heading_issue_uses_heading_number_and_text(self) -> None:
        row = _row("HEADING_NUMBER_DUPLICATE", "paragraph 7", "2.2.2 洪枯水特征")

        self.assertEqual(format_customer_location(row, _snapshot()), "2.2.2 洪枯水特征 标题处")

    def test_figure_issue_uses_figure_number_from_evidence(self) -> None:
        row = _row("FIGURE_REFERENCE_WITHOUT_CAPTION", "paragraph 8", "本文的技术路线如图1-2所示", "cross_references")

        self.assertEqual(format_customer_location(row, _snapshot()), "图 1-2 附近")

    def test_table_issue_uses_table_number_from_evidence(self) -> None:
        row = _row("TABLE_REFERENCE_WITHOUT_CAPTION", "paragraph 9", "相关参数见表3-7", "cross_references")

        self.assertEqual(format_customer_location(row, _snapshot()), "表 3-7 附近")

    def test_fallback_keeps_global_paragraph_number(self) -> None:
        row = _row("GENERAL", "paragraph 99", "")

        self.assertEqual(format_customer_location(row, _snapshot()), "第 99 段附近")

    def test_xlsx_customer_sheet_uses_customer_location_and_technical_keeps_original(self) -> None:
        rows = enrich_customer_locations([_row("BODY_SIZE_MISMATCH_BY_REFERENCE", "paragraph 6", "第二个正文段落")], _snapshot())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, rows)
            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("3.1 第 2 段", customer_sheet)
        self.assertIn("paragraph 6", technical_sheet)


if __name__ == "__main__":
    unittest.main()
