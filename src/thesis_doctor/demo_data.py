from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


DEMO_PARAGRAPHS: list[tuple[str, str]] = [
    ('<w:pStyle w:val="Heading1"/>', "第1章 绪论"),
    ("", "摘要"),
    ("", "关键词：模型；格式检查；演示文档"),
    (
        "",
        "这是一段用于演示论文格式体检工具的虚构段落，不代表任何真实论文内容。"
        "正文中引用图1-1和表1-1，也故意引用图9-9用于展示交叉引用风险。[1-2]",
    ),
    ("", "1.2 跳级标题示例"),
    ("", "图1-1 模型结构示意图"),
    ("", "图1-1 重复编号示意图"),
    ("", "表1-1 参数设置"),
    ("", ""),
    ("", "参考文献"),
    ("", "[1] 张三. 虚构文献题名[J]. 演示期刊, 2024, 1(1): 1-2."),
]


def create_demo_docx(path: Path) -> Path:
    """Create a fully fictional demo .docx using only the standard library."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("[Content_Types].xml", _content_types_xml())
        docx.writestr("_rels/.rels", _root_rels_xml())
        docx.writestr("word/document.xml", _document_xml())
        docx.writestr("word/styles.xml", _styles_xml())
        docx.writestr("docProps/core.xml", _core_props_xml())
        docx.writestr("docProps/app.xml", _app_props_xml())
    return path


def _document_xml() -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
    ]
    for style_xml, text in DEMO_PARAGRAPHS:
        parts.append("<w:p><w:pPr>")
        parts.append(style_xml)
        parts.append("</w:pPr><w:r><w:t>")
        parts.append(escape(text))
        parts.append("</w:t></w:r></w:p>")
    parts.append(
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>虚构表格单元格</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    parts.append("</w:body></w:document>")
    return "".join(parts)


def _styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="Heading 1"/>
  </w:style>
</w:styles>
"""


def _content_types_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>
"""


def _root_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""


def _core_props_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:creator>thesis-doctor</dc:creator>
  <dc:title>thesis-doctor fictional demo</dc:title>
</cp:coreProperties>
"""


def _app_props_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>thesis-doctor</Application>
</Properties>
"""
