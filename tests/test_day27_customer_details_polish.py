from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.report_writer import _day27_typography_details_html, _html_customer_table
from thesis_doctor.xlsx_writer import write_issues_xlsx


BANNED_CUSTOMER_TOKENS = [
    "sampled",
    "section_heading",
    "chapter_heading",
    "level_3",
    "fmt=None",
    "start=None",
    "False",
    "PAGE field",
    "XML",
    "source_rule_id",
    "source_preview",
    "checkability",
    "technical_details",
]


def _row(
    code: str,
    *,
    location: str = "3.1 第 2 段",
    evidence: str = "模型边界条件设置如下",
    message: str = "正文中文字体疑似不符合参考格式要求。",
    suggestion: str = "请在 Word/WPS 中核对该处字体和字号。",
    action_priority: str = "P1",
) -> dict[str, str]:
    return {
        "severity": "warning",
        "category": "reference_typography_layout",
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": suggestion,
        "action_priority": action_priority,
        "recommended_action": suggestion,
        "reference_basis": "",
        "manual_review_hint": "",
        "checkability": "",
        "source_rule_id": "",
        "source_preview": "",
        "customer_visible_group": "建议优先处理",
    }


class Day27CustomerDetailsPolishTest(unittest.TestCase):
    def test_typography_overview_has_customer_visible_detail_rows(self) -> None:
        rows = [
            _row("BODY_CN_FONT_MISMATCH_BY_REFERENCE", evidence="模型边界条件设置如下"),
            _row("BODY_SIZE_MISMATCH_BY_REFERENCE", location="3.1 第 3 段", evidence="参数率定结果见表"),
        ]

        html = _day27_typography_details_html(rows)

        self.assertIn("字体字号与段落格式问题已纳入上方统一客户问题清单", html)
        self.assertIn("避免同一问题重复出现", html)
        self.assertNotIn("<table", html)

    def test_customer_report_cleans_manual_review_role_and_page_field_diagnostics(self) -> None:
        row = _row(
            "PAGE_NUMBER_FIELD_MISSING_BY_REFERENCE",
            location="sampled section_heading_level_3",
            evidence="检测到页码结构：域=False, fmt=None, start=None",
            message="sampled section_heading_level_3",
            suggestion="source_rule_id=HEADER_FOOTER; checkability=manual; PAGE field fmt=None start=None",
            action_priority="P2",
        )

        html = _html_customer_table([row])

        for token in BANNED_CUSTOMER_TOKENS:
            self.assertNotIn(token, html)
        self.assertIn("三级标题", html)
        self.assertIn("自动页码", html)
        self.assertIn("Word/WPS", html)

    def test_xlsx_customer_sheet_is_clean_and_technical_sheet_keeps_raw_details(self) -> None:
        row = _row(
            "HEADING_STYLE_MISMATCH_BY_REFERENCE",
            location="sampled chapter_heading",
            evidence="sampled chapter_heading | fmt=None | start=None",
            message="sampled chapter_heading",
            suggestion="source_rule_id=SECTION_RULE; source_preview=chapter_heading; checkability=manual",
            action_priority="P2",
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, [row])
            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        for token in BANNED_CUSTOMER_TOKENS:
            self.assertNotIn(token, customer_sheet)
        self.assertIn("章标题", customer_sheet)
        self.assertIn("标题样式需要复核", customer_sheet)
        self.assertIn("sampled chapter_heading", technical_sheet)
        self.assertIn("source_rule_id=SECTION_RULE", technical_sheet)


if __name__ == "__main__":
    unittest.main()
