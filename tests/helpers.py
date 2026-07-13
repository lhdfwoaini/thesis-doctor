from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


LONG_PARAGRAPH = (
    "这是一个用于测试隐私截断的普通段落，内容刻意写得比较长，"
    "不应该被完整写入 report.md 或 summary.json，只能出现短定位片段。"
)


def create_minimal_docx(path: Path, *, include_reference_heading: bool = True) -> None:
    paragraphs = [
        ('<w:pStyle w:val="Heading1"/>', "第1章 绪论"),
        ("", LONG_PARAGRAPH),
        ("", "图1-1 模型结构示意图"),
        ("", "表1-1 参数设置"),
    ]
    if include_reference_heading:
        paragraphs.append(("", "参考文献"))
    paragraphs.append(("", ""))

    create_docx_from_paragraphs(path, paragraphs, table_count=1)


def create_docx_from_paragraphs(
    path: Path,
    paragraphs: list[tuple[str, str] | str],
    *,
    table_count: int = 0,
) -> None:
    normalized: list[tuple[str, str]] = []
    for paragraph in paragraphs:
        if isinstance(paragraph, tuple):
            normalized.append(paragraph)
        else:
            normalized.append(("", paragraph))

    document_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
    ]
    for style_xml, text in normalized:
        document_parts.append("<w:p><w:pPr>")
        document_parts.append(style_xml)
        document_parts.append("</w:pPr><w:r><w:t>")
        document_parts.append(_escape_xml(text))
        document_parts.append("</w:t></w:r></w:p>")
    for _ in range(table_count):
        document_parts.append(
            "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>单元格</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        )
    document_parts.append("</w:body></w:document>")

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="Heading 1"/>
  </w:style>
</w:styles>
"""

    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", "".join(document_parts))
        docx.writestr("word/styles.xml", styles_xml)


def _escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def create_reference_format_docx(path: Path) -> None:
    paragraphs = [
        ("", "毕业论文格式要求：页面采用 A4 纸，页边距上、下、左、右均为 25mm。"),
        ("", "正文采用小四宋体，1.5 倍行距。"),
        ("", "论文结构顺序：中文摘要、英文摘要、目录、正文、参考文献。"),
        ("", "关键词 3-5 个，使用分号分隔，关键词后不加标点。"),
        ("", "图号按章编排，图题置于图下，编号形式为图 1-1。"),
        ("", "表序按章编排，表题置于表上，编号形式为表 1-1。"),
        ("", "参考文献采用 GB/T 7714 格式，编号采用 [1] 形式，并标注文献类型标识如 [J]、[M]、[D]。"),
    ]
    _create_docx_with_layout(
        path,
        paragraphs,
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        body_font="宋体",
        body_size_half_points=24,
        line_spacing_twips=360,
    )


def create_day10_normative_reference_docx(path: Path) -> None:
    paragraphs = [
        ("", "DAY10_FULL_REFERENCE_PARAGRAPH_SHOULD_NOT_BE_SAVED " + "x" * 180),
        ("", "毕业论文格式要求：页面采用 A4 纸，210×297mm，上、下、左、右边距各 25mm。"),
        ("", "正文采用小四号宋体，1.5 倍行距，段前段后无空行。"),
        ("", "论文结构顺序：封面、中文摘要、英文摘要、目录、正文、参考文献。"),
        ("", "关键词一般为 3-5 个，关键词之间用分号分开，最后一个关键词后不打标点。"),
        ("", "图号按章编排，如图 1-1，图题置于图下，图号与图名之间空一格。"),
        ("", "表序按章编排，如表 1-1，表题置于表上，表序与表名之间空一格。"),
        ("", "公式序号按章编排，如(1-1)。"),
        ("", "参考文献书写格式应符合 GB7714-87，条目应有类型标识如 [J]、[M]、[D]。"),
    ]
    _create_docx_with_layout(
        path,
        paragraphs,
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        body_font="瀹嬩綋",
        body_size_half_points=24,
        line_spacing_twips=360,
    )


def create_thesis_for_reference_compare(
    path: Path,
    *,
    include_long_private_paragraph: bool = False,
) -> None:
    paragraphs: list[tuple[str, str]] = [
        ('<w:pStyle w:val="Heading1"/>', "1 绪论"),
        ("", "中文摘要"),
        ("", "关键词：论文格式, 体检"),
        ("", "目录"),
        ("", "正文开始。"),
        ("", "图 1 系统结构图"),
        ("", "表 1 参数表"),
        ("", "参考文献"),
        ("", "[1] 张三. 论文格式研究."),
    ]
    if include_long_private_paragraph:
        paragraphs.insert(4, ("", LONG_PARAGRAPH))

    _create_docx_with_layout(
        path,
        paragraphs,
        page_width_twips=12240,
        page_height_twips=15840,
        margins_twips={"top": 1134, "right": 1134, "bottom": 1134, "left": 1134},
        body_font="Calibri",
        body_size_half_points=22,
        line_spacing_twips=240,
    )


def _create_docx_with_layout(
    path: Path,
    paragraphs: list[tuple[str, str]],
    *,
    page_width_twips: int,
    page_height_twips: int,
    margins_twips: dict[str, int],
    body_font: str,
    body_size_half_points: int,
    line_spacing_twips: int,
) -> None:
    document_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
    ]
    for style_xml, text in paragraphs:
        document_parts.append("<w:p><w:pPr>")
        document_parts.append(style_xml)
        document_parts.append("</w:pPr><w:r><w:t>")
        document_parts.append(_escape_xml(text))
        document_parts.append("</w:t></w:r></w:p>")
    document_parts.append(
        (
            "<w:sectPr>"
            f'<w:pgSz w:w="{page_width_twips}" w:h="{page_height_twips}"/>'
            f'<w:pgMar w:top="{margins_twips["top"]}" w:right="{margins_twips["right"]}" '
            f'w:bottom="{margins_twips["bottom"]}" w:left="{margins_twips["left"]}" '
            'w:header="720" w:footer="720" w:gutter="0"/>'
            "</w:sectPr>"
        )
    )
    document_parts.append("</w:body></w:document>")

    styles_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:pPr>
      <w:spacing w:line="{line_spacing_twips}" w:lineRule="auto"/>
    </w:pPr>
    <w:rPr>
      <w:rFonts w:ascii="{_escape_xml(body_font)}" w:eastAsia="{_escape_xml(body_font)}"/>
      <w:sz w:val="{body_size_half_points}"/>
    </w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="Heading 1"/>
    <w:rPr>
      <w:b/>
      <w:rFonts w:ascii="{_escape_xml(body_font)}" w:eastAsia="{_escape_xml(body_font)}"/>
      <w:sz w:val="{body_size_half_points + 4}"/>
    </w:rPr>
  </w:style>
</w:styles>
"""

    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", "".join(document_parts))
        docx.writestr("word/styles.xml", styles_xml)
        docx.writestr("word/settings.xml", '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        docx.writestr("word/numbering.xml", '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
