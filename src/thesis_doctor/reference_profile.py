from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class FormatRule:
    code: str
    category: str
    target: str
    expected: Any
    confidence: float = 0.8
    source: str = "unknown"
    source_preview: str = ""
    source_type: str = "unknown"
    source_paragraph_index: int | None = None
    checkability: str = "unsupported"
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StyleObservation:
    target: str
    property_name: str
    value: str
    source: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ReferenceProfile:
    source_file: str
    source_type: str
    reference_kind: str | None = None
    reference_kind_confidence: float = 0.0
    reference_kind_reasons: list[str] = field(default_factory=list)
    detected_institution: str | None = None
    detected_doc_type: str | None = None
    rules: list[FormatRule] = field(default_factory=list)
    style_observations: list[StyleObservation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "source_file": self.source_file,
            "source_type": self.source_type,
            "reference_kind": self.reference_kind or self.source_type,
            "reference_kind_confidence": self.reference_kind_confidence,
            "reference_kind_reasons": list(self.reference_kind_reasons),
            "detected_institution": self.detected_institution,
            "detected_doc_type": self.detected_doc_type,
            "rules": [rule.to_dict() for rule in self.rules],
            "style_observations": [item.to_dict() for item in self.style_observations],
            "warnings": list(self.warnings),
        }
