from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from thesis_doctor.docx_reader import make_preview


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class BorderSide:
    val: str | None = None
    size: str | None = None
    color: str | None = None

    def is_explicit_line(self) -> bool:
        return self.val not in {None, "", "nil", "none"}

    def to_summary(self) -> dict[str, str | None]:
        return {"val": self.val, "size": self.size, "color": self.color}


@dataclass(frozen=True)
class TableBorderSnapshot:
    table_index: int
    top: BorderSide = field(default_factory=BorderSide)
    bottom: BorderSide = field(default_factory=BorderSide)
    left: BorderSide = field(default_factory=BorderSide)
    right: BorderSide = field(default_factory=BorderSide)
    inside_h: BorderSide = field(default_factory=BorderSide)
    inside_v: BorderSide = field(default_factory=BorderSide)
    borders_declared: bool = False

    def has_explicit_left_right_border(self) -> bool:
        return self.left.is_explicit_line() or self.right.is_explicit_line()

    def left_right_unknown(self) -> bool:
        return not self.borders_declared or (self.left.val is None and self.right.val is None)

    def to_summary(self) -> dict[str, object]:
        return {
            "table_index": self.table_index,
            "top": self.top.to_summary(),
            "bottom": self.bottom.to_summary(),
            "left": self.left.to_summary(),
            "right": self.right.to_summary(),
            "insideH": self.inside_h.to_summary(),
            "insideV": self.inside_v.to_summary(),
            "borders_declared": self.borders_declared,
        }


@dataclass(frozen=True)
class LayoutBlock:
    block_index: int
    block_type: str
    paragraph_index: int | None = None
    table_index: int | None = None
    text_preview: str = ""
    has_drawing_or_picture: bool = False
    is_figure_caption_candidate: bool = False
    is_table_caption_candidate: bool = False

    def to_summary(self) -> dict[str, object]:
        return {
            "block_index": self.block_index,
            "block_type": self.block_type,
            "paragraph_index": self.paragraph_index,
            "table_index": self.table_index,
            "text_preview": self.text_preview,
            "has_drawing_or_picture": self.has_drawing_or_picture,
            "is_figure_caption_candidate": self.is_figure_caption_candidate,
            "is_table_caption_candidate": self.is_table_caption_candidate,
        }


@dataclass(frozen=True)
class LayoutSnapshot:
    blocks: tuple[LayoutBlock, ...] = ()
    table_borders: tuple[TableBorderSnapshot, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_summary(self) -> dict[str, object]:
        return {
            "block_count": len(self.blocks),
            "table_border_count": len(self.table_borders),
            "drawing_or_picture_block_count": sum(1 for block in self.blocks if block.has_drawing_or_picture),
            "blocks": [block.to_summary() for block in self.blocks[:40]],
            "table_borders": [border.to_summary() for border in self.table_borders[:20]],
            "layout_parse_warnings": list(self.warnings),
        }


def inspect_layout(path: Path) -> LayoutSnapshot:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path) as docx:
            root = ElementTree.fromstring(docx.read("word/document.xml"))
    except KeyError:
        return LayoutSnapshot(warnings=("word/document.xml not found",))
    except (zipfile.BadZipFile, ElementTree.ParseError) as exc:
        return LayoutSnapshot(warnings=(f"layout inspection failed: {exc}",))

    body = root.find("w:body", WORD_NS)
    if body is None:
        return LayoutSnapshot(warnings=("word/document.xml body not found",))

    blocks: list[LayoutBlock] = []
    table_borders: list[TableBorderSnapshot] = []
    paragraph_index = 0
    table_index = 0
    for child in list(body):
        if child.tag == f"{W_NS}p":
            paragraph_index += 1
            text = _paragraph_text(child)
            blocks.append(
                LayoutBlock(
                    block_index=len(blocks) + 1,
                    block_type="paragraph",
                    paragraph_index=paragraph_index,
                    text_preview=make_preview(text.strip()),
                    has_drawing_or_picture=_has_drawing_or_picture(child),
                    is_figure_caption_candidate=_is_figure_caption(text.strip()),
                    is_table_caption_candidate=_is_table_caption(text.strip()),
                )
            )
        elif child.tag == f"{W_NS}tbl":
            table_index += 1
            blocks.append(LayoutBlock(block_index=len(blocks) + 1, block_type="table", table_index=table_index))
            table_borders.append(_table_border_snapshot(child, table_index))
    return LayoutSnapshot(blocks=tuple(blocks), table_borders=tuple(table_borders), warnings=tuple(warnings))


def _paragraph_text(paragraph: ElementTree.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(".//w:t", WORD_NS))


def _has_drawing_or_picture(paragraph: ElementTree.Element) -> bool:
    return paragraph.find(".//w:drawing", WORD_NS) is not None or paragraph.find(".//w:pict", WORD_NS) is not None


def _is_figure_caption(text: str) -> bool:
    return bool(re.match(r"^(Figure|Fig\.|图|鍥)\s*\d+(?:[-.]\d+)?\b", text, re.IGNORECASE))


def _is_table_caption(text: str) -> bool:
    return bool(re.match(r"^(Table|表|琛)\s*\d+(?:[-.]\d+)?\b", text, re.IGNORECASE))


def _table_border_snapshot(table: ElementTree.Element, table_index: int) -> TableBorderSnapshot:
    borders = table.find("w:tblPr/w:tblBorders", WORD_NS)
    if borders is None:
        return TableBorderSnapshot(table_index=table_index, borders_declared=False)
    return TableBorderSnapshot(
        table_index=table_index,
        top=_border_side(borders, "top"),
        bottom=_border_side(borders, "bottom"),
        left=_border_side(borders, "left"),
        right=_border_side(borders, "right"),
        inside_h=_border_side(borders, "insideH"),
        inside_v=_border_side(borders, "insideV"),
        borders_declared=True,
    )


def _border_side(borders: ElementTree.Element, name: str) -> BorderSide:
    side = borders.find(f"w:{name}", WORD_NS)
    if side is None:
        return BorderSide()
    return BorderSide(
        val=side.attrib.get(f"{W_NS}val"),
        size=side.attrib.get(f"{W_NS}sz"),
        color=side.attrib.get(f"{W_NS}color"),
    )
