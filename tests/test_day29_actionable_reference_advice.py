from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import customer_display_row, prepare_customer_rows
from thesis_doctor.report_writer import _html_customer_table
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(
    code: str,
    *,
    location: str = "body style",
    evidence: str = "检测到正文字号：22 half-points",
    message: str = "正文字号可能与参考格式不一致。",
    reference_basis: str = "参考格式依据：正文：小四号宋体",
    source_preview: str = "正文：小四号宋体",
    source_rule_id: str = "BODY_SIZE_MISMATCH",
    category: str = "reference_typography_layout",
    priority: str = "P2",
) -> dict[str, str]:
    return {
        "severity": "info",
        "category": category,
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": "请按参考格式统一设置。",
        "action_priority": priority,
        "recommended_action": "请按参考格式统一设置。",
        "reference_basis": reference_basis,
        "manual_review_hint": "只能部分自动判断，请在 Word/WPS 中查看实际排版。",
        "customer_visible_group": "建议复核",
        "checkability": "partial",
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
    }


class Day29ActionableReferenceAdviceTest(unittest.TestCase):
    def test_body_size_advice_names_expected_detected_and_target(self) -> None:
        display = customer_display_row(_row("BODY_SIZE_MISMATCH_BY_REFERENCE"))

        self.assertIn("参考要求：小四（12 磅）", display["customer_action"])
        self.assertIn("当前检测：11 磅", display["customer_action"])
        self.assertIn("建议将字号改为小四（12 磅）", display["customer_action"])
        self.assertNotIn("按参考格式统一", display["customer_action"])

    def test_body_line_spacing_advice_uses_extracted_1_5_requirement(self) -> None:
        display = customer_display_row(
            _row(
                "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
                evidence="检测到正文行距：278 twips",
                message="正文行距疑似不符合参考格式要求。",
                reference_basis="参考格式依据：正文为1.5倍行距，段前、段后无空行（即空0行）",
                source_preview="正文为1.5倍行距，段前、段后无空行（即空0行）",
                source_rule_id="BODY_LINE_SPACING_MISMATCH",
            )
        )

        self.assertIn("参考要求：1.5 倍行距", display["customer_action"])
        self.assertIn("当前检测：约 13.9 磅", display["customer_action"])
        self.assertIn("建议将行距改为 1.5 倍行距", display["customer_action"])

    def test_body_paragraph_spacing_uses_only_matching_body_rule(self) -> None:
        matching = customer_display_row(
            _row(
                "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE",
                evidence="检测到段前/段后间距 twips：None/160",
                message="正文段前/段后间距疑似不符合参考格式要求。",
                reference_basis="参考格式依据：正文为1.5倍行距，段前、段后无空行（即空0行）",
                source_preview="正文为1.5倍行距，段前、段后无空行（即空0行）",
                source_rule_id="BODY_PARAGRAPH_SPACING_MISMATCH",
            )
        )
        wrong_scope = customer_display_row(
            _row(
                "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE",
                evidence="检测到段前/段后间距 twips：None/160",
                message="正文段前/段后间距疑似不符合参考格式要求。",
                reference_basis="参考格式依据：章、节、条三级标题为单倍行距，段前、段后各设为0.5行",
                source_preview="章、节、条三级标题为单倍行距，段前、段后各设为0.5行",
                source_rule_id="BODY_PARAGRAPH_SPACING_MISMATCH",
            )
        )

        self.assertIn("参考要求：段前 0 磅、段后 0 磅", matching["customer_action"])
        self.assertIn("当前检测：段后 8 磅", matching["customer_action"])
        self.assertIn("建议将段后间距改为 0 磅", matching["customer_action"])
        self.assertIn("参考文件未提供可可靠自动读取的明确正文段前段后要求", wrong_scope["customer_action"])
        self.assertNotIn("段后 0 磅", wrong_scope["customer_action"])

    def test_margin_advice_mentions_only_mismatched_sides(self) -> None:
        display = customer_display_row(
            _row(
                "PAGE_MARGIN_MISMATCH_BY_REFERENCE",
                location="page margins",
                evidence="参考要求：上/下/左/右 25mm；检测结果：上 25.4mm、下 25.4mm、左 31.7mm、右 31.7mm；明显不符合：左、右",
                message="页面边距可能与参考格式不一致。",
                reference_basis="参考格式依据：学位论文的页面边距上下左右各为25mm",
                source_preview="学位论文的页面边距上下左右各为25mm",
                source_rule_id="PAGE_MARGIN_MISMATCH",
                category="reference_format_page",
                priority="P1",
            )
        )

        self.assertIn("参考要求：上、下、左、右各 25 mm", display["customer_action"])
        self.assertIn("当前检测：左 31.7 mm、右 31.7 mm", display["customer_action"])
        self.assertIn("建议将左、右边距改为 25 mm", display["customer_action"])
        self.assertNotIn("上边距改为", display["customer_action"])

    def test_font_advice_distinguishes_cn_and_latin_targets(self) -> None:
        cn = customer_display_row(
            _row(
                "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
                evidence="p9 role=body cn_font=黑体 latin_font=宋体 size=12.0 preview=正文样例",
                reference_basis="参考格式依据：正文：小四号宋体",
                source_preview="正文：小四号宋体",
                source_rule_id="BODY_CN_FONT_MISMATCH",
            )
        )
        latin = customer_display_row(
            _row(
                "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
                evidence="p9 role=body cn_font=宋体 latin_font=宋体 size=12.0 preview=abc 123",
                reference_basis="参考格式依据：数字和字母： Times New Roman体",
                source_preview="数字和字母： Times New Roman体",
                source_rule_id="BODY_LATIN_FONT_MISMATCH",
            )
        )

        self.assertIn("参考要求：中文宋体", cn["customer_action"])
        self.assertIn("当前检测：中文字体黑体", cn["customer_action"])
        self.assertIn("建议将中文字体改为宋体", cn["customer_action"])
        self.assertIn("参考要求：英文和数字 Times New Roman", latin["customer_action"])
        self.assertIn("当前检测：西文字体宋体", latin["customer_action"])
        self.assertIn("建议将英文和数字字体改为 Times New Roman", latin["customer_action"])

    def test_heading_figure_and_table_use_matching_scope_requirements(self) -> None:
        heading = customer_display_row(
            _row(
                "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                location="sampled section_heading_level_3",
                evidence="p72 role=section_heading_level_3 font=Cambria Math size=12.0 line=1.5 preview=（2）坐标系下的基本控制方程：",
                message="标题层级或标题样式可能与参考格式不一致。",
                reference_basis="参考格式依据：各节三级标题：小四号黑体，居左",
                source_preview="各节三级标题：小四号黑体，居左",
                source_rule_id="SECTION3_HEADING_STYLE_MISMATCH",
                category="reference_heading_style",
            )
        )
        figure = customer_display_row(
            _row(
                "FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE",
                location="图 1-2 附近",
                evidence="图题：技术路线图",
                message="图题位置可能与参考格式不一致。",
                reference_basis="参考格式依据：图题置于图下",
                source_preview="图题置于图下",
                source_rule_id="FIGURE_CAPTION_POSITION_MISMATCH",
                category="reference_caption_position",
            )
        )
        table = customer_display_row(
            _row(
                "TABLE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE",
                location="表 3-7 表题处",
                evidence="表题：模型参数设置",
                message="表题位置可能与参考格式不一致。",
                reference_basis="参考格式依据：表序与表名置于表上",
                source_preview="表序与表名置于表上",
                source_rule_id="TABLE_CAPTION_POSITION_MISMATCH",
                category="reference_caption_position",
            )
        )

        self.assertIn("参考要求：三级标题小四号黑体、居左", heading["customer_action"])
        self.assertIn("建议按三级标题要求设置", heading["customer_action"])
        self.assertIn("参考要求：图题置于图下", figure["customer_action"])
        self.assertIn("建议在 Word/WPS 中确认图题位于对应图片下方", figure["customer_action"])
        self.assertIn("参考要求：表题置于表上", table["customer_action"])
        self.assertIn("建议在 Word/WPS 中确认表题位于对应表格上方", table["customer_action"])

    def test_abstract_title_does_not_reuse_body_rule(self) -> None:
        display = customer_display_row(
            _row(
                "BODY_SIZE_MISMATCH_BY_REFERENCE",
                location="第 1 段附近",
                evidence="p1 role=body align=center cn_font=黑体 latin_font=黑体 size=18.0 preview=摘 要",
                reference_basis="参考格式依据：正文：小四号宋体",
                source_preview="正文：小四号宋体",
                source_rule_id="BODY_SIZE_MISMATCH",
            )
        )

        self.assertIn("摘要标题", display["customer_action"])
        self.assertIn("参考文件未提供可可靠自动读取的明确中文摘要标题要求", display["customer_action"])
        self.assertNotIn("建议将字号改为小四", display["customer_action"])

    def test_customer_report_and_xlsx_first_sheet_share_actionable_advice(self) -> None:
        row = _row("BODY_SIZE_MISMATCH_BY_REFERENCE")
        html = _html_customer_table([row])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, [row])
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        expected_phrase = "建议将字号改为小四（12 磅）"
        self.assertIn(expected_phrase, html)
        self.assertIn(expected_phrase, sheet1)
        self.assertIn("source_rule_id", sheet2)
        self.assertIn("BODY_SIZE_MISMATCH", sheet2)

    def test_customer_actions_have_no_empty_or_program_units_and_day28_dedupe_stays(self) -> None:
        rows = [
            _row("BODY_SIZE_MISMATCH_BY_REFERENCE", evidence="原文：正文样例；检测字号：22 half-points；参考要求：小四（12 磅）"),
            _row("BODY_CN_FONT_MISMATCH_BY_REFERENCE", evidence="原文：正文样例；检测中文字体：黑体；参考要求：宋体"),
        ]

        prepared = prepare_customer_rows(rows)
        joined = " ".join(row["customer_action"] + row["customer_evidence"] for row in prepared)

        self.assertEqual(len(prepared), 1)
        for token in ("请按参考格式统一", "请抽查", "half-points", "twips", "None", "磅 磅"):
            self.assertNotIn(token, joined)


if __name__ == "__main__":
    unittest.main()
