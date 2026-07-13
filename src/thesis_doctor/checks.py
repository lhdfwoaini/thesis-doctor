from __future__ import annotations

import re
from dataclasses import dataclass


CN_NUMBERS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


@dataclass(frozen=True)
class HeadingNumber:
    raw: str
    parts: tuple[int, ...]
    level: int
    scheme: str


@dataclass(frozen=True)
class CaptionNumber:
    raw: str
    parts: tuple[int, ...]
    family: str


def parse_heading_number(text: str) -> HeadingNumber | None:
    stripped = text.strip()
    chapter = re.match(r"^第\s*([0-9一二三四五六七八九十]+)\s*章", stripped)
    if chapter:
        raw = chapter.group(1)
        number = _parse_cn_or_int(raw)
        if number is not None:
            return HeadingNumber(raw=f"第{raw}章", parts=(number,), level=1, scheme="chapter_cn")

    decimal = re.match(r"^(\d+(?:\.\d+){0,2})(?:\s+|[、.．])", stripped)
    if decimal:
        raw = decimal.group(1)
        parts = tuple(int(part) for part in raw.split("."))
        return HeadingNumber(raw=raw, parts=parts, level=len(parts), scheme="decimal")

    known = {
        "摘要",
        "Abstract",
        "关键词",
        "关键字",
        "Keywords",
        "Key words",
        "Key Words",
        "参考文献",
        "References",
    }
    if stripped in known:
        return HeadingNumber(raw=stripped, parts=(), level=1, scheme="known_heading")
    return None


def parse_figure_caption_number(text: str) -> CaptionNumber | None:
    return _parse_caption_number(
        text,
        family="figure",
        patterns=[
            r"^图\s*([0-9]+(?:[-.][0-9]+)?)\b",
            r"^Fig\.\s*([0-9]+(?:[-.][0-9]+)?)\b",
            r"^Figure\s+([0-9]+(?:[-.][0-9]+)?)\b",
        ],
    )


def parse_table_caption_number(text: str) -> CaptionNumber | None:
    return _parse_caption_number(
        text,
        family="table",
        patterns=[
            r"^表\s*([0-9]+(?:[-.][0-9]+)?)\b",
            r"^Table\s+([0-9]+(?:[-.][0-9]+)?)\b",
        ],
    )


def is_abstract_marker(text: str) -> bool:
    stripped = text.strip()
    compact = _compact_marker(stripped)
    return compact.startswith(("摘要", "鎽樿")) or bool(re.match(r"^abstract\b", stripped, re.IGNORECASE))


def is_keywords_marker(text: str) -> bool:
    stripped = text.strip()
    compact = _compact_marker(stripped)
    return compact.startswith(("关键词", "关键字", "鍏抽敭璇", "鍏抽敭瀛")) or bool(
        re.match(r"^(keywords|key\s*words)\b", stripped, re.IGNORECASE)
    )


def _compact_marker(text: str) -> str:
    return re.sub(r"\s+", "", text).strip()


def _parse_caption_number(text: str, family: str, patterns: list[str]) -> CaptionNumber | None:
    stripped = text.strip()
    for pattern in patterns:
        match = re.match(pattern, stripped, re.IGNORECASE)
        if match:
            raw = match.group(1)
            parts = tuple(int(part) for part in re.split(r"[-.]", raw))
            return CaptionNumber(raw=raw, parts=parts, family=family)
    return None


def _parse_cn_or_int(raw: str) -> int | None:
    if raw.isdigit():
        return int(raw)
    if raw in CN_NUMBERS:
        return CN_NUMBERS[raw]
    if raw.startswith("十") and len(raw) == 2 and raw[1] in CN_NUMBERS:
        return 10 + CN_NUMBERS[raw[1]]
    if raw.endswith("十") and len(raw) == 2 and raw[0] in CN_NUMBERS:
        return CN_NUMBERS[raw[0]] * 10
    if len(raw) == 3 and raw[1] == "十" and raw[0] in CN_NUMBERS and raw[2] in CN_NUMBERS:
        return CN_NUMBERS[raw[0]] * 10 + CN_NUMBERS[raw[2]]
    return None
