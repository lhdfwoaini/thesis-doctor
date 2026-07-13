from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from thesis_doctor.header_footer_reader import HeaderFooterSnapshot, read_header_footer_snapshot
from thesis_doctor.layout_inspector import LayoutSnapshot, inspect_layout
from thesis_doctor.paragraph_roles import ParagraphRole, classify_paragraph_role
from thesis_doctor.word_units import half_points_to_pt


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class StyleProperties:
    style_id: str
    style_type: str = "paragraph"
    name: str | None = None
    based_on: str | None = None
    font: str | None = None
    font_east_asia: str | None = None
    font_ascii: str | None = None
    font_hansi: str | None = None
    size_half_points: int | None = None
    line_spacing_twips: int | None = None
    spacing_before_twips: int | None = None
    spacing_after_twips: int | None = None
    alignment: str | None = None
    first_line_twips: int | None = None
    first_line_chars: int | None = None
    left_indent_twips: int | None = None
    right_indent_twips: int | None = None
    hanging_twips: int | None = None

    def merged_with(self, override: "StyleProperties") -> "StyleProperties":
        return StyleProperties(
            style_id=override.style_id or self.style_id,
            style_type=override.style_type or self.style_type,
            name=override.name or self.name,
            based_on=override.based_on or self.based_on,
            font=override.font or self.font,
            font_east_asia=override.font_east_asia or self.font_east_asia,
            font_ascii=override.font_ascii or self.font_ascii,
            font_hansi=override.font_hansi or self.font_hansi,
            size_half_points=override.size_half_points if override.size_half_points is not None else self.size_half_points,
            line_spacing_twips=override.line_spacing_twips if override.line_spacing_twips is not None else self.line_spacing_twips,
            spacing_before_twips=override.spacing_before_twips if override.spacing_before_twips is not None else self.spacing_before_twips,
            spacing_after_twips=override.spacing_after_twips if override.spacing_after_twips is not None else self.spacing_after_twips,
            alignment=override.alignment or self.alignment,
            first_line_twips=override.first_line_twips if override.first_line_twips is not None else self.first_line_twips,
            first_line_chars=override.first_line_chars if override.first_line_chars is not None else self.first_line_chars,
            left_indent_twips=override.left_indent_twips if override.left_indent_twips is not None else self.left_indent_twips,
            right_indent_twips=override.right_indent_twips if override.right_indent_twips is not None else self.right_indent_twips,
            hanging_twips=override.hanging_twips if override.hanging_twips is not None else self.hanging_twips,
        )

    def to_summary(self) -> dict[str, object]:
        return {
            "style_type": self.style_type,
            "name": self.name,
            "based_on": self.based_on,
            "font": self.font,
            "font_east_asia": self.font_east_asia,
            "font_ascii": self.font_ascii,
            "font_hansi": self.font_hansi,
            "size_half_points": self.size_half_points,
            "line_spacing_twips": self.line_spacing_twips,
            "spacing_before_twips": self.spacing_before_twips,
            "spacing_after_twips": self.spacing_after_twips,
            "alignment": self.alignment,
            "first_line_twips": self.first_line_twips,
            "first_line_chars": self.first_line_chars,
            "left_indent_twips": self.left_indent_twips,
            "right_indent_twips": self.right_indent_twips,
            "hanging_twips": self.hanging_twips,
        }


@dataclass(frozen=True)
class ParagraphStyleSample:
    index: int
    role: str
    role_confidence: float
    role_reasons: tuple[str, ...]
    text_preview: str
    effective_font: str | None = None
    effective_cn_font: str | None = None
    effective_latin_font: str | None = None
    effective_size_pt: float | None = None
    effective_cn_size_name: str | None = None
    effective_line_spacing: float | None = None
    effective_spacing_before_pt: float | None = None
    effective_spacing_after_pt: float | None = None
    effective_alignment: str | None = None
    effective_first_line_twips: int | None = None
    effective_first_line_chars: int | None = None
    effective_left_indent_twips: int | None = None
    effective_right_indent_twips: int | None = None
    effective_hanging_twips: int | None = None
    style_source_summary: str = ""

    def to_summary(self) -> dict[str, object]:
        return {
            "index": self.index,
            "role": self.role,
            "role_confidence": self.role_confidence,
            "role_reasons": list(self.role_reasons),
            "text_preview": self.text_preview,
            "effective_font": self.effective_font,
            "effective_cn_font": self.effective_cn_font,
            "effective_latin_font": self.effective_latin_font,
            "effective_size_pt": self.effective_size_pt,
            "effective_cn_size_name": self.effective_cn_size_name,
            "effective_line_spacing": self.effective_line_spacing,
            "effective_spacing_before_pt": self.effective_spacing_before_pt,
            "effective_spacing_after_pt": self.effective_spacing_after_pt,
            "effective_alignment": self.effective_alignment,
            "effective_first_line_twips": self.effective_first_line_twips,
            "effective_first_line_chars": self.effective_first_line_chars,
            "effective_left_indent_twips": self.effective_left_indent_twips,
            "effective_right_indent_twips": self.effective_right_indent_twips,
            "effective_hanging_twips": self.effective_hanging_twips,
            "style_source_summary": self.style_source_summary,
        }


@dataclass(frozen=True)
class DocxStyleProfile:
    page_width_twips: int | None = None
    page_height_twips: int | None = None
    margins_twips: dict[str, int] = field(default_factory=dict)
    body_font: str | None = None
    body_size_half_points: int | None = None
    body_line_spacing_twips: int | None = None
    body_spacing_before_twips: int | None = None
    body_spacing_after_twips: int | None = None
    body_alignment: str | None = None
    has_header_footer: bool = False
    header_footer_snapshot: HeaderFooterSnapshot | None = None
    layout_snapshot: LayoutSnapshot | None = None
    paragraph_styles: dict[str, dict[str, object]] = field(default_factory=dict)
    paragraph_style_samples: tuple[ParagraphStyleSample, ...] = ()
    warnings: tuple[str, ...] = ()


def extract_docx_style_profile(path: Path) -> DocxStyleProfile:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path) as docx:
            document_xml = _read_xml(docx, "word/document.xml", warnings)
            styles_xml = _read_xml(docx, "word/styles.xml", warnings)
            has_header_footer = any(
                name.startswith("word/header") or name.startswith("word/footer")
                for name in docx.namelist()
            )
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        warnings.append(f"style extraction failed: {exc}")
        return DocxStyleProfile(warnings=tuple(warnings))

    page_width, page_height, margins = _extract_section_properties(document_xml)
    header_footer_snapshot = read_header_footer_snapshot(path)
    layout_snapshot = inspect_layout(path)
    style_map, default_style = _extract_styles(styles_xml)
    normal = _resolve_effective_style("Normal", style_map, default_style)
    paragraph_styles = {
        style_id: _resolve_effective_style(style_id, style_map, default_style).to_summary()
        for style_id, style in style_map.items()
        if style.style_type == "paragraph"
    }
    paragraph_style_samples = tuple(_extract_paragraph_style_samples(document_xml, style_map, default_style))
    return DocxStyleProfile(
        page_width_twips=page_width,
        page_height_twips=page_height,
        margins_twips=margins,
        body_font=normal.font,
        body_size_half_points=normal.size_half_points,
        body_line_spacing_twips=normal.line_spacing_twips,
        body_spacing_before_twips=normal.spacing_before_twips,
        body_spacing_after_twips=normal.spacing_after_twips,
        body_alignment=normal.alignment,
        has_header_footer=has_header_footer,
        header_footer_snapshot=header_footer_snapshot,
        layout_snapshot=layout_snapshot,
        paragraph_styles=paragraph_styles,
        paragraph_style_samples=paragraph_style_samples,
        warnings=tuple(warnings + list(header_footer_snapshot.warnings) + list(layout_snapshot.warnings)),
    )


def extract_paragraph_style_samples(path: Path, *, max_per_role: int = 5) -> list[ParagraphStyleSample]:
    samples = extract_docx_style_profile(path).paragraph_style_samples
    counts: dict[str, int] = {}
    selected: list[ParagraphStyleSample] = []
    for sample in samples:
        if counts.get(sample.role, 0) >= max_per_role:
            continue
        counts[sample.role] = counts.get(sample.role, 0) + 1
        selected.append(sample)
    return selected


def is_a4_page(profile: DocxStyleProfile) -> bool:
    if profile.page_width_twips is None or profile.page_height_twips is None:
        return False
    width = min(profile.page_width_twips, profile.page_height_twips)
    height = max(profile.page_width_twips, profile.page_height_twips)
    return abs(width - 11906) <= 120 and abs(height - 16838) <= 120


def _read_xml(docx: zipfile.ZipFile, name: str, warnings: list[str]) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(docx.read(name))
    except KeyError:
        warnings.append(f"{name} not found")
        return None


def _extract_section_properties(root: ElementTree.Element | None) -> tuple[int | None, int | None, dict[str, int]]:
    if root is None:
        return None, None, {}
    sect = root.find(".//w:sectPr", WORD_NS)
    if sect is None:
        return None, None, {}

    pg_size = sect.find("w:pgSz", WORD_NS)
    width = _int_attr(pg_size, "w") if pg_size is not None else None
    height = _int_attr(pg_size, "h") if pg_size is not None else None

    margins: dict[str, int] = {}
    pg_margin = sect.find("w:pgMar", WORD_NS)
    if pg_margin is not None:
        for name in ("top", "right", "bottom", "left", "header", "footer"):
            value = _int_attr(pg_margin, name)
            if value is not None:
                margins[name] = value
    return width, height, margins


def _extract_styles(root: ElementTree.Element | None) -> tuple[dict[str, StyleProperties], StyleProperties]:
    if root is None:
        return {}, StyleProperties(style_id="_docDefaults")

    default_style = _extract_doc_defaults(root)
    styles: dict[str, StyleProperties] = {}
    for style in root.findall("w:style", WORD_NS):
        style_id = style.attrib.get(f"{W_NS}styleId")
        if not style_id:
            continue
        styles[style_id] = _extract_style_properties(style_id, style)
    return styles, default_style


def _extract_doc_defaults(root: ElementTree.Element) -> StyleProperties:
    defaults = root.find("w:docDefaults", WORD_NS)
    if defaults is None:
        return StyleProperties(style_id="_docDefaults")
    return _extract_properties_from_container("_docDefaults", "paragraph", defaults)


def _extract_style_properties(style_id: str, style: ElementTree.Element) -> StyleProperties:
    style_type = style.attrib.get(f"{W_NS}type", "paragraph")
    name_el = style.find("w:name", WORD_NS)
    based_on_el = style.find("w:basedOn", WORD_NS)
    props = _extract_properties_from_container(style_id, style_type, style)
    return StyleProperties(
        style_id=style_id,
        style_type=style_type,
        name=name_el.attrib.get(f"{W_NS}val") if name_el is not None else None,
        based_on=based_on_el.attrib.get(f"{W_NS}val") if based_on_el is not None else None,
        font=props.font,
        font_east_asia=props.font_east_asia,
        font_ascii=props.font_ascii,
        font_hansi=props.font_hansi,
        size_half_points=props.size_half_points,
        line_spacing_twips=props.line_spacing_twips,
        spacing_before_twips=props.spacing_before_twips,
        spacing_after_twips=props.spacing_after_twips,
        alignment=props.alignment,
        first_line_twips=props.first_line_twips,
        first_line_chars=props.first_line_chars,
        left_indent_twips=props.left_indent_twips,
        right_indent_twips=props.right_indent_twips,
        hanging_twips=props.hanging_twips,
    )


def _extract_properties_from_container(style_id: str, style_type: str, container: ElementTree.Element) -> StyleProperties:
    r_fonts = container.find(".//w:rFonts", WORD_NS)
    font = None
    font_east_asia = None
    font_ascii = None
    font_hansi = None
    if r_fonts is not None:
        font_east_asia = r_fonts.attrib.get(f"{W_NS}eastAsia")
        font_ascii = r_fonts.attrib.get(f"{W_NS}ascii")
        font_hansi = r_fonts.attrib.get(f"{W_NS}hAnsi")
        font = font_east_asia or font_ascii or font_hansi

    size_el = container.find(".//w:sz", WORD_NS)
    spacing_el = container.find(".//w:spacing", WORD_NS)
    alignment_el = container.find(".//w:jc", WORD_NS)
    indent_el = container.find(".//w:ind", WORD_NS)
    return StyleProperties(
        style_id=style_id,
        style_type=style_type,
        font=font,
        font_east_asia=font_east_asia,
        font_ascii=font_ascii,
        font_hansi=font_hansi,
        size_half_points=_int_attr(size_el, "val") if size_el is not None else None,
        line_spacing_twips=_int_attr(spacing_el, "line") if spacing_el is not None else None,
        spacing_before_twips=_int_attr(spacing_el, "before") if spacing_el is not None else None,
        spacing_after_twips=_int_attr(spacing_el, "after") if spacing_el is not None else None,
        alignment=alignment_el.attrib.get(f"{W_NS}val") if alignment_el is not None else None,
        first_line_twips=_int_attr(indent_el, "firstLine"),
        first_line_chars=_int_attr(indent_el, "firstLineChars"),
        left_indent_twips=_int_attr(indent_el, "left"),
        right_indent_twips=_int_attr(indent_el, "right"),
        hanging_twips=_int_attr(indent_el, "hanging"),
    )


def _resolve_effective_style(
    style_id: str,
    style_map: dict[str, StyleProperties],
    default_style: StyleProperties,
    seen: set[str] | None = None,
) -> StyleProperties:
    seen = seen or set()
    style = style_map.get(style_id)
    if style is None:
        return default_style
    if style_id in seen:
        return default_style.merged_with(style)
    seen.add(style_id)
    base = default_style
    if style.based_on:
        base = _resolve_effective_style(style.based_on, style_map, default_style, seen)
    return base.merged_with(style)


def _extract_paragraph_style_samples(
    document_xml: ElementTree.Element | None,
    style_map: dict[str, StyleProperties],
    default_style: StyleProperties,
    *,
    max_per_role: int = 5,
) -> list[ParagraphStyleSample]:
    if document_xml is None:
        return []
    body = document_xml.find("w:body", WORD_NS)
    if body is None:
        return []

    samples: list[ParagraphStyleSample] = []
    body_candidates: list[tuple[int, ParagraphStyleSample]] = []
    counts: dict[str, int] = {}
    paragraph_index = 0
    frontmatter_seen = False
    abstract_seen = False
    main_body_started = False
    for paragraph in body.findall("w:p", WORD_NS):
        paragraph_index += 1
        text = _paragraph_text(paragraph).strip()
        if not text:
            continue
        if _is_frontmatter_text(text):
            frontmatter_seen = True
        if _is_abstract_start_text(text) and not main_body_started:
            abstract_seen = True
        if _is_main_body_start_text(text):
            main_body_started = True
        style_id = _paragraph_style_id(paragraph) or "Normal"
        base = _resolve_effective_style(style_id, style_map, default_style)
        direct = _extract_properties_from_container(style_id, "paragraph", paragraph)
        effective = base.merged_with(direct)
        role_result = classify_paragraph_role(text, style_id=style_id, position_index=paragraph_index)
        role = role_result.role
        if not _should_keep_style_sample(role_result, text, style_id, effective):
            continue
        if role == "body":
            if main_body_started:
                rank = 0
            elif abstract_seen:
                rank = 1
            elif frontmatter_seen:
                continue
            else:
                rank = 2
            body_candidates.append((rank, _sample_from_effective_style(paragraph_index, role_result, text, style_id, effective)))
            continue
        if counts.get(role, 0) >= max_per_role:
            continue
        counts[role] = counts.get(role, 0) + 1
        samples.append(_sample_from_effective_style(paragraph_index, role_result, text, style_id, effective))
    if body_candidates:
        best_rank = min(rank for rank, _sample in body_candidates)
        for _rank, sample in [item for item in body_candidates if item[0] == best_rank][:max_per_role]:
            samples.append(sample)
    return sorted(samples, key=lambda sample: sample.index)


def _should_keep_style_sample(
    role_result: ParagraphRole,
    text: str,
    style_id: str,
    effective: StyleProperties,
) -> bool:
    if role_result.role != "body":
        return True
    compact = re.sub(r"\s+", "", text or "")
    lowered = (text or "").strip().lower()
    style = (style_id or "").lower()
    if not compact:
        return False
    if _is_frontmatter_text(text):
        return False
    if compact in {"摘要", "中文摘要", "目录", "目次", "参考文献", "abstract", "keywords"}:
        return False
    if lowered in {"abstract", "table of contents", "contents", "references", "bibliography"}:
        return False
    if "heading" in style or style.startswith(("title", "caption")):
        return False
    if re.match(r"^(第[一二三四五六七八九十百千万\d]+章|[一二三四五六七八九十百千万\d]+、|\d+(?:\.\d+){0,5}\s+)", text):
        return False
    if re.match(r"^(图|表)\s*\d+(?:[-.]\d+)*", text, flags=re.IGNORECASE):
        return False
    if re.match(r"^(figure|fig\.|table)\s+\d+", lowered):
        return False
    if re.match(r"^\s*\[?\d+\]?\s*[A-Z\u4e00-\u9fff].{8,}", text):
        return False
    if any(token in compact for token in ("原创性声明", "学位论文原创", "使用授权声明", "独创性声明")):
        return False
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    normalized_len = len(re.sub(r"\s+", "", text))
    is_centered = (effective.alignment or "").lower() == "center"
    if is_centered and normalized_len < 80:
        return False
    if cjk_count < 30 and normalized_len < 50:
        return False
    return True


def _is_frontmatter_text(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    lowered = (text or "").strip().lower()
    if not compact:
        return False
    tokens = (
        "\u5c01\u9762",
        "\u534e\u5357\u7406\u5de5\u5927\u5b66",
        "\u5b66\u4f4d\u8bba\u6587\u539f\u521b\u6027\u58f0\u660e",
        "\u539f\u521b\u6027\u58f0\u660e",
        "\u72ec\u521b\u6027\u58f0\u660e",
        "\u672c\u4eba\u90d1\u91cd\u58f0\u660e",
        "\u6240\u5448\u4ea4\u7684\u8bba\u6587\u662f\u672c\u4eba",
        "\u5b66\u4f4d\u8bba\u6587\u7248\u6743\u4f7f\u7528\u6388\u6743\u4e66",
        "\u7248\u6743\u4f7f\u7528\u6388\u6743\u4e66",
        "\u4fdd\u7559\u3001\u4f7f\u7528\u5b66\u4f4d\u8bba\u6587",
        "\u4f5c\u8005\u7b7e\u540d",
        "\u5bfc\u5e08\u7b7e\u540d",
        "\u65e5\u671f",
        "\u4fdd\u5bc6",
        "\u4e0d\u4fdd\u5bc6",
        "\u76ee\u5f55",
        "\u76ee\u6b21",
        "\u56fe\u76ee\u5f55",
        "\u8868\u76ee\u5f55",
        "\u81f4\u8c22",
        "\u53c2\u8003\u6587\u732e",
        "\u9644\u5f55",
    )
    if any(token in compact for token in tokens):
        return True
    return lowered in {
        "contents",
        "tableofcontents",
        "listoffigures",
        "listoftables",
        "acknowledgements",
        "acknowledgments",
        "references",
        "appendix",
    }


def _is_abstract_start_text(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    lowered = (text or "").strip().lower()
    return compact in {"摘要", "中文摘要", "摘 要".replace(" ", ""), "鎽樿", "涓枃鎽樿"} or lowered in {"abstract", "abstracts"}


def _is_main_body_start_text(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    stripped = (text or "").strip()
    if re.match(r"^第\s*[一二三四五六七八九十百千万0-9]+\s*章", stripped):
        return True
    if re.match(r"^第[一二三四五六七八九十百千万0-9]+章", compact):
        return True
    if re.match(r"^1(?:\.0)?\s*绪论?$", stripped):
        return True
    if re.match(r"^1\.1(?:\s|$)", stripped):
        return True
    return compact in {"绪论", "第一章绪论", "第1章绪论"}


def _sample_from_effective_style(
    index: int,
    role_result: ParagraphRole,
    text: str,
    style_id: str,
    effective: StyleProperties,
) -> ParagraphStyleSample:
    size_pt = half_points_to_pt(effective.size_half_points) if effective.size_half_points else None
    return ParagraphStyleSample(
        index=index,
        role=role_result.role,
        role_confidence=role_result.role_confidence,
        role_reasons=role_result.role_reasons,
        text_preview=_preview(text),
        effective_font=effective.font,
        effective_cn_font=effective.font_east_asia or effective.font,
        effective_latin_font=effective.font_ascii or effective.font_hansi or effective.font,
        effective_size_pt=size_pt,
        effective_cn_size_name=_cn_size_name(size_pt),
        effective_line_spacing=_line_spacing_multiple(effective.line_spacing_twips),
        effective_spacing_before_pt=_twips_to_pt(effective.spacing_before_twips),
        effective_spacing_after_pt=_twips_to_pt(effective.spacing_after_twips),
        effective_alignment=effective.alignment,
        effective_first_line_twips=effective.first_line_twips,
        effective_first_line_chars=effective.first_line_chars,
        effective_left_indent_twips=effective.left_indent_twips,
        effective_right_indent_twips=effective.right_indent_twips,
        effective_hanging_twips=effective.hanging_twips,
        style_source_summary=f"pStyle={style_id}",
    )


def _paragraph_text(paragraph: ElementTree.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(".//w:t", WORD_NS))


def _paragraph_style_id(paragraph: ElementTree.Element) -> str | None:
    style_el = paragraph.find("w:pPr/w:pStyle", WORD_NS)
    if style_el is None:
        return None
    return style_el.attrib.get(f"{W_NS}val")


def _paragraph_role(text: str, style_id: str | None) -> str:
    lowered = text.lower()
    style = (style_id or "").lower()
    if "heading1" in style or lowered.startswith(("chapter ", "1 ")):
        return "chapter_heading"
    if "heading2" in style or lowered.startswith("1.1 "):
        return "section_heading_level_1"
    if "heading3" in style or lowered.startswith("1.1.1 "):
        return "section_heading_level_2"
    if "abstract" in lowered:
        return "abstract_heading" if len(text) <= 20 else "abstract_body"
    if "keyword" in lowered:
        return "keywords"
    if lowered.startswith(("figure", "fig.", "图", "鍥")):
        return "figure_caption"
    if lowered.startswith(("table", "表", "琛")):
        return "table_caption"
    if "reference" in lowered or "鍙傝" in lowered:
        return "reference_heading" if len(text) <= 30 else "reference_item"
    return "body"


def _preview(text: str, max_chars: int = 48) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= max_chars:
        return normalized
    return normalized[: max_chars - 3].rstrip() + "..."


def _line_spacing_multiple(value: int | None) -> float | None:
    if value is None:
        return None
    return round(value / 240, 2)


def _twips_to_pt(value: int | None) -> float | None:
    if value is None:
        return None
    return round(value / 20, 2)


def _cn_size_name(size_pt: float | None) -> str | None:
    if size_pt is None:
        return None
    return {
        22.0: "二号",
        18.0: "小二",
        16.0: "三号",
        15.0: "小三",
        14.0: "四号",
        12.0: "小四",
        10.5: "五号",
    }.get(size_pt)


def _int_attr(element: ElementTree.Element | None, local_name: str) -> int | None:
    if element is None:
        return None
    value = element.attrib.get(f"{W_NS}{local_name}")
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None
