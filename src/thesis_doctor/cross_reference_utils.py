from __future__ import annotations

import re
from dataclasses import dataclass

from thesis_doctor.models import ParagraphInfo


@dataclass(frozen=True)
class CrossReferenceOccurrence:
    number: str
    paragraph_index: int
    evidence: str


@dataclass(frozen=True)
class CrossReferenceAnalysis:
    figure_captions: set[str]
    table_captions: set[str]
    figure_references: list[CrossReferenceOccurrence]
    table_references: list[CrossReferenceOccurrence]


def analyze_cross_references(paragraphs: list[ParagraphInfo]) -> CrossReferenceAnalysis:
    figure_captions = {
        number
        for paragraph in paragraphs
        if paragraph.is_figure_caption_candidate
        for number in _parse_figure_numbers(paragraph.text_for_checks)
    }
    table_captions = {
        number
        for paragraph in paragraphs
        if paragraph.is_table_caption_candidate
        for number in _parse_table_numbers(paragraph.text_for_checks)
    }

    figure_references: list[CrossReferenceOccurrence] = []
    table_references: list[CrossReferenceOccurrence] = []
    for paragraph in paragraphs:
        if not paragraph.is_figure_caption_candidate:
            figure_references.extend(
                CrossReferenceOccurrence(number, paragraph.index, paragraph.text_preview)
                for number in _parse_figure_numbers(paragraph.text_for_checks)
            )
        if not paragraph.is_table_caption_candidate:
            table_references.extend(
                CrossReferenceOccurrence(number, paragraph.index, paragraph.text_preview)
                for number in _parse_table_numbers(paragraph.text_for_checks)
            )

    return CrossReferenceAnalysis(
        figure_captions=figure_captions,
        table_captions=table_captions,
        figure_references=figure_references,
        table_references=table_references,
    )


def _parse_figure_numbers(text: str) -> list[str]:
    return _unique_matches(
        r"(?:图|Fig\.?|Figure)\s*([0-9]+(?:[-.][0-9]+)?)",
        text,
    )


def _parse_table_numbers(text: str) -> list[str]:
    return _unique_matches(
        r"(?:表|Table)\s*([0-9]+(?:[-.][0-9]+)?)",
        text,
    )


def _unique_matches(pattern: str, text: str) -> list[str]:
    seen: set[str] = set()
    values: list[str] = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        value = match.group(1).replace(".", "-")
        if value not in seen:
            seen.add(value)
            values.append(value)
    return values
