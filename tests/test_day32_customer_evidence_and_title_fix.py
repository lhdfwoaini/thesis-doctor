from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import prepare_customer_rows
from thesis_doctor.style_extractor import extract_docx_style_profile
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _row(
    code: str,
    *,
    location: str = "正文通用样式，代表位置：1.1 第1段",
    evidence: str = "p9 role=body align=None firstLineChars=200 cn_font=宋体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系，不仅是华南地区重要的水运大动脉",
    message: str = "正文文字字体可能与参考格式不一致。",
    category: str = "reference_typography_layout",
    priority: str = "P1",
    reference_basis: str = "参考格式依据：正文：小四号宋体，英文和数字 Times New Roman，1.5 倍行距",
    source_preview: str = "正文：小四号宋体，英文和数字 Times New Roman，1.5 倍行距",
    source_rule_id: str = "BODY_LATIN_FONT_MISMATCH",
    checkability: str = "auto",
) -> dict[str, str]:
    return {
        "severity": "warning",
        "category": category,
        "code": code,
        "location": location,
        "customer_location": location,
        "message": message,
        "evidence_preview": evidence,
        "suggestion": f"source_preview={source_preview}; checkability={checkability}; confidence=0.9",
        "action_priority": priority,
        "recommended_action": "请按参考格式统一设置。",
        "reference_basis": reference_basis,
        "manual_review_hint": "",
        "customer_visible_group": "建议优先处理",
        "checkability": checkability,
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
    }


class Day32CustomerEvidenceAndTitleFixTest(unittest.TestCase):
    def test_customer_visible_outputs_do_not_leak_technical_style_diagnostics(self) -> None:
        rows = prepare_customer_rows(
            [
                _row(
                    "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
                    evidence="p1 role=body align=center firstLineChars=None firstLine=None left=None right=None cn_font=黑体 latin_font=黑体 size=18.0 preview=摘 要",
                    source_rule_id="BODY_CN_FONT_MISMATCH",
                ),
                _row(
                    "BODY_SIZE_MISMATCH_BY_REFERENCE",
                    evidence="p9 role=body align=None firstLineChars=200 cn_font=宋体 latin_font=宋体 size=11.0 preview=北江作为珠江流域的第二大水系，不仅是华南地区重要的水运大动脉",
                    message="正文字号可能与参考格式不一致。",
                    source_rule_id="BODY_SIZE_MISMATCH",
                ),
            ]
        )

        customer_text = "\n".join(
            " ".join(row.get(key, "") for key in ("customer_location", "customer_message", "customer_evidence", "customer_action"))
            for row in rows
        )
        for token in ("role=", "align=", "firstLine", "cn_font=", "latin_font=", "p1 role", "p9 role"):
            self.assertNotIn(token, customer_text)
        self.assertNotIn("当前检测：中文字体黑体", customer_text)
        self.assertIn("北江作为珠江流域的第二大水系", customer_text)

    def test_body_style_rows_are_merged_into_one_customer_issue_with_real_text(self) -> None:
        rows = prepare_customer_rows(
            [
                _row(
                    "BODY_SIZE_MISMATCH_BY_REFERENCE",
                    evidence="检测到正文字号：11 磅",
                    message="正文字号可能与参考格式不一致。",
                    source_rule_id="BODY_SIZE_MISMATCH",
                ),
                _row(
                    "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
                    evidence="检测到正文行距：约 13.9 磅",
                    message="段落行距或段前段后可能与参考格式不一致。",
                    source_rule_id="BODY_LINE_SPACING_MISMATCH",
                ),
                _row(
                    "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
                    evidence="p9 role=body align=None firstLineChars=200 cn_font=宋体 latin_font=宋体 size=12.0 preview=北江作为珠江流域的第二大水系，不仅是华南地区重要的水运大动脉",
                    source_rule_id="BODY_LATIN_FONT_MISMATCH",
                ),
            ]
        )

        body_rows = [row for row in rows if row.get("customer_location", "").startswith("正文通用样式")]
        self.assertEqual(1, len(body_rows))
        body = body_rows[0]
        self.assertIn("正文的字体、字号或行距可能与参考格式不一致", body["customer_message"])
        self.assertIn("北江作为珠江流域的第二大水系", body["customer_evidence"])
        self.assertIn("参考要求", body["customer_action"])
        self.assertIn("当前检测", body["customer_action"])

    def test_heading_manual_review_rows_are_aggregated_when_no_specific_difference(self) -> None:
        rows = prepare_customer_rows(
            [
                _row(
                    "SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    location="sampled section_heading_level_1",
                    evidence="p20 role=section_heading_level_1 font=None size=None preview=1.1 研究背景及意义",
                    message="标题层级或标题样式可能与参考格式不一致。",
                    category="reference_heading_style",
                    priority="P2",
                    reference_basis="参考格式依据：标题样式需要人工复核",
                    source_preview="标题样式需要人工复核",
                    source_rule_id="SECTION1_HEADING_STYLE_MISMATCH",
                    checkability="partial",
                ),
                _row(
                    "SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    location="sampled section_heading_level_1",
                    evidence="p31 role=section_heading_level_1 font=None size=None preview=1.2 国内外研究现状",
                    message="标题层级或标题样式可能与参考格式不一致。",
                    category="reference_heading_style",
                    priority="P2",
                    reference_basis="参考格式依据：标题样式需要人工复核",
                    source_preview="标题样式需要人工复核",
                    source_rule_id="SECTION1_HEADING_STYLE_MISMATCH",
                    checkability="partial",
                ),
                _row(
                    "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    location="sampled section_heading_level_3",
                    evidence="p74 role=section_heading_level_3 font=Cambria Math size=12.0 preview=（2）坐标系下的基本控制方程：",
                    message="标题层级或标题样式可能与参考格式不一致。",
                    category="reference_heading_style",
                    priority="P1",
                    reference_basis="参考格式依据：各节三级标题：小四号黑体，居左",
                    source_preview="各节三级标题：小四号黑体，居左",
                    source_rule_id="SECTION3_HEADING_STYLE_MISMATCH",
                    checkability="auto",
                ),
            ]
        )

        text = "\n".join(
            " ".join(row.get(key, "") for key in ("customer_location", "customer_message", "customer_evidence", "customer_action"))
            for row in rows
        )
        self.assertIn("共有 2 个标题样式需要人工复核", text)
        self.assertIn("1.1 研究背景及意义", text)
        self.assertIn("1.2 国内外研究现状", text)
        self.assertEqual(1, text.count("共有 2 个标题样式需要人工复核"))
        self.assertIn("小节标题“（2）坐标系下的基本控制方程”", text)

    def test_xlsx_customer_sheet_is_sanitized_but_technical_sheet_keeps_raw_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    _row(
                        "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
                        evidence="p1 role=body align=center firstLineChars=None cn_font=黑体 latin_font=黑体 size=18.0 preview=摘 要",
                        source_rule_id="BODY_CN_FONT_MISMATCH",
                    ),
                    _row(
                        "BODY_SIZE_MISMATCH_BY_REFERENCE",
                        evidence="p9 role=body align=None firstLineChars=200 cn_font=宋体 latin_font=宋体 size=11.0 preview=北江作为珠江流域的第二大水系，不仅是华南地区重要的水运大动脉",
                        source_rule_id="BODY_SIZE_MISMATCH",
                    ),
                ],
            )
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        for token in ("role=", "align=", "firstLine", "cn_font=", "latin_font="):
            self.assertNotIn(token, sheet1)
            self.assertIn(token, sheet2)
        self.assertIn("北江作为珠江流域的第二大水系", sheet1)

    def test_body_style_sampling_excludes_abstract_title_and_keeps_long_body_paragraph(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.docx"
            _create_docx_for_body_sampling(path)
            profile = extract_docx_style_profile(path)

        body_samples = [sample for sample in profile.paragraph_style_samples if sample.role == "body"]
        body_text = "\n".join(sample.text_preview for sample in body_samples)
        self.assertNotIn("摘 要", body_text)
        self.assertNotIn("目 录", body_text)
        self.assertIn("北江作为珠江流域的第二大水系", body_text)


def _create_docx_for_body_sampling(path: Path) -> None:
    long_body = (
        "北江作为珠江流域的第二大水系，不仅是华南地区重要的水运大动脉，"
        "更是维系粤港澳大湾区供水安全与河道生态系统稳定的重要支撑。"
        "本文围绕水动力与水质耦合模型开展格式检查样本构造。"
    )
    document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="黑体" w:eastAsia="黑体"/><w:sz w:val="36"/></w:rPr><w:t>摘 要</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>目 录</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>1.1 研究背景及意义</w:t></w:r></w:p>
    <w:p><w:pPr><w:jc w:val="both"/><w:ind w:firstLineChars="200"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/><w:sz w:val="24"/></w:rPr><w:t>{long_body}</w:t></w:r></w:p>
  </w:body>
</w:document>
"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="Heading 2"/></w:style>
</w:styles>
"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", styles_xml)


if __name__ == "__main__":
    unittest.main()
