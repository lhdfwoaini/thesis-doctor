from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal


Severity = Literal["error", "warning", "info"]


@dataclass(frozen=True)
class DocumentSummary:
    input_file: str
    file_size_bytes: int
    status: str
    source_modified: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class ParagraphInfo:
    index: int
    text_preview: str
    text_length: int
    style_id: str | None = None
    style_name: str | None = None
    is_empty: bool = False
    is_heading_candidate: bool = False
    is_figure_caption_candidate: bool = False
    is_table_caption_candidate: bool = False
    is_reference_heading_candidate: bool = False
    text_for_checks: str = ""

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data.pop("text_for_checks", None)
        return data


@dataclass
class DocumentSnapshot:
    file_name: str
    file_size_bytes: int
    paragraph_count: int
    table_count: int
    heading_candidate_count: int
    figure_caption_candidate_count: int
    table_caption_candidate_count: int
    reference_section_found: bool
    parse_warnings: list[str]
    paragraphs: list[ParagraphInfo]
    source_modified: bool = False
    analysis_stats: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data.pop("paragraphs")
        stats = data.pop("analysis_stats", {})
        data.update(stats)
        return data


@dataclass(frozen=True)
class Issue:
    id: str
    severity: Severity
    category: str
    location: str
    message: str
    suggestion: str
    snippet: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, str]:
        data = asdict(self)
        data["code"] = self.id
        return data
