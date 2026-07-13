from __future__ import annotations

import re
import zipfile
from xml.etree import ElementTree
from pathlib import Path

from thesis_doctor.models import DocumentSnapshot, DocumentSummary, ParagraphInfo


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_PREVIEW_CHARS = 48


class DocxReadError(Exception):
    """Raised when a .docx cannot be read as a Word zip package."""


def summarize_docx(input_docx: Path) -> DocumentSummary:
    """Return safe file-level metadata for the Day 1 placeholder report."""
    stat = input_docx.stat()
    return DocumentSummary(
        input_file=input_docx.name,
        file_size_bytes=stat.st_size,
        status="placeholder",
        source_modified=False,
    )


def read_docx_snapshot(input_docx: Path) -> DocumentSnapshot:
    parse_warnings: list[str] = []
    try:
        with zipfile.ZipFile(input_docx) as docx:
            document_xml = _read_required_xml(docx, "word/document.xml")
            styles_xml = _read_optional_xml(docx, "word/styles.xml", parse_warnings)
    except zipfile.BadZipFile as exc:
        raise DocxReadError("文件不是有效的 .docx zip 包") from exc
    except KeyError as exc:
        raise DocxReadError("缺少 word/document.xml，无法读取正文结构") from exc
    except ElementTree.ParseError as exc:
        raise DocxReadError("docx 内部 XML 解析失败") from exc

    style_names = _parse_style_names(styles_xml, parse_warnings)
    body = document_xml.find("w:body", WORD_NS)
    if body is None:
        raise DocxReadError("word/document.xml 缺少正文 body")

    paragraphs = _parse_body_paragraphs(body, style_names)
    table_count = len(body.findall(".//w:tbl", WORD_NS))
    reference_section_found = any(p.is_reference_heading_candidate for p in paragraphs)

    return DocumentSnapshot(
        file_name=input_docx.name,
        file_size_bytes=input_docx.stat().st_size,
        paragraph_count=len(paragraphs),
        table_count=table_count,
        heading_candidate_count=sum(p.is_heading_candidate for p in paragraphs),
        figure_caption_candidate_count=sum(p.is_figure_caption_candidate for p in paragraphs),
        table_caption_candidate_count=sum(p.is_table_caption_candidate for p in paragraphs),
        reference_section_found=reference_section_found,
        parse_warnings=parse_warnings,
        paragraphs=paragraphs,
        source_modified=False,
    )


def _read_required_xml(docx: zipfile.ZipFile, name: str) -> ElementTree.Element:
    return ElementTree.fromstring(docx.read(name))


def _read_optional_xml(
    docx: zipfile.ZipFile,
    name: str,
    parse_warnings: list[str],
) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(docx.read(name))
    except KeyError:
        parse_warnings.append(f"{name} not found")
        return None
    except ElementTree.ParseError:
        parse_warnings.append(f"{name} parse failed")
        return None


def _parse_style_names(
    styles_xml: ElementTree.Element | None,
    parse_warnings: list[str],
) -> dict[str, str]:
    if styles_xml is None:
        return {}

    style_names: dict[str, str] = {}
    for style in styles_xml.findall("w:style", WORD_NS):
        style_id = style.attrib.get(f"{W_NS}styleId")
        name_el = style.find("w:name", WORD_NS)
        style_name = name_el.attrib.get(f"{W_NS}val") if name_el is not None else None
        if style_id and style_name:
            style_names[style_id] = style_name
    if not style_names:
        parse_warnings.append("No paragraph styles found in styles.xml")
    return style_names


def _parse_body_paragraphs(
    body: ElementTree.Element,
    style_names: dict[str, str],
) -> list[ParagraphInfo]:
    paragraphs: list[ParagraphInfo] = []
    for child in list(body):
        if child.tag != f"{W_NS}p":
            continue
        index = len(paragraphs) + 1
        text = _paragraph_text(child)
        style_id = _paragraph_style_id(child)
        style_name = style_names.get(style_id or "")
        stripped = text.strip()
        paragraphs.append(
            ParagraphInfo(
                index=index,
                text_preview=make_preview(stripped),
                text_length=len(stripped),
                style_id=style_id,
                style_name=style_name,
                is_empty=not stripped,
                is_heading_candidate=_is_heading_candidate(stripped, style_id, style_name),
                is_figure_caption_candidate=_is_figure_caption(stripped),
                is_table_caption_candidate=_is_table_caption(stripped),
                is_reference_heading_candidate=_is_reference_heading(stripped),
                text_for_checks=stripped,
            )
        )
    return paragraphs


def _paragraph_text(paragraph: ElementTree.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(".//w:t", WORD_NS))


def _paragraph_style_id(paragraph: ElementTree.Element) -> str | None:
    style_el = paragraph.find("w:pPr/w:pStyle", WORD_NS)
    if style_el is None:
        return None
    return style_el.attrib.get(f"{W_NS}val")


def make_preview(text: str, max_chars: int = MAX_PREVIEW_CHARS) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars].rstrip() + "..."


def _is_heading_candidate(text: str, style_id: str | None, style_name: str | None) -> bool:
    if not text:
        return False
    style_text = f"{style_id or ''} {style_name or ''}".lower()
    if "heading" in style_text or "标题" in style_text:
        return True
    if re.match(r"^第\s*[0-9一二三四五六七八九十百]+\s*章\b", text):
        return True
    if re.match(r"^\d+(?:\.\d+){0,2}\s+\S+", text) and len(text) <= 40:
        return True
    return text.strip() in {
        "摘要",
        "Abstract",
        "关键词",
        "Key words",
        "Keywords",
        "参考文献",
        "References",
        "REFERENCE",
        "REFERENCES",
        "致谢",
    }


def _is_figure_caption(text: str) -> bool:
    return bool(
        re.match(r"^(图\s*\d+(?:[-.]\d+)?|Fig\.\s*\d+(?:[-.]\d+)?|Figure\s+\d+(?:[-.]\d+)?)\b", text, re.IGNORECASE)
    )


def _is_table_caption(text: str) -> bool:
    return bool(re.match(r"^(表\s*\d+(?:[-.]\d+)?|Table\s+\d+(?:[-.]\d+)?)\b", text, re.IGNORECASE))


def _is_reference_heading(text: str) -> bool:
    return text.strip() in {"参考文献", "References", "REFERENCE", "REFERENCES"}
