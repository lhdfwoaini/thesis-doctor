from __future__ import annotations

import re
from dataclasses import dataclass

from thesis_doctor.models import DocumentSnapshot, ParagraphInfo


@dataclass(frozen=True)
class ParagraphContext:
    paragraph: ParagraphInfo
    section_label: str | None
    local_body_index: int | None
    is_reference_area: bool = False


def enrich_customer_locations(rows: list[dict[str, str]], snapshot: DocumentSnapshot) -> list[dict[str, str]]:
    return [{**row, "customer_location": format_customer_location(row, snapshot)} for row in rows]


def format_customer_location(row: dict[str, str], snapshot: DocumentSnapshot) -> str:
    code = row.get("code", "")
    category = row.get("category", "")
    location = row.get("location", "")
    evidence = row.get("evidence_preview", "")
    combined = " ".join(str(part or "") for part in (evidence, location, row.get("message", "")))

    if _is_figure_issue(code, category):
        figure = _extract_figure_number(combined)
        if figure:
            suffix = "图题处" if "CAPTION" in code and "WITHOUT_CAPTION" not in code else "附近"
            return f"图 {figure} {suffix}"
        paragraph = _paragraph_from_location(location, snapshot)
        context = _context_for_paragraph(paragraph, snapshot) if paragraph else None
        if context and context.section_label:
            return f"{context.section_label} 图对象附近"
        return "图对象附近（未识别到图号）"

    if _is_table_issue(code, category):
        table = _extract_table_number(combined)
        if table:
            suffix = "表题处" if "CAPTION" in code and "WITHOUT_CAPTION" not in code else "附近"
            return f"表 {table} {suffix}"
        return "表格附近（未识别到表号）"

    if _is_header_footer_issue(code, category, location):
        if "PAGE" in location.upper() or "页码" in location:
            return "页脚页码域"
        return "页眉/页脚"

    paragraph = _paragraph_from_location(location, snapshot)
    if _is_heading_issue(code, category) and paragraph:
        text = _paragraph_text(paragraph)
        if text:
            return f"{text} 标题处"

    if paragraph:
        if paragraph.is_reference_heading_candidate:
            return "参考文献列表附近"
        context = _context_for_paragraph(paragraph, snapshot)
        if context:
            if context.is_reference_area:
                return "参考文献列表附近"
            if context.section_label and context.local_body_index:
                return f"{context.section_label} 第 {context.local_body_index} 段"

    number = _paragraph_number_from_text(location)
    if number is not None:
        return f"第 {number} 段附近"
    return _structure_location(location)


def _build_paragraph_contexts(snapshot: DocumentSnapshot) -> dict[int, ParagraphContext]:
    contexts: dict[int, ParagraphContext] = {}
    current_section: str | None = None
    local_body_count = 0
    in_reference_area = False

    for paragraph in snapshot.paragraphs:
        text = _paragraph_text(paragraph)
        heading_label = _heading_label(text, paragraph)
        if heading_label:
            current_section = heading_label
            local_body_count = 0
            if _is_reference_heading_text(text):
                in_reference_area = True
            contexts[paragraph.index] = ParagraphContext(paragraph, current_section, None, in_reference_area)
            continue

        if paragraph.is_empty or paragraph.is_figure_caption_candidate or paragraph.is_table_caption_candidate:
            contexts[paragraph.index] = ParagraphContext(paragraph, current_section, None, in_reference_area)
            continue

        local_body_count += 1
        contexts[paragraph.index] = ParagraphContext(paragraph, current_section, local_body_count, in_reference_area)

    return contexts


def _context_for_paragraph(paragraph: ParagraphInfo | None, snapshot: DocumentSnapshot) -> ParagraphContext | None:
    if paragraph is None:
        return None
    return _build_paragraph_contexts(snapshot).get(paragraph.index)


def _paragraph_from_location(location: str, snapshot: DocumentSnapshot) -> ParagraphInfo | None:
    number = _paragraph_number_from_text(location)
    if number is None:
        match = re.search(r"\bp(\d+)\b", location)
        number = int(match.group(1)) if match else None
    if number is None:
        return None
    for paragraph in snapshot.paragraphs:
        if paragraph.index == number:
            return paragraph
    return None


def _paragraph_number_from_text(value: str) -> int | None:
    for pattern in (r"paragraph\s+(\d+)", r"第\s*(\d+)\s*段", r"\bp(\d+)\b"):
        match = re.search(pattern, value, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def _paragraph_text(paragraph: ParagraphInfo) -> str:
    return (paragraph.text_for_checks or paragraph.text_preview or "").strip()


def _heading_label(text: str, paragraph: ParagraphInfo) -> str | None:
    if not text:
        return None
    abstract = text.strip().lower()
    if abstract in {"摘要", "摘 要"}:
        return "中文摘要"
    if abstract == "abstract":
        return "英文摘要"
    if _is_reference_heading_text(text):
        return "参考文献列表"

    numbered = re.match(r"^(\d+(?:\.\d+){0,5})\s*(.+)?$", text)
    if numbered and (paragraph.is_heading_candidate or len(text) <= 60):
        return numbered.group(1)

    chapter = re.match(r"^第\s*([一二三四五六七八九十百千万0-9]+)\s*章\b", text)
    if chapter:
        return f"第 {chapter.group(1)} 章"

    if paragraph.is_heading_candidate and len(text) <= 60:
        return text
    return None


def _is_reference_heading_text(text: str) -> bool:
    return text.strip().lower() in {"参考文献", "references", "reference"}


def _is_heading_issue(code: str, category: str) -> bool:
    return "HEADING" in code or category == "heading" or category == "reference_heading_style"


def _is_figure_issue(code: str, category: str) -> bool:
    return "FIGURE" in code or "figure" in category


def _is_table_issue(code: str, category: str) -> bool:
    return "TABLE" in code or "table" in category


def _is_header_footer_issue(code: str, category: str, location: str) -> bool:
    text = f"{code} {category} {location}".upper()
    return "HEADER" in text or "FOOTER" in text or "PAGE_NUMBER" in text or "PAGE FIELD" in text


def _extract_figure_number(text: str) -> str | None:
    match = re.search(r"图\s*([0-9]+(?:[-.－—][0-9]+){0,4})", text)
    if not match:
        return None
    return _normalize_number(match.group(1))


def _extract_table_number(text: str) -> str | None:
    match = re.search(r"表\s*([0-9]+(?:[-.－—][0-9]+){0,4})", text)
    if not match:
        return None
    return _normalize_number(match.group(1))


def _normalize_number(value: str) -> str:
    return value.replace("－", "-").replace("—", "-")


def _structure_location(location: str) -> str:
    low = location.lower()
    if "reference" in low or "参考文献" in location:
        return "参考文献列表附近"
    if "footer" in low or "header" in low:
        return "页眉/页脚"
    return location or "文档相应位置"
