from __future__ import annotations

import re
from dataclasses import dataclass

from thesis_doctor.docx_reader import make_preview


@dataclass(frozen=True)
class ParagraphRole:
    role: str
    role_confidence: float
    role_reasons: tuple[str, ...]
    text_preview: str
    text_length: int


def classify_paragraph_role(
    text: str,
    *,
    style_id: str | None = None,
    style_name: str | None = None,
    position_index: int | None = None,
) -> ParagraphRole:
    stripped = " ".join(text.split())
    lowered = stripped.lower()
    style_text = f"{style_id or ''} {style_name or ''}".lower()
    reasons: list[str] = []

    if not stripped:
        return _role("unknown", 0.0, ["empty paragraph"], stripped)
    if len(stripped) > 90:
        return _role("body", 0.75, ["long paragraph is treated as body"], stripped)

    if _is_caption(lowered, stripped):
        return _role("caption", 0.9, ["caption pattern"], stripped)
    if _is_reference_item(stripped):
        return _role("reference_item", 0.9, ["reference item pattern"], stripped)
    if _is_reference_heading(lowered, stripped):
        return _role("reference_heading", 0.85, ["reference heading text"], stripped)

    if "title" in style_text and position_index in {None, 1, 2, 3, 4, 5}:
        return _role("thesis_title", 0.8, ["title style near document start"], stripped)
    if "heading1" in style_text or "heading 1" in style_text:
        return _role("chapter_heading", 0.9, ["Heading 1 style"], stripped)
    if "heading2" in style_text or "heading 2" in style_text:
        return _role("section_heading_level_1", 0.9, ["Heading 2 style"], stripped)
    if "heading3" in style_text or "heading 3" in style_text:
        return _role("section_heading_level_2", 0.9, ["Heading 3 style"], stripped)
    if "heading4" in style_text or "heading 4" in style_text:
        return _role("section_heading_level_3", 0.85, ["Heading 4 style"], stripped)

    if re.match(r"^chapter\s+\d+\b", lowered):
        return _role("chapter_heading", 0.75, ["English chapter pattern"], stripped)
    if re.match(r"^第\s*[一二三四五六七八九十百0-9]+\s*章\b", stripped):
        return _role("chapter_heading", 0.9, ["Chinese chapter pattern"], stripped)
    if re.match(r"^[一二三四五六七八九十]+、\S+", stripped):
        return _role("chapter_heading", 0.75, ["Chinese enumerated chapter-like heading"], stripped)
    if re.match(r"^\d+\.\d+\.\d+\s+\S+", stripped):
        return _role("section_heading_level_2", 0.85, ["decimal subsection pattern"], stripped)
    if re.match(r"^\d+\.\d+\s+\S+", stripped):
        return _role("section_heading_level_1", 0.85, ["decimal section pattern"], stripped)
    if re.match(r"^(\(\d+\)|（\d+）|\([一二三四五六七八九十]+\)|（[一二三四五六七八九十]+）)\s*\S+", stripped):
        return _role("section_heading_level_3", 0.7, ["clause-like heading pattern"], stripped)

    if lowered in {"abstract", "摘要"}:
        return _role("abstract_heading", 0.8, ["abstract heading text"], stripped)
    if lowered.startswith(("keywords", "key words")) or stripped.startswith("关键词"):
        return _role("keywords", 0.8, ["keywords text"], stripped)

    return _role("body", 0.55, ["default body fallback"], stripped)


def _role(role: str, confidence: float, reasons: list[str], text: str) -> ParagraphRole:
    return ParagraphRole(
        role=role,
        role_confidence=confidence,
        role_reasons=tuple(reasons),
        text_preview=make_preview(text),
        text_length=len(text),
    )


def _is_caption(lowered: str, text: str) -> bool:
    return bool(
        lowered.startswith(("figure", "fig.", "table"))
        or re.match(r"^(图|表)\s*\d+(?:[-.]\d+)?", text)
    )


def _is_reference_item(text: str) -> bool:
    return bool(re.match(r"^\s*(\[\d+\]|\d+(?!\.)[.)、])\s*\S+", text))


def _is_reference_heading(lowered: str, text: str) -> bool:
    return lowered in {"references", "reference"} or text.strip() == "参考文献"
