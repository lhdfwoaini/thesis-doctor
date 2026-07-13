from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from thesis_doctor.docx_reader import make_preview


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
REL_NS = {"rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


@dataclass(frozen=True)
class HeaderFooterSnapshot:
    section_count: int = 0
    has_even_and_odd_headers: bool = False
    header_reference_count: int = 0
    footer_reference_count: int = 0
    header_previews: tuple[str, ...] = ()
    footer_previews: tuple[str, ...] = ()
    page_number_field_found: bool = False
    page_number_format: str | None = None
    page_number_start: int | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def to_summary(self) -> dict[str, object]:
        return {
            "section_count": self.section_count,
            "has_even_and_odd_headers": self.has_even_and_odd_headers,
            "header_reference_count": self.header_reference_count,
            "footer_reference_count": self.footer_reference_count,
            "header_previews": list(self.header_previews),
            "footer_previews": list(self.footer_previews),
            "page_number_field_found": self.page_number_field_found,
            "page_number_format": self.page_number_format,
            "page_number_start": self.page_number_start,
            "header_footer_parse_warnings": list(self.warnings),
        }


def read_header_footer_snapshot(path: Path) -> HeaderFooterSnapshot:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path) as docx:
            document_xml = _read_xml(docx, "word/document.xml", warnings)
            settings_xml = _read_xml(docx, "word/settings.xml", warnings)
            rels_xml = _read_xml(docx, "word/_rels/document.xml.rels", warnings)
            rel_targets = _relationship_targets(rels_xml)
            names = set(docx.namelist())
            header_paths = _referenced_part_paths(document_xml, "headerReference", rel_targets)
            footer_paths = _referenced_part_paths(document_xml, "footerReference", rel_targets)
            if not header_paths:
                header_paths = sorted(name for name in names if name.startswith("word/header") and name.endswith(".xml"))
            if not footer_paths:
                footer_paths = sorted(name for name in names if name.startswith("word/footer") and name.endswith(".xml"))
            header_previews = tuple(_part_preview(docx, name, warnings) for name in header_paths)
            footer_previews = tuple(_part_preview(docx, name, warnings) for name in footer_paths)
    except zipfile.BadZipFile:
        return HeaderFooterSnapshot(warnings=("not a valid docx zip",))

    page_format, page_start = _page_number_type(document_xml)
    all_previews = " ".join(header_previews + footer_previews)
    page_field_found = " PAGE " in f" {all_previews.upper()} "
    return HeaderFooterSnapshot(
        section_count=len(document_xml.findall(".//w:sectPr", WORD_NS)) if document_xml is not None else 0,
        has_even_and_odd_headers=_has_even_and_odd_headers(settings_xml),
        header_reference_count=_reference_count(document_xml, "headerReference"),
        footer_reference_count=_reference_count(document_xml, "footerReference"),
        header_previews=tuple(preview for preview in header_previews if preview),
        footer_previews=tuple(preview for preview in footer_previews if preview),
        page_number_field_found=page_field_found,
        page_number_format=page_format,
        page_number_start=page_start,
        warnings=tuple(warnings),
    )


def _read_xml(docx: zipfile.ZipFile, name: str, warnings: list[str]) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(docx.read(name))
    except KeyError:
        warnings.append(f"{name} not found")
        return None
    except ElementTree.ParseError:
        warnings.append(f"{name} parse failed")
        return None


def _relationship_targets(rels_xml: ElementTree.Element | None) -> dict[str, str]:
    if rels_xml is None:
        return {}
    targets: dict[str, str] = {}
    for rel in rels_xml.findall("rel:Relationship", REL_NS):
        rel_id = rel.attrib.get("Id")
        target = rel.attrib.get("Target")
        if not rel_id or not target:
            continue
        if not target.startswith("word/"):
            target = "word/" + target.lstrip("/")
        targets[rel_id] = target
    return targets


def _referenced_part_paths(
    document_xml: ElementTree.Element | None,
    local_name: str,
    rel_targets: dict[str, str],
) -> list[str]:
    if document_xml is None:
        return []
    paths: list[str] = []
    for element in document_xml.findall(f".//w:{local_name}", WORD_NS):
        rel_id = element.attrib.get(f"{R_NS}id")
        if rel_id and rel_id in rel_targets:
            paths.append(rel_targets[rel_id])
    return sorted(set(paths))


def _part_preview(docx: zipfile.ZipFile, name: str, warnings: list[str]) -> str:
    try:
        root = ElementTree.fromstring(docx.read(name))
    except KeyError:
        warnings.append(f"{name} not found")
        return ""
    except ElementTree.ParseError:
        warnings.append(f"{name} parse failed")
        return ""
    text = "".join(node.text or "" for node in root.findall(".//w:t", WORD_NS))
    field_text = " ".join(node.text or "" for node in root.findall(".//w:instrText", WORD_NS))
    combined = " ".join(part for part in (text, field_text) if part)
    return make_preview(combined, max_chars=80)


def _has_even_and_odd_headers(settings_xml: ElementTree.Element | None) -> bool:
    if settings_xml is None:
        return False
    return settings_xml.find(".//w:evenAndOddHeaders", WORD_NS) is not None


def _reference_count(document_xml: ElementTree.Element | None, local_name: str) -> int:
    if document_xml is None:
        return 0
    return len(document_xml.findall(f".//w:{local_name}", WORD_NS))


def _page_number_type(document_xml: ElementTree.Element | None) -> tuple[str | None, int | None]:
    if document_xml is None:
        return None, None
    pg_num = document_xml.find(".//w:pgNumType", WORD_NS)
    if pg_num is None:
        return None, None
    fmt = pg_num.attrib.get(f"{W_NS}fmt")
    start_raw = pg_num.attrib.get(f"{W_NS}start")
    try:
        start = int(start_raw) if start_raw is not None else None
    except ValueError:
        start = None
    return fmt, start
