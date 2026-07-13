from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_reference_format_docx, create_thesis_for_reference_compare
from thesis_doctor.cli import main
from thesis_doctor.customer_display import customer_display_row, prepare_customer_rows
from thesis_doctor.report_writer import _format_customer_rows_md, _html_customer_table
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(
    code: str,
    *,
    location: str = "章标题“第一章 绪论”",
    evidence: str = "p12 role=chapter_heading font=黑体 size=18.0 preview=第一章 绪论",
    message: str = "标题层级或标题样式可能与参考格式不一致。",
    category: str = "reference_heading_style",
    priority: str = "P1",
    reference_basis: str = "参考格式依据：章标题",
    source_preview: str = "章标题",
    source_rule_id: str = "CHAPTER_HEADING_STYLE_MISMATCH",
    checkability: str = "partial",
) -> dict[str, str]:
    return {
        "severity": "warning",
        "category": category,
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": f"source_preview={source_preview}; checkability={checkability}",
        "action_priority": priority,
        "recommended_action": "请按参考格式统一设置。",
        "reference_basis": reference_basis,
        "manual_review_hint": "",
        "customer_visible_group": "建议优先处理",
        "checkability": checkability,
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
    }


class Day31FilenameAndReportReadabilityTest(unittest.TestCase):
    def test_chapter_heading_without_concrete_rule_is_manual_review(self) -> None:
        display = customer_display_row(_row("CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE"))

        self.assertEqual("P2", display["action_priority"])
        self.assertEqual(
            "系统未能从参考文件中提取章标题的明确字体、字号或对齐要求，因此暂时无法自动判断该标题是否符合要求。",
            display["customer_message"],
        )
        self.assertEqual("第一章 绪论", display["customer_evidence"])
        self.assertIn("请将“第一章 绪论”与参考文件中的章标题样例对照", display["customer_action"])
        self.assertNotIn("参考要求：章标题", display["customer_action"])
        self.assertNotIn("明显差异", display["customer_action"])

    def test_customer_tables_do_not_show_priority_column_or_codes(self) -> None:
        rows = [
            _row(
                "BODY_SIZE_MISMATCH_BY_REFERENCE",
                location="正文通用样式，代表位置：1.1 第1段",
                evidence="检测到正文字号：11 磅",
                message="正文字号可能与参考格式不一致。",
                category="reference_typography_layout",
                reference_basis="参考格式依据：正文：小四号宋体",
                source_preview="正文：小四号宋体",
                source_rule_id="BODY_SIZE_MISMATCH",
                checkability="auto",
            )
        ]

        html = _html_customer_table(rows)
        md = "\n".join(_format_customer_rows_md(rows, empty_text="none"))

        self.assertNotIn("修改优先级", html)
        self.assertNotIn("修改优先级", md)
        self.assertNotIn("P1", html)
        self.assertNotIn("P1", md)
        self.assertIn("<th>序号</th><th>问题位置</th><th>问题说明</th><th>证据片段</th><th>修改建议</th>", html)
        self.assertIn("| 序号 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", md)

    def test_xlsx_customer_sheet_has_five_columns_and_technical_keeps_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(path, [_row("BODY_SIZE_MISMATCH_BY_REFERENCE")])
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn('ref="A1:E2"', sheet1)
        self.assertNotIn("修改优先级", sheet1)
        self.assertNotIn("P1 优先处理", sheet1)
        self.assertIn("action_priority", sheet2)

    def test_heading_location_does_not_duplicate_preview_text(self) -> None:
        display = customer_display_row(
            _row(
                "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                location="sampled section_heading_level_3",
                evidence="p72 role=section_heading_level_3 font=Cambria Math size=12.0 preview=（2）坐标系下的基本控制方程： （2）坐标系下的基本控制方程",
                reference_basis="参考格式依据：各节三级标题：小四号黑体，居左",
                source_preview="各节三级标题：小四号黑体，居左",
                source_rule_id="SECTION3_HEADING_STYLE_MISMATCH",
            )
        )

        self.assertEqual("小节标题“（2）坐标系下的基本控制方程”", display["customer_location"])

    def test_table_continuation_and_border_families_are_customer_readable(self) -> None:
        rows = prepare_customer_rows(
            [
                _row(
                    "TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE",
                    location="table continuation",
                    evidence="跨页续表取决于实际分页和渲染版式，请在 Word/WPS 中复核。",
                    message="参考文献或正文引用存在需要人工核对的项目。",
                    category="reference_table_caption",
                    source_rule_id="TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE",
                ),
                _row(
                    "TABLE_LEFT_RIGHT_BORDER_MISMATCH_BY_REFERENCE_SAMPLE",
                    location="table 3",
                    evidence="检测到显式左右边框：left=single, right=single",
                    message="表格线条或边框样式可能与参考格式不一致。",
                    category="reference_table_border",
                    source_rule_id="TABLE_LEFT_RIGHT_BORDER_FORBIDDEN",
                    checkability="auto",
                ),
            ]
        )
        joined = "\n".join(row["customer_message"] + row["customer_evidence"] for row in rows)

        self.assertIn("跨页表格或续表设置需要人工复核", joined)
        self.assertNotIn("参考文献或正文引用", joined)
        self.assertIn("检测到表格左、右两侧存在单实线边框。", joined)
        self.assertNotIn("left=single", joined)

    def test_typography_evidence_is_not_only_generic_manual_review(self) -> None:
        display = customer_display_row(
            _row(
                "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
                location="正文通用样式，代表位置：1.1 第1段",
                evidence="p9 role=body cn_font=黑体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系",
                message="正文文字字体可能与参考格式不一致。",
                category="reference_typography_layout",
                reference_basis="参考格式依据：正文：小四号宋体",
                source_preview="正文：小四号宋体",
                source_rule_id="BODY_CN_FONT_MISMATCH",
                checkability="auto",
            )
        )

        self.assertNotEqual("该项需要在 Word/WPS 中结合实际版式复核。", display["customer_evidence"])
        self.assertIn("北江作为珠江流域的第二大水系", display["customer_evidence"])
        self.assertIn("中文字体黑体", display["customer_action"])
        self.assertIn("中文宋体", display["customer_action"])

    def test_cli_accepts_original_filenames_and_reports_only_basename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "北江水动力与水质模型研究（最终版）.DOCX"
            second_thesis = root / "Thesis Final Version.docx"
            reference = root / "某大学研究生学位论文格式规范2026.docx"
            out1 = root / "out one"
            out2 = root / "out two"
            create_thesis_for_reference_compare(thesis)
            create_thesis_for_reference_compare(second_thesis)
            create_reference_format_docx(reference)

            self.assertEqual(0, main(["trial-run", "--thesis", str(thesis), "--reference-format", str(reference), "--out", str(out1), "--strict"]))
            self.assertEqual(0, main(["trial-run", "--thesis", str(second_thesis), "--reference-format", str(reference), "--out", str(out2), "--strict"]))

            html = (out1 / "compare_report" / "report.html").read_text(encoding="utf-8")
            summary = json.loads((out1 / "trial_run_summary.json").read_text(encoding="utf-8"))
            with zipfile.ZipFile(out1 / "delivery_pack.zip") as package:
                docx_entries = [name for name in package.namelist() if name.lower().endswith(".docx")]

        self.assertIn(thesis.name, html)
        self.assertNotIn(str(thesis.parent), html)
        self.assertEqual(thesis.name, summary["thesis_file"])
        self.assertEqual(reference.name, summary["reference_format_file"])
        self.assertEqual([], docx_entries)


if __name__ == "__main__":
    unittest.main()
