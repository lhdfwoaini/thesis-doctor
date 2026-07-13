from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import prepare_customer_rows
from thesis_doctor.style_extractor import extract_docx_style_profile
from thesis_doctor.xlsx_writer import write_issues_xlsx


FRONT_STATEMENT = "本人郑重声明：所呈交的论文是本人在导师的指导下独立进行研究所取得的研究成果。除了文中特别加以标注引用的内容外，本论文不包含任何其他个人或集体已经发表或撰写的成果。"
AUTHORIZATION = "学位论文版权使用授权书：本学位论文作者完全了解学校有关保留、使用学位论文的规定。作者签名：导师签名：日期："
ABSTRACT_BODY = "校园绿色空间作为大学生日常学习生活的重要环境组成部分，能够通过视觉、行为和心理恢复路径影响学生健康。本文围绕校园绿地干预机制展开研究。"
REAL_BODY = "校园绿色处方强调将校园绿地空间、日常活动和健康促进目标结合起来，通过可达性、可见性和活动适配性提升学生身心恢复效果，并为高校空间更新提供依据。"


def _body_row(code: str, evidence: str) -> dict[str, str]:
    return {
        "severity": "warning",
        "category": "reference_typography_layout",
        "code": code,
        "location": "正文通用样式，代表位置：1.1 第1段",
        "customer_location": "正文通用样式，代表位置：1.1 第1段",
        "message": "正文的字体、字号或行距可能与参考格式不一致。",
        "evidence_preview": evidence,
        "suggestion": "source_preview=正文：小四号宋体，英文和数字 Times New Roman，1.5 倍行距; checkability=auto; confidence=0.9",
        "action_priority": "P1",
        "recommended_action": "请按参考格式统一设置。",
        "reference_basis": "参考格式依据：正文：小四号宋体，英文和数字 Times New Roman，1.5 倍行距",
        "manual_review_hint": "",
        "customer_visible_group": "建议优先处理",
        "checkability": "auto",
        "source_rule_id": "BODY_SIZE_MISMATCH",
        "source_preview": "正文：小四号宋体，英文和数字 Times New Roman，1.5 倍行距",
    }


class Day35BodySamplingFrontmatterCleanupTest(unittest.TestCase):
    def test_style_extractor_excludes_statement_and_uses_chapter_body_sample(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frontmatter.docx"
            _create_frontmatter_docx(path)
            profile = extract_docx_style_profile(path)

        body_text = "\n".join(sample.text_preview for sample in profile.paragraph_style_samples if sample.role == "body")

        self.assertNotIn("本人郑重声明", body_text)
        self.assertNotIn("学位论文版权使用授权书", body_text)
        self.assertNotIn("作者签名", body_text)
        self.assertNotIn("华南理工大学", body_text)
        self.assertIn("校园绿色处方强调", body_text)
        self.assertNotIn("校园绿色空间作为大学生日常学习生活的重要环境组成部分", body_text)

    def test_customer_body_common_style_uses_real_body_not_originality_statement(self) -> None:
        rows = prepare_customer_rows(
            [
                _body_row(
                    "BODY_SIZE_MISMATCH_BY_REFERENCE",
                    f"p61 role=body size=14.0 preview={FRONT_STATEMENT}",
                ),
                _body_row(
                    "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
                    f"p120 role=body line=13.9 磅 preview={REAL_BODY}",
                ),
            ]
        )

        body_rows = [row for row in rows if row.get("customer_location", "").startswith("正文通用样式")]
        self.assertEqual(1, len(body_rows))
        self.assertIn("校园绿色处方强调", body_rows[0]["customer_evidence"])
        self.assertNotIn("本人郑重声明", body_rows[0]["customer_evidence"])

    def test_xlsx_customer_sheet_does_not_show_statement_as_body_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    _body_row(
                        "BODY_SIZE_MISMATCH_BY_REFERENCE",
                        f"p61 role=body size=14.0 preview={FRONT_STATEMENT}",
                    ),
                    _body_row(
                        "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
                        f"p120 role=body line=13.9 磅 preview={REAL_BODY}",
                    ),
                ],
            )
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("校园绿色处方强调", sheet1)
        self.assertNotIn("本人郑重声明", sheet1)
        self.assertIn("本人郑重声明", sheet2)


def _create_frontmatter_docx(path: Path) -> None:
    document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>华南理工大学</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>学位论文原创性声明</w:t></w:r></w:p>
    <w:p><w:r><w:t>{FRONT_STATEMENT}</w:t></w:r></w:p>
    <w:p><w:r><w:t>{AUTHORIZATION}</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>摘 要</w:t></w:r></w:p>
    <w:p><w:r><w:t>{ABSTRACT_BODY}</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>目录</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>第一章 绪论</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>1.1 研究背景</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="both"/><w:ind w:firstLineChars="200"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/><w:sz w:val="24"/></w:rPr><w:t>{REAL_BODY}</w:t></w:r></w:p>
  </w:body>
</w:document>
"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="Heading 1"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="Heading 2"/></w:style>
</w:styles>
"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", styles_xml)


if __name__ == "__main__":
    unittest.main()
