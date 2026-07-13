from __future__ import annotations

import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import customer_display_row, prepare_customer_rows
from thesis_doctor.models import DocumentSnapshot, Issue, ParagraphInfo
from thesis_doctor.report_writer import _write_reference_report_html
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(
    code: str,
    *,
    location: str = "1.1 第 1 段",
    evidence: str = "p1 role=body cn_font=宋体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系",
    message: str = "正文文字字体可能与参考格式不一致。",
    reference_basis: str = "参考格式依据：数字和字母： Times New Roman体",
    source_preview: str = "数字和字母： Times New Roman体",
    source_rule_id: str = "BODY_LATIN_FONT_MISMATCH",
    category: str = "reference_typography_layout",
    priority: str = "P2",
    checkability: str = "auto",
    suggestion: str = "source_preview=数字和字母： Times New Roman体; checkability=auto; confidence=0.9",
) -> dict[str, str]:
    return {
        "severity": "info",
        "category": category,
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": suggestion,
        "action_priority": priority,
        "recommended_action": "请按参考格式统一设置。",
        "reference_basis": reference_basis,
        "manual_review_hint": "",
        "customer_visible_group": "建议复核",
        "checkability": checkability,
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
    }


class Day30CustomerReportConsistencyTest(unittest.TestCase):
    def test_chapter_heading_does_not_reuse_section3_requirement(self) -> None:
        display = customer_display_row(
            _row(
                "CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                location="章标题“第一章 绪论”",
                evidence="p12 role=chapter_heading font=黑体 size=18.0 preview=第一章 绪论",
                message="标题样式可能与参考格式不一致。",
                reference_basis="参考格式依据：各节三级标题：小四号黑体，居左",
                source_preview="各节三级标题：小四号黑体，居左",
                source_rule_id="SECTION3_HEADING_STYLE_MISMATCH",
                category="reference_heading_style",
                priority="P2",
                checkability="partial",
            )
        )

        self.assertIn("章标题", display["requirement_scope"])
        self.assertNotIn("三级标题", display["customer_action"])
        self.assertNotIn("建议按三级标题要求设置", display["customer_action"])

    def test_customer_rows_are_globally_deduped_with_highest_priority(self) -> None:
        rows = [
            _row("BODY_LATIN_FONT_MISMATCH_BY_REFERENCE", priority="P2"),
            _row("BODY_LATIN_FONT_MISMATCH_BY_REFERENCE", priority="P1"),
        ]

        prepared = prepare_customer_rows(rows)

        self.assertEqual(1, len(prepared))
        self.assertEqual("P1", prepared[0]["action_priority"])

    def test_p1_excludes_pure_manual_confirmation_items(self) -> None:
        prepared = prepare_customer_rows(
            [
                _row(
                    "HEADER_FOOTER_MISSING_BY_REFERENCE",
                    location="页眉/页脚",
                    evidence="检测到页眉/页脚引用数量：0/0",
                    message="页眉、页脚或页码设置可能与参考格式不一致。",
                    reference_basis="参考格式依据：页眉：五号宋体，居中",
                    source_preview="页眉：五号宋体，居中",
                    source_rule_id="HEADER_FOOTER_MISSING",
                    category="reference_header_footer",
                    priority="P1",
                    checkability="manual",
                    suggestion="source_preview=页眉：五号宋体，居中; checkability=manual; confidence=0.7",
                ),
                _row(
                    "FIGURE_REFERENCE_WITHOUT_CAPTION",
                    location="图 1-2 附近",
                    evidence="本文的技术路线如图1-2所示",
                    message="图题编号、位置或文字格式需要复核。",
                    category="cross_references",
                    priority="P1",
                    checkability="manual",
                    suggestion="请逐个核对图题是否紧邻对应图片。",
                ),
            ]
        )

        self.assertTrue(prepared)
        self.assertTrue(all(row["action_priority"] != "P1" for row in prepared))

    def test_citation_problem_shows_specific_number(self) -> None:
        display = customer_display_row(
            _row(
                "CITATION_NUMBER_OUT_OF_RANGE",
                location="3.2.2 第 5 段",
                evidence="其中：为随时间变化的日照强度；为一天中白天所在的比例[81]。",
                message="参考文献或正文引用存在需要人工核对的项目。",
                category="citations",
                priority="P1",
                reference_basis="通用格式体检规则",
                source_preview="",
                source_rule_id="",
            )
        )

        self.assertIn("[81]", display["customer_message"])
        self.assertIn("[81]", display["customer_evidence"])
        self.assertNotIn("疑似不一致", display["customer_message"])

    def test_figure_reference_sentence_is_not_treated_as_caption_evidence(self) -> None:
        display = customer_display_row(
            _row(
                "FIGURE_REFERENCE_WITHOUT_CAPTION",
                location="图 1-2 附近",
                evidence="本文的技术路线如图1-2所示",
                message="图题编号、位置或文字格式需要复核。",
                category="cross_references",
                priority="P1",
                reference_basis="参考格式依据：图题置于图下",
                source_preview="图题置于图下",
                source_rule_id="FIGURE_CAPTION_BELOW",
                checkability="manual",
            )
        )

        self.assertEqual("P2", display["action_priority"])
        self.assertIn("正文提及图1-2", display["customer_evidence"])
        self.assertIn("无法仅根据文档结构确认图题是否位于图片下方", display["customer_evidence"])
        self.assertNotIn("明显差异", display["customer_action"])

    def test_customer_locations_do_not_use_generic_placeholders(self) -> None:
        rows = prepare_customer_rows(
            [
                _row(
                    "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    location="sampled section_heading_level_3",
                    evidence="p72 role=section_heading_level_3 font=Cambria Math size=12.0 preview=（2）坐标系下的基本控制方程：",
                    message="标题样式可能与参考格式不一致。",
                    reference_basis="参考格式依据：各节三级标题：小四号黑体，居左",
                    source_preview="各节三级标题：小四号黑体，居左",
                    source_rule_id="SECTION3_HEADING_STYLE_MISMATCH",
                    category="reference_heading_style",
                    priority="P2",
                ),
                _row("BODY_SIZE_MISMATCH_BY_REFERENCE", location="正文样式", evidence="检测到正文字号：22 half-points"),
            ]
        )
        locations = "\n".join(row["customer_location"] for row in rows)

        for banned in ("三级标题具体位置", "正文样式", "第 1 段附近", "同类问题汇总"):
            self.assertNotIn(banned, locations)
        self.assertIn("小节标题“（2）坐标系下的基本控制方程", locations)
        self.assertIn("正文通用样式，代表位置：1.1 第1段", locations)

    def test_html_stats_and_xlsx_use_same_customer_issue_list(self) -> None:
        snapshot = DocumentSnapshot(
            file_name="thesis.docx",
            file_size_bytes=123,
            paragraph_count=2,
            table_count=0,
            heading_candidate_count=1,
            figure_caption_candidate_count=0,
            table_caption_candidate_count=0,
            reference_section_found=True,
            parse_warnings=[],
            paragraphs=[
                ParagraphInfo(index=1, text_preview="1.1 绪论", text_length=5, is_heading_candidate=True, text_for_checks="1.1 绪论"),
                ParagraphInfo(index=2, text_preview="北江作为珠江流域的第二大水系", text_length=16, text_for_checks="北江作为珠江流域的第二大水系"),
            ],
        )
        issues = [
            Issue(
                "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
                "warning",
                "reference_typography_layout",
                "paragraph 2",
                "正文文字字体可能与参考格式不一致。",
                "source_preview=数字和字母： Times New Roman体; checkability=auto; confidence=0.9",
                evidence="p2 role=body cn_font=宋体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系",
            ),
            Issue(
                "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
                "info",
                "reference_typography_layout",
                "paragraph 2",
                "正文文字字体可能与参考格式不一致。",
                "source_preview=数字和字母： Times New Roman体; checkability=auto; confidence=0.9",
                evidence="p2 role=body cn_font=宋体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系",
            ),
        ]
        summary = {
            "issue_count": len(issues),
            "reference_source_file": "reference_format.docx",
            "reference_mode": True,
            "body_font_issue_count": 2,
            "body_size_issue_count": 0,
            "body_alignment_issue_count": 0,
            "body_indent_issue_count": 0,
            "figure_caption_typography_issue_count": 0,
            "table_caption_typography_issue_count": 0,
        }

        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.html"
            xlsx_path = Path(tmp) / "issues.xlsx"
            _write_reference_report_html(report_path, snapshot, issues, summary)
            html = report_path.read_text(encoding="utf-8")
            from thesis_doctor.report_writer import build_issue_rows
            from thesis_doctor.customer_location import enrich_customer_locations

            raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
            write_issues_xlsx(xlsx_path, raw_rows)
            with zipfile.ZipFile(xlsx_path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("技术检查记录", html)
        self.assertRegex(html, r"发现问题</div><div class=\"value\">1</div>")
        self.assertRegex(html, r"技术检查记录</div><div class=\"value\">2</div>")
        self.assertEqual(1, html.count("北江作为珠江流域的第二大水系"))
        self.assertEqual(2, sheet1.count("<row r="))  # header + one customer issue
        self.assertGreaterEqual(sheet2.count("<row r="), 3)  # header + two technical records


if __name__ == "__main__":
    unittest.main()
