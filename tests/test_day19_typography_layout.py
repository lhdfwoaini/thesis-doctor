from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thesis_doctor.cli import handle_compare


class _CompareArgs:
    def __init__(self, thesis: Path, reference_format: Path, out_dir: Path) -> None:
        self.thesis = thesis
        self.reference_format = reference_format
        self.out_dir = out_dir
        self.reference_source_type = "auto"


class Day19TypographyLayoutTest(unittest.TestCase):
    def test_body_alignment_indent_and_fonts_generate_reference_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            _create_day19_reference_docx(reference)
            _create_day19_bad_thesis_docx(thesis)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            report_html = (out_dir / "report.html").read_text(encoding="utf-8")
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                worksheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        codes = {row["code"] for row in summary["issues"]}
        for code in {
            "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
            "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
            "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
            "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
            "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
            "BODY_SIZE_MISMATCH_BY_REFERENCE",
        }:
            self.assertIn(code, codes)
            self.assertIn(code, summary["grouped_issue_counts"])
            self.assertIn(code, worksheet)
        self.assertIn("字体字号与段落格式概览", report_md)
        self.assertIn("字体字号与段落格式概览", report_html)
        self.assertIn("正文两端对齐问题", report_md)
        self.assertIn("正文首行缩进问题", report_md)
        self.assertLessEqual(report_md.count("BODY_ALIGNMENT_MISMATCH_BY_REFERENCE"), 4)

    def test_figure_and_table_caption_font_size_generate_reference_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            _create_day19_reference_docx(reference)
            _create_day19_bad_thesis_docx(thesis)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                worksheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertEqual(exit_code, 0)
        codes = {row["code"] for row in summary["issues"]}
        for code in {
            "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
            "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
            "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
            "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
        }:
            self.assertIn(code, codes)
            self.assertIn(code, summary["grouped_issue_counts"])
            self.assertIn(code, worksheet)

    def test_reference_profile_contains_day19_rule_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            _create_day19_reference_docx(reference)
            _create_day19_bad_thesis_docx(thesis)

            exit_code = handle_compare(_CompareArgs(thesis, reference, out_dir))
            profile = json.loads((out_dir / "reference_profile.json").read_text(encoding="utf-8"))
            audit = (out_dir / "reference_profile_audit.md").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        rule_codes = {rule["code"] for rule in profile["rules"]}
        for code in {
            "BODY_ALIGNMENT_JUSTIFY",
            "BODY_FIRST_LINE_INDENT_2CHARS",
            "BODY_LEFT_RIGHT_INDENT_ZERO",
            "BODY_LATIN_FONT_TIMES_NEW_ROMAN",
            "FIGURE_CAPTION_FONT_SONGTI",
            "FIGURE_CAPTION_SIZE_WUHAO",
            "TABLE_CAPTION_FONT_SONGTI",
            "TABLE_CAPTION_SIZE_WUHAO",
        }:
            self.assertIn(code, rule_codes)
            self.assertIn(code, audit)


def _create_day19_reference_docx(path: Path) -> None:
    paragraphs = [
        ("", "正文采用小四号宋体，英文和数字采用 Times New Roman，正文两端对齐，首行缩进 2 字符，左右缩进为 0，段前段后无空行。"),
        ("", "图题：五号宋体，图题置于图下。"),
        ("", "表题：五号宋体，表题置于表上。"),
        ("", "页眉：五号宋体；页码：五号宋体，居中。"),
    ]
    _create_styled_docx(
        path,
        paragraphs,
        normal_ppr='<w:jc w:val="both"/><w:ind w:firstLineChars="200" w:left="0" w:right="0"/>',
        normal_rpr='<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/><w:sz w:val="24"/>',
    )


def _create_day19_bad_thesis_docx(path: Path) -> None:
    paragraphs = [
        ('<w:pStyle w:val="Heading1"/>', "1 绪论"),
        ("", "中文摘要"),
        ("", "关键词：格式；字体"),
        (
            '<w:jc w:val="left"/><w:ind w:left="360" w:right="360"/>',
            "这是一段正文，包含 English 123，用于触发对齐、缩进、字体和字号检查。",
        ),
        (
            '<w:jc w:val="left"/><w:ind w:left="360" w:right="360"/>',
            "第二段正文继续使用错误样式，用于验证聚合展示不会在报告中逐段刷屏。",
        ),
        (
            '<w:jc w:val="center"/>',
            "图 1-1 系统结构图",
        ),
        (
            '<w:jc w:val="center"/>',
            "表 1-1 参数设置",
        ),
        ("", "参考文献"),
        ("", "[1] 张三. 格式研究[J]."),
    ]
    _create_styled_docx(
        path,
        paragraphs,
        normal_ppr='<w:jc w:val="left"/><w:ind w:left="360" w:right="360"/>',
        normal_rpr='<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:eastAsia="黑体"/><w:sz w:val="22"/>',
    )


def _create_styled_docx(
    path: Path,
    paragraphs: list[tuple[str, str]],
    *,
    normal_ppr: str,
    normal_rpr: str,
) -> None:
    document_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
    ]
    for ppr_xml, text in paragraphs:
        document_parts.append("<w:p><w:pPr>")
        document_parts.append(ppr_xml)
        document_parts.append("</w:pPr><w:r><w:t>")
        document_parts.append(_escape_xml(text))
        document_parts.append("</w:t></w:r></w:p>")
    document_parts.append(
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417"/></w:sectPr>'
    )
    document_parts.append("</w:body></w:document>")
    styles_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:pPr>{normal_ppr}<w:spacing w:line="360" w:lineRule="auto"/></w:pPr>
    <w:rPr>{normal_rpr}</w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="Heading 1"/>
    <w:basedOn w:val="Normal"/>
    <w:rPr><w:b/><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:eastAsia="黑体"/><w:sz w:val="28"/></w:rPr>
  </w:style>
</w:styles>
"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", "".join(document_parts))
        docx.writestr("word/styles.xml", styles_xml)
        docx.writestr("word/settings.xml", '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        docx.writestr("word/numbering.xml", '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')


def _escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


if __name__ == "__main__":
    unittest.main()
