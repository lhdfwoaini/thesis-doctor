from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import prepare_customer_rows
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _caption_row(
    code: str,
    *,
    location: str,
    evidence: str,
    source_rule_id: str = "",
    source_preview: str = "",
    action: str = "参考文件未提供可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
) -> dict[str, str]:
    return {
        "severity": "info",
        "category": "figure_caption" if code.startswith("FIGURE_") else "table_caption",
        "code": code,
        "location": location,
        "customer_location": location,
        "message": "图题编号、位置或文字格式需要复核。",
        "customer_message": "图题编号、位置或文字格式需要复核。",
        "evidence_preview": evidence,
        "customer_evidence": evidence,
        "suggestion": f"source_rule_id={source_rule_id}; source_preview={source_preview}",
        "action_priority": "P2",
        "customer_visible_group": "建议人工复核",
        "recommended_action": action,
        "customer_action": action,
        "reference_basis": source_preview,
        "manual_review_hint": "",
        "checkability": "partial",
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
        "expected_display": "",
        "detected_display": "",
        "difference_display": "",
    }


class Day34CaptionRuleBasisCleanupTest(unittest.TestCase):
    def test_figure_caption_without_rule_basis_is_aggregated_not_listed(self) -> None:
        rows = prepare_customer_rows(
            [
                _caption_row(
                    "FIGURE_CAPTION_STYLE_SUSPECT",
                    location="图 3-10 图题处",
                    evidence="图3-10模型假设图",
                ),
                _caption_row(
                    "FIGURE_CAPTION_STYLE_SUSPECT",
                    location="图 3-11 图题处",
                    evidence="图3-11中介效应检验路径关系图",
                ),
            ]
        )

        joined = "\n".join(
            " ".join(row.get(key, "") for key in ("code", "customer_location", "customer_message", "customer_evidence", "customer_action"))
            for row in rows
        )

        self.assertIn("FIGURE_CAPTION_RULE_BASIS_UNREADABLE_SUMMARY", joined)
        self.assertIn("图题格式规则未完全读取", joined)
        self.assertIn("图3-10模型假设图", joined)
        self.assertNotIn("图 3-10 图题处", joined)
        self.assertNotIn("图题编号、位置或文字格式需要复核", joined)
        self.assertNotIn("参考文件未提供可靠自动读取的明确图题要求", joined)
        self.assertTrue(all(row.get("action_priority") != "P2" for row in rows if row.get("code") == "FIGURE_CAPTION_RULE_BASIS_UNREADABLE_SUMMARY"))

    def test_table_caption_without_rule_basis_is_aggregated_not_listed(self) -> None:
        rows = prepare_customer_rows(
            [
                _caption_row(
                    "TABLE_CAPTION_STYLE_SUSPECT",
                    location="表 2-1 表题处",
                    evidence="表2-1调查样本统计",
                    action="参考文件未提供可靠自动读取的明确表题要求，请在 Word/WPS 中核对该项。",
                ),
                _caption_row(
                    "TABLE_CAPTION_STYLE_SUSPECT",
                    location="表 2-2 表题处",
                    evidence="表2-2变量说明",
                    action="参考文件未提供可靠自动读取的明确表题要求，请在 Word/WPS 中核对该项。",
                ),
            ]
        )

        joined = "\n".join(
            " ".join(row.get(key, "") for key in ("code", "customer_location", "customer_message", "customer_evidence", "customer_action"))
            for row in rows
        )

        self.assertIn("TABLE_CAPTION_RULE_BASIS_UNREADABLE_SUMMARY", joined)
        self.assertIn("表题格式规则未完全读取", joined)
        self.assertIn("表2-1调查样本统计", joined)
        self.assertNotIn("表 2-1 表题处", joined)
        self.assertNotIn("参考文件未提供可靠自动读取的明确表题要求", joined)

    def test_caption_position_with_reference_basis_remains_actionable(self) -> None:
        rows = prepare_customer_rows(
            [
                _caption_row(
                    "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE",
                    location="图 2-2 附近",
                    evidence="正文提及图2-2，但系统无法仅根据文档结构确认图题是否位于图片下方。",
                    source_rule_id="FIGURE_CAPTION_BELOW",
                    source_preview="图题置于图下",
                    action="参考要求：图题置于图下；当前检测：系统只能根据文档结构顺序提示风险；建议在 Word/WPS 中确认该图题是否紧邻对应图片下方。",
                )
            ]
        )

        self.assertEqual(1, len(rows))
        self.assertEqual("FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE", rows[0]["code"])
        self.assertEqual("P2", rows[0]["action_priority"])
        self.assertIn("图题位置需要人工复核", rows[0]["customer_message"])
        self.assertIn("参考要求：图题置于图下", rows[0]["customer_action"])

    def test_reference_based_caption_spacing_uses_specific_customer_text(self) -> None:
        rows = prepare_customer_rows(
            [
                _caption_row(
                    "FIGURE_CAPTION_SPACE_MISMATCH_BY_REFERENCE",
                    location="图 1-1 图题处",
                    evidence="图1-1本文理论框架",
                    source_rule_id="FIGURE_CAPTION_SPACE_MISMATCH",
                    source_preview="图名在图号之后空一格排写。图题置于图下。",
                    action="请逐个核对图题是否紧邻对应图片，并检查编号、字体和字号。",
                ),
                _caption_row(
                    "TABLE_CAPTION_SPACE_MISMATCH_BY_REFERENCE",
                    location="表 1-1 表题处",
                    evidence="表1-1两大人格特质理论对比",
                    source_rule_id="TABLE_CAPTION_SPACE_MISMATCH",
                    source_preview="表序与表名之间应空一格。表序与表名置于表上。",
                    action="请逐个核对表题是否紧邻对应表格，并检查编号、字体和字号。",
                ),
            ]
        )

        joined = "\n".join(
            " ".join(row.get(key, "") for key in ("customer_message", "customer_action"))
            for row in rows
        )

        self.assertIn("图题编号或空格格式可能不规范", joined)
        self.assertIn("表题编号或空格格式可能不规范", joined)
        self.assertIn("图号与图名之间空一格", joined)
        self.assertIn("表序与表名之间空一格", joined)
        self.assertNotIn("图题编号、位置或文字格式需要复核", joined)
        self.assertNotIn("表题编号、位置或文字格式需要复核", joined)

    def test_figure_reference_without_caption_does_not_leak_no_rule_phrase(self) -> None:
        rows = prepare_customer_rows(
            [
                {
                    "severity": "info",
                    "category": "cross_references",
                    "code": "FIGURE_REFERENCE_WITHOUT_CAPTION",
                    "location": "2.1 第 1 段",
                    "customer_location": "图 5-2 附近",
                    "message": "正文提到了图号，但未找到对应图题。",
                    "customer_message": "正文提到了图号，但未找到对应图题。",
                    "evidence_preview": "如图5-2所示",
                    "customer_evidence": "如图5-2所示",
                    "suggestion": "",
                    "action_priority": "P2",
                    "customer_action": "参考文件未提供可可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
                    "recommended_action": "参考文件未提供可可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
                    "reference_basis": "",
                    "source_rule_id": "",
                    "source_preview": "",
                }
            ]
        )

        joined = "\n".join(row.get("customer_action", "") for row in rows)
        self.assertIn("核对正文提到的图5-2是否有对应图题", joined)
        self.assertNotIn("参考文件未提供可可靠自动读取的明确图题要求", joined)

    def test_xlsx_customer_sheet_hides_unsupported_caption_but_technical_keeps_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    _caption_row(
                        "FIGURE_CAPTION_STYLE_SUSPECT",
                        location="图 3-10 图题处",
                        evidence="图3-10模型假设图",
                    ),
                ],
            )
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("图题格式规则未完全读取", sheet1)
        self.assertNotIn("图 3-10 图题处", sheet1)
        self.assertNotIn("参考文件未提供可靠自动读取的明确图题要求", sheet1)
        self.assertIn("FIGURE_CAPTION_STYLE_SUSPECT", sheet2)
        self.assertIn("图 3-10 图题处", sheet2)

    def test_xlsx_customer_sheet_cleans_no_rule_phrase_on_reference_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    {
                        "severity": "info",
                        "category": "citations",
                        "code": "CITATION_WITHOUT_REFERENCE_ITEM",
                        "location": "2.1 第 1 段",
                        "customer_location": "2.1 第 1 段",
                        "message": "参考文献或正文引用存在需要人工核对的项目。",
                        "customer_message": "参考文献或正文引用存在需要人工核对的项目。",
                        "evidence_preview": "2020年指南发布（如图5-2）。",
                        "customer_evidence": "2020年指南发布（如图5-2）。",
                        "action_priority": "P2",
                        "customer_action": "参考文件未提供可可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
                        "recommended_action": "参考文件未提供可可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
                    }
                ],
            )
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")

        self.assertIn("核对正文提到的图5-2是否有对应图题", sheet1)
        self.assertNotIn("参考文件未提供可可靠自动读取的明确图题要求", sheet1)


if __name__ == "__main__":
    unittest.main()
