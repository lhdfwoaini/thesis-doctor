from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


CASE_NAMES = (
    "reference_case_good_enough.docx",
    "reference_case_bad_style.docx",
    "reference_case_bad_structure.docx",
    "reference_case_bad_heading_style.docx",
    "reference_case_bad_layout_table.docx",
)


def generate_reference_cases(out_dir: Path) -> tuple[Path, ...]:
    out_dir.mkdir(parents=True, exist_ok=True)
    good = out_dir / CASE_NAMES[0]
    bad_style = out_dir / CASE_NAMES[1]
    bad_structure = out_dir / CASE_NAMES[2]
    bad_heading_style = out_dir / CASE_NAMES[3]
    bad_layout_table = out_dir / CASE_NAMES[4]

    _write_case_docx(
        good,
        paragraphs=[
            ("Heading1", "Chapter 1 Fictional Introduction"),
            ("Normal", "Abstract"),
            ("Normal", "This is a fictional abstract used only for local format testing."),
            ("Normal", "Keywords: format; structure; reference"),
            ("Heading2", "1.1 Fictional Background"),
            ("Normal", "This fictional body paragraph is intentionally short and contains no real thesis content."),
            ("Normal", "Figure 1-1 Fictional workflow diagram"),
            ("Normal", "Table 1-1 Fictional parameter table"),
            ("Normal", "References"),
            ("Normal", "[1] Fictional Author. Local format checking study [J]. Fictional Journal, 2026."),
        ],
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        normal_font="SimSun",
        normal_size_half_points=24,
        normal_line_spacing_twips=360,
        spacing_before_twips=0,
        spacing_after_twips=0,
    )
    _write_case_docx(
        bad_style,
        paragraphs=[
            ("Heading1", "Chapter 1 Bad Style Case"),
            ("Normal", "Abstract"),
            ("Normal", "This fictional body paragraph uses intentionally wrong style settings."),
            ("Normal", "Keywords: style, wrong"),
            ("Heading2", "1.1 Wrong Body Style"),
            ("Normal", "This body sample should trigger effective style mismatch checks."),
            ("Normal", "Figure 1 Bad figure caption"),
            ("Normal", "Table 1 Bad table caption"),
            ("Normal", "References"),
            ("Normal", "[1] Fictional Author. Missing expected type mark."),
        ],
        page_width_twips=12240,
        page_height_twips=15840,
        margins_twips={"top": 720, "right": 720, "bottom": 720, "left": 720},
        normal_font="Arial",
        normal_size_half_points=21,
        normal_line_spacing_twips=240,
        spacing_before_twips=240,
        spacing_after_twips=240,
    )
    _write_case_docx(
        bad_structure,
        paragraphs=[
            ("Heading1", "Chapter 1 Bad Structure Case"),
            ("Normal", "Keywords: one, two, three, four, five, six"),
            ("Normal", "This fictional body paragraph cites [99] and refers to Figure 3-9."),
            ("Normal", "Figure 1 Fictional caption without chapter numbering"),
            ("Normal", "Table 3 Fictional caption without chapter numbering"),
            ("Normal", "References"),
            ("Normal", "[1] Fictional Author. Missing type mark."),
        ],
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        normal_font="SimSun",
        normal_size_half_points=24,
        normal_line_spacing_twips=360,
        spacing_before_twips=0,
        spacing_after_twips=0,
    )
    _write_case_docx(
        bad_heading_style,
        paragraphs=[
            ("Title", "Fictional Thesis Title With Wrong Style"),
            ("Heading1", "Chapter 1 Bad Heading Style!"),
            ("Normal", "Abstract"),
            ("Normal", "This fictional case is only used to validate heading style checks."),
            ("Normal", "Keywords: heading; style; validation"),
            ("Heading2", "1.1 First Section Wrong Style"),
            ("Normal", "This fictional body paragraph contains no real thesis content."),
            ("Heading3", "1.2 Second Level Uses Wrong Number Pattern"),
            ("Normal", "Another fictional body paragraph."),
            ("Heading4", "(1) Third Level Clause"),
            ("Normal", "References"),
            ("Normal", "[1] Fictional Author. Local heading style validation [J]. Fictional Journal, 2026."),
        ],
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        normal_font="SimSun",
        normal_size_half_points=24,
        normal_line_spacing_twips=360,
        spacing_before_twips=0,
        spacing_after_twips=0,
        heading_style_specs={
            "Title": {"font": "Arial", "size": 40, "alignment": "left", "line": 240, "before": 0, "after": 0},
            "Heading1": {"font": "Arial", "size": 28, "alignment": "left", "line": 360, "before": 0, "after": 0},
            "Heading2": {"font": "Calibri", "size": 24, "alignment": "center", "line": 360, "before": 0, "after": 0},
            "Heading3": {"font": "SimSun", "size": 22, "alignment": "left", "line": 360, "before": 0, "after": 0},
            "Heading4": {"font": "Arial", "size": 20, "alignment": "right", "line": 360, "before": 0, "after": 0},
        },
    )
    _write_case_docx(
        bad_layout_table,
        paragraphs=[
            ("Heading1", "Chapter 1 Bad Layout Table Case"),
            ("Normal", "Abstract"),
            ("Normal", "This fictional case validates layout and table checks only."),
            ("Normal", "Keywords: layout; table; header"),
            ("Normal", "Figure 1-1 Fictional caption placed before the figure object"),
            ("__DRAWING__", ""),
            ("__TABLE__", ""),
            ("Normal", "Table 1-1 Fictional caption placed below the table"),
            ("Normal", "References"),
            ("Normal", "[1] Fictional Author. Local layout validation [J]. Fictional Journal, 2026."),
        ],
        page_width_twips=11906,
        page_height_twips=16838,
        margins_twips={"top": 1417, "right": 1417, "bottom": 1417, "left": 1417},
        normal_font="SimSun",
        normal_size_half_points=24,
        normal_line_spacing_twips=360,
        spacing_before_twips=0,
        spacing_after_twips=0,
        include_left_right_table_borders=True,
    )
    return good, bad_style, bad_structure, bad_heading_style, bad_layout_table


def _write_case_docx(
    path: Path,
    *,
    paragraphs: list[tuple[str, str]],
    page_width_twips: int,
    page_height_twips: int,
    margins_twips: dict[str, int],
    normal_font: str,
    normal_size_half_points: int,
    normal_line_spacing_twips: int,
    spacing_before_twips: int,
    spacing_after_twips: int,
    heading_style_specs: dict[str, dict[str, object]] | None = None,
    include_left_right_table_borders: bool = False,
) -> None:
    document_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
    ]
    for style_id, text in paragraphs:
        if style_id == "__DRAWING__":
            document_parts.append(
                '<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"/></w:drawing></w:r></w:p>'
            )
            continue
        if style_id == "__TABLE__":
            document_parts.append(_table_xml(include_left_right_table_borders))
            continue
        document_parts.append("<w:p><w:pPr>")
        if style_id:
            document_parts.append(f'<w:pStyle w:val="{_escape_xml(style_id)}"/>')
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

    styles_xml = _styles_xml(
        normal_font=normal_font,
        normal_size_half_points=normal_size_half_points,
        normal_line_spacing_twips=normal_line_spacing_twips,
        spacing_before_twips=spacing_before_twips,
        spacing_after_twips=spacing_after_twips,
        heading_style_specs=heading_style_specs,
    )
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", "".join(document_parts))
        docx.writestr("word/styles.xml", styles_xml)
        docx.writestr("word/settings.xml", '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        docx.writestr("word/numbering.xml", '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')


def _styles_xml(
    *,
    normal_font: str,
    normal_size_half_points: int,
    normal_line_spacing_twips: int,
    spacing_before_twips: int,
    spacing_after_twips: int,
    heading_style_specs: dict[str, dict[str, object]] | None = None,
) -> str:
    specs = _default_heading_style_specs()
    if heading_style_specs:
        for style_id, overrides in heading_style_specs.items():
            specs.setdefault(style_id, {}).update(overrides)
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault>
      <w:rPr>
        <w:rFonts w:ascii="{_escape_xml(normal_font)}" w:eastAsia="{_escape_xml(normal_font)}"/>
        <w:sz w:val="{normal_size_half_points}"/>
      </w:rPr>
    </w:rPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:pPr>
      <w:spacing w:before="{spacing_before_twips}" w:after="{spacing_after_twips}" w:line="{normal_line_spacing_twips}" w:lineRule="auto"/>
    </w:pPr>
    <w:rPr>
      <w:rFonts w:ascii="{_escape_xml(normal_font)}" w:eastAsia="{_escape_xml(normal_font)}"/>
      <w:sz w:val="{normal_size_half_points}"/>
    </w:rPr>
  </w:style>
  {_heading_style_xml("Title", "Title", specs["Title"])}
  {_heading_style_xml("Heading1", "Heading 1", specs["Heading1"])}
  {_heading_style_xml("Heading2", "Heading 2", specs["Heading2"])}
  {_heading_style_xml("Heading3", "Heading 3", specs["Heading3"])}
  {_heading_style_xml("Heading4", "Heading 4", specs["Heading4"])}
</w:styles>
"""


def _default_heading_style_specs() -> dict[str, dict[str, object]]:
    return {
        "Title": {"font": "SimHei", "size": 44, "alignment": "center", "line": 240, "before": 120, "after": 120},
        "Heading1": {"font": "SimHei", "size": 36, "alignment": "center", "line": 240, "before": 120, "after": 120},
        "Heading2": {"font": "SimHei", "size": 30, "alignment": "left", "line": 240, "before": 120, "after": 120},
        "Heading3": {"font": "SimHei", "size": 28, "alignment": "left", "line": 240, "before": 120, "after": 120},
        "Heading4": {"font": "SimHei", "size": 24, "alignment": "left", "line": 240, "before": 120, "after": 120},
    }


def _table_xml(include_left_right_borders: bool) -> str:
    borders = ""
    if include_left_right_borders:
        borders = (
            "<w:tblPr><w:tblBorders>"
            '<w:left w:val="single" w:sz="8" w:color="000000"/>'
            '<w:right w:val="single" w:sz="8" w:color="000000"/>'
            '<w:top w:val="single" w:sz="8" w:color="000000"/>'
            '<w:bottom w:val="single" w:sz="8" w:color="000000"/>'
            "</w:tblBorders></w:tblPr>"
        )
    return (
        "<w:tbl>"
        f"{borders}"
        "<w:tr><w:tc><w:p><w:r><w:t>fictional cell</w:t></w:r></w:p></w:tc></w:tr>"
        "</w:tbl>"
    )


def _heading_style_xml(style_id: str, name: str, spec: dict[str, object]) -> str:
    font = str(spec["font"])
    size = int(spec["size"])
    alignment = str(spec["alignment"])
    line = int(spec["line"])
    before = int(spec["before"])
    after = int(spec["after"])
    return f"""
  <w:style w:type="paragraph" w:styleId="{_escape_xml(style_id)}">
    <w:name w:val="{_escape_xml(name)}"/>
    <w:basedOn w:val="Normal"/>
    <w:pPr>
      <w:jc w:val="{_escape_xml(alignment)}"/>
      <w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>
    </w:pPr>
    <w:rPr>
      <w:b/>
      <w:rFonts w:ascii="{_escape_xml(font)}" w:eastAsia="{_escape_xml(font)}"/>
      <w:sz w:val="{size}"/>
    </w:rPr>
  </w:style>"""


def _escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
