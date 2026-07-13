from __future__ import annotations

import re
from dataclasses import dataclass

from thesis_doctor.models import ParagraphInfo


REFERENCE_END_HEADINGS = {
    "致谢",
    "附录",
    "Appendix",
    "APPENDIX",
}


@dataclass(frozen=True)
class ReferenceItem:
    number: int
    paragraph_index: int
    evidence: str


@dataclass(frozen=True)
class CitationOccurrence:
    number: int
    paragraph_index: int
    evidence: str


@dataclass(frozen=True)
class ReferenceAnalysis:
    reference_start_index: int | None
    reference_items: list[ReferenceItem]
    citation_occurrences: list[CitationOccurrence]

    @property
    def reference_numbers(self) -> set[int]:
        return {item.number for item in self.reference_items}

    @property
    def citation_numbers(self) -> set[int]:
        return {item.number for item in self.citation_occurrences}


def analyze_references(paragraphs: list[ParagraphInfo]) -> ReferenceAnalysis:
    reference_start = _find_reference_start(paragraphs)
    reference_end = _find_reference_end(paragraphs, reference_start)
    reference_items = _extract_reference_items(paragraphs, reference_start, reference_end)
    citation_occurrences = _extract_body_citations(paragraphs, reference_start)
    return ReferenceAnalysis(reference_start, reference_items, citation_occurrences)


def parse_reference_item_number(text: str) -> int | None:
    match = re.match(
        r"^\s*(?:\[(\d+)\]|［(\d+)］|【(\d+)】|（(\d+)）|\((\d+)\)|(\d+)[.、）)])",
        text,
    )
    if not match:
        return None
    for group in match.groups():
        if group:
            return int(group)
    return None


def parse_citation_numbers(text: str) -> list[int]:
    numbers: list[int] = []
    for match in re.finditer(r"[\[［【]([0-9,\s，、;；\-–—]+)[\]］】]", text):
        numbers.extend(_parse_citation_inner(match.group(1)))
    return numbers


def _parse_citation_inner(inner: str) -> list[int]:
    normalized = (
        inner.replace("，", ",")
        .replace("、", ",")
        .replace("；", ",")
        .replace(";", ",")
        .replace("–", "-")
        .replace("—", "-")
    )
    numbers: list[int] = []
    for part in normalized.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            left, right = token.split("-", 1)
            if left.strip().isdigit() and right.strip().isdigit():
                start = int(left.strip())
                end = int(right.strip())
                if start <= end and end - start <= 100:
                    numbers.extend(range(start, end + 1))
                continue
        if token.isdigit():
            numbers.append(int(token))
    return numbers


def _find_reference_start(paragraphs: list[ParagraphInfo]) -> int | None:
    for offset, paragraph in enumerate(paragraphs):
        if paragraph.is_reference_heading_candidate:
            return offset
    return None


def _find_reference_end(paragraphs: list[ParagraphInfo], reference_start: int | None) -> int | None:
    if reference_start is None:
        return None
    for offset in range(reference_start + 1, len(paragraphs)):
        text = paragraphs[offset].text_for_checks.strip()
        if text in REFERENCE_END_HEADINGS:
            return offset
    return len(paragraphs)


def _extract_reference_items(
    paragraphs: list[ParagraphInfo],
    reference_start: int | None,
    reference_end: int | None,
) -> list[ReferenceItem]:
    if reference_start is None or reference_end is None:
        return []

    items: list[ReferenceItem] = []
    for paragraph in paragraphs[reference_start + 1 : reference_end]:
        number = parse_reference_item_number(paragraph.text_for_checks)
        if number is not None:
            items.append(ReferenceItem(number, paragraph.index, paragraph.text_preview))
    return items


def _extract_body_citations(
    paragraphs: list[ParagraphInfo],
    reference_start: int | None,
) -> list[CitationOccurrence]:
    body = paragraphs if reference_start is None else paragraphs[:reference_start]
    occurrences: list[CitationOccurrence] = []
    for paragraph in body:
        for number in parse_citation_numbers(paragraph.text_for_checks):
            occurrences.append(CitationOccurrence(number, paragraph.index, paragraph.text_preview))
    return occurrences
