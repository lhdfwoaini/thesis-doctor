from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import prepare_customer_rows, validate_customer_visible_text
from thesis_doctor.report_writer import _html_customer_table
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(
    code: str,
    *,
    location: str = '中文摘要标题“摘 要”',
    evidence: str = '原文：摘 要；检测字号：22 half-points；参考要求：小四（12 磅）',
    message: str = "正文字体与参考文献不一致。",
    action: str = "请在 Word/WPS 中核对字体字号。",
    priority: str = "P1",
    category: str = "reference_typography_layout",
) -> dict[str, str]:
    return {
        "severity": "warning",
        "category": category,
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": action,
        "action_priority": priority,
        "recommended_action": action,
        "reference_basis": "",
        "manual_review_hint": "",
        "checkability": "",
        "source_rule_id": "TECH_RULE",
        "source_preview": "raw source preview",
        "customer_visible_group": "建议优先处理",
    }


class Day28CustomerEvidenceDedupeTest(unittest.TestCase):
    def test_same_abstract_font_and_size_issues_merge_into_one_customer_row(self) -> None:
        rows = [
            _row("BODY_CN_FONT_MISMATCH_BY_REFERENCE", evidence="原文：摘 要；检测中文字体：黑体；参考要求：宋体"),
            _row("BODY_LATIN_FONT_MISMATCH_BY_REFERENCE", evidence="原文：摘 要；检测西文字体：Calibri；参考要求：Times New Roman"),
            _row("BODY_SIZE_MISMATCH_BY_REFERENCE", evidence="原文：摘 要；检测字号：22 half-points；参考要求：小四（12 磅）"),
        ]

        customer_rows = prepare_customer_rows(rows)

        self.assertEqual(len(customer_rows), 1)
        merged = customer_rows[0]
        self.assertIn("字体或字号", merged["customer_message"])
        self.assertIn("中文字体", merged["customer_evidence"])
        self.assertIn("西文字体", merged["customer_evidence"])
        self.assertIn("字号", merged["customer_evidence"])
        self.assertIn("11 磅", merged["customer_evidence"])
        self.assertNotIn("half-points", merged["customer_evidence"])
        self.assertNotIn("参考文献不一致", merged["customer_message"])
        self.assertIn("参考格式不一致", merged["customer_message"])

    def test_generic_placeholder_issue_is_hidden_from_customer_rows(self) -> None:
        rows = [
            _row(
                "EMPTY_PARAGRAPH_TOO_MANY",
                location="第 4 段附近",
                evidence="该项属于版式抽样复核，建议打开 Word/WPS 对照学校模板确认。",
                message="该处格式存在需要复核的风险。",
                action="建议打开模板确认。",
                category="general",
            )
        ]

        self.assertEqual(prepare_customer_rows(rows), [])

    def test_header_footer_page_number_family_is_merged_once(self) -> None:
        rows = [
            _row("PAGE_NUMBER_FIELD_MISSING_BY_REFERENCE", category="reference_header_footer", evidence="fmt=None start=None", priority="P1"),
            _row("ODD_EVEN_HEADER_RULE_MANUAL_REVIEW_BY_REFERENCE", category="reference_header_footer", evidence="evenAndOdd cannot be confirmed", priority="P2"),
            _row("PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE", category="reference_header_footer", evidence="PAGE field not reliable", priority="P2"),
        ]

        customer_rows = prepare_customer_rows(rows)

        self.assertEqual(len(customer_rows), 1)
        self.assertEqual(customer_rows[0]["action_priority"], "P2")
        self.assertEqual(customer_rows[0]["customer_location"], "全文页眉、页脚与页码")
        self.assertIn("自动页码字段", customer_rows[0]["customer_evidence"])
        self.assertIn("奇偶页", customer_rows[0]["customer_evidence"])

    def test_caption_group_summary_is_not_a_fake_customer_evidence_row(self) -> None:
        rows = [
            _row(
                "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                location="grouped",
                evidence="report.html 仅展示前 5 个样例；完整逐条明细请查看 issues.xlsx。",
                message="共有 39 个表格需要人工复核表题位置。",
                action="请查看 issues.xlsx。",
                priority="P2",
                category="reference_caption_position",
            ),
            _row(
                "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                location="表题“模型参数设置”附近",
                evidence="表题：模型参数设置",
                message="表题与表格位置关系需要复核。",
                action="请在 Word/WPS 中检查表题是否位于对应表格上方。",
                priority="P2",
                category="reference_caption_position",
            ),
        ]

        html = _html_customer_table(rows)

        self.assertNotIn("report.html", html)
        self.assertNotIn("仅展示前 5 个样例", html)
        self.assertNotIn("共有 39 个表格", html)
        self.assertIn("模型参数设置", html)

    def test_xlsx_customer_sheet_is_clean_but_technical_sheet_keeps_original(self) -> None:
        rows = [
            _row("BODY_SIZE_MISMATCH_BY_REFERENCE", evidence="原文：摘 要；检测字号：22 half-points；参考要求：小四（12 磅）"),
            _row("BODY_LINE_SPACING_MISMATCH_BY_REFERENCE", location="1.1 第 1 段", evidence="原文：北江作为……；检测行距：278 twips；参考要求：1.5 倍行距"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, rows)
            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        validate_customer_visible_text(customer_sheet)
        self.assertIn("11 磅", customer_sheet)
        self.assertIn("约 13.9 磅", customer_sheet)
        self.assertIn("22 half-points", technical_sheet)
        self.assertIn("278 twips", technical_sheet)

    def test_quality_gate_rejects_customer_visible_diagnostic_text(self) -> None:
        with self.assertRaises(AssertionError):
            validate_customer_visible_text("检测字号：22 half-points；fmt=None；该处格式存在需要复核的风险。")


if __name__ == "__main__":
    unittest.main()
