from __future__ import annotations


TWIPS_PER_INCH = 1440
MM_PER_INCH = 25.4
TWIPS_PER_MM = TWIPS_PER_INCH / MM_PER_INCH

CHINESE_FONT_SIZE_PT = {
    "二号": 22.0,
    "小二": 18.0,
    "三号": 16.0,
    "小三": 15.0,
    "四号": 14.0,
    "小四": 12.0,
    "五号": 10.5,
    "灏忓洓": 12.0,
    "浜斿彿": 10.5,
}


def twips_to_mm(value: int | float) -> float:
    return float(value) / TWIPS_PER_MM


def mm_to_twips(value: int | float) -> int:
    return int(round(float(value) * TWIPS_PER_MM))


def half_points_to_pt(value: int | float) -> float:
    return float(value) / 2


def pt_to_half_points(value: int | float) -> int:
    return int(round(float(value) * 2))


def chinese_font_size_to_pt(name: str) -> float | None:
    return CHINESE_FONT_SIZE_PT.get(name.strip())
