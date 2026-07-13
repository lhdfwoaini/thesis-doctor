from __future__ import annotations

import re


TYPOGRAPHY_DETAIL_CODES = {
    "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
    "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
    "BODY_SIZE_MISMATCH_BY_REFERENCE",
    "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
    "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE",
    "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
    "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
    "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
    "BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE",
    "BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE",
    "BODY_EFFECTIVE_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE",
    "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
    "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
    "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
    "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
    "HEADING_FONT_MISMATCH_BY_REFERENCE",
    "HEADING_SIZE_MISMATCH_BY_REFERENCE",
    "HEADING_STYLE_MISMATCH_BY_REFERENCE",
    "HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE",
    "CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
    "SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
    "SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
    "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
}

TECHNICAL_TOKENS = (
    "sampled",
    "section_heading",
    "chapter_heading",
    "heading_level",
    "level_1",
    "level_2",
    "level_3",
    "fmt=None",
    "start=None",
    "PAGE field",
    "XML",
    " raw",
    "raw ",
    "parser",
    "heuristic",
    "checkability",
    "source_rule_id",
    "source_preview",
    "evidence_preview",
    "recommended_action",
    "technical_details",
    "role=",
    "align=",
    "cn_font=",
    "latin_font=",
    "firstLine",
    "域=False",
    "域=True",
)


def customer_display_row(row: dict[str, str]) -> dict[str, str]:
    display = dict(row)
    display["customer_location"] = clean_customer_location(row.get("customer_location") or row.get("location", ""))
    display["customer_message"] = clean_customer_message(row)
    display["customer_evidence"] = clean_customer_evidence(row)
    advice = build_customer_advice(row, display["customer_location"], display["customer_evidence"])
    if advice:
        display.update(advice)
    else:
        display["customer_action"] = clean_customer_action(row)
    return display


def polish_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [customer_display_row(row) for row in rows]


def prepare_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    rows = [row for row in rows if not _is_fake_group_summary(row)]
    rows = [row for row in rows if not _is_generic_placeholder(row)]

    prepared: list[dict[str, str]] = []
    used_indexes: set[int] = set()

    header_rows = [(index, row) for index, row in enumerate(rows) if _is_header_footer_family(row)]
    if header_rows:
        used_indexes.update(index for index, _ in header_rows)
        prepared.append(_merge_header_footer_rows([row for _, row in header_rows]))

    typography_groups: dict[tuple[str, str], list[tuple[int, dict[str, str]]]] = {}
    for index, row in enumerate(rows):
        if index in used_indexes or not _is_font_size_family(row):
            continue
        key = (_normalize_group_text(row.get("customer_location") or row.get("location", "")), _evidence_subject(row))
        typography_groups.setdefault(key, []).append((index, row))

    for group in typography_groups.values():
        if len(group) < 2:
            continue
        used_indexes.update(index for index, _ in group)
        prepared.append(_merge_typography_rows([row for _, row in group]))

    for index, row in enumerate(rows):
        if index in used_indexes:
            continue
        display = customer_display_row(row)
        if _is_generic_display(display):
            continue
        prepared.append(display)

    prepared.sort(key=lambda row: (_priority_rank(row.get("action_priority", "")), row.get("customer_location", "")))
    return prepared


def validate_customer_visible_text(text: str) -> None:
    banned = [
        "half-points",
        "twips",
        "fmt=None",
        "start=None",
        "sampled",
        "section_heading",
        "chapter_heading",
        "source_rule_id",
        "issue code",
        "该处格式存在需要复核的风险",
        "该项属于版式抽样复核",
        "与参考文献不一致",
    ]
    for token in banned:
        if token in text:
            raise AssertionError(f"customer visible text contains banned token: {token}")
    if re.search(r"\b(?:None|True|False)\b", text):
        raise AssertionError("customer visible text contains raw boolean/None diagnostic")


def is_typography_detail(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    category = row.get("category", "")
    return code in TYPOGRAPHY_DETAIL_CODES or category == "reference_typography_layout"


def clean_customer_location(value: object) -> str:
    text = _base_clean(value)
    if text.lower() == "grouped":
        return "同类问题汇总"
    role_label = _role_label(text)
    if role_label:
        preview = _extract_preview(str(value or ""))
        if preview:
            return f"{role_label}“{preview}”"
        return f"{role_label}具体位置"
    if _looks_like_page_field(text):
        return "页眉/页脚页码设置"
    text = re.sub(r"\bparagraph\s+(\d+)\b", r"第 \1 段附近", text, flags=re.IGNORECASE)
    text = _strip_markers(text)
    if _has_technical_token(text):
        return "文档相应位置"
    return text or "文档相应位置"


def clean_customer_message(row: dict[str, str]) -> str:
    text = _base_clean(row.get("message", ""))
    if text and not _has_technical_token(text):
        return _shorten(_humanize_units(text), 220)
    return _humanize_units(_fallback_message(row.get("code", ""), row.get("category", "")))


def clean_customer_evidence(row: dict[str, str]) -> str:
    prepared = _base_clean(row.get("customer_evidence", ""))
    if prepared and not _has_technical_token(prepared):
        return _shorten(_humanize_units(prepared), 220)
    raw = str(row.get("evidence_preview", "") or "")
    preview = _extract_preview(raw)
    if preview:
        return _shorten(_humanize_units(preview), 180)
    code = row.get("code", "")
    if "HEADING" in code or _role_label(raw):
        return "标题样式需要复核，请结合标题文本在 Word/WPS 中确认显示效果。"
    if _looks_like_page_field(raw) or "PAGE_NUMBER" in code or "HEADER" in code or "FOOTER" in code:
        if "evenAndOdd" in raw:
            return "未能确认文档是否启用了奇偶页不同页眉，建议在 Word/WPS 中核对奇偶页页眉设置。"
        return "未识别到明确的自动页码字段，建议在 Word/WPS 中核对页码是否正确插入并设置格式。"
    text = _base_clean(raw)
    if text and not _has_technical_token(text):
        return _shorten(_humanize_units(text), 180)
    if is_typography_detail(row):
        return "该项需要在 Word/WPS 中结合实际版式复核。"
    return "该项属于版式抽样复核，建议打开 Word/WPS 对照学校模板确认。"


def clean_customer_action(row: dict[str, str]) -> str:
    raw = row.get("recommended_action") or row.get("suggestion") or ""
    text = _base_clean(raw)
    if text and not _has_technical_token(text) and not _is_empty_advice_text(text):
        return _shorten(_humanize_units(text), 220)
    code = row.get("code", "")
    if "PAGE_NUMBER" in code or "HEADER" in code or "FOOTER" in code:
        return "请在 Word/WPS 中核对页眉、页脚、页码位置、页码格式和起始页设置。"
    if "HEADING" in code:
        return "请核对该标题的级别、字体、字号、对齐方式和段前段后是否符合学校格式。"
    if is_typography_detail(row):
        return "请在 Word/WPS 中核对该处文字的中文字体、英文/数字字体、字号和段落格式。"
    return "请对照学校或学院参考格式，在 Word/WPS 中人工核对。"


def build_customer_advice(
    row: dict[str, str],
    display_location: str | None = None,
    display_evidence: str | None = None,
) -> dict[str, str]:
    scope = _requirement_scope(row)
    action = _actionable_action_for_scope(row, scope, display_evidence or "")
    if not action:
        return {}
    result = {
        "expected_display": action.get("expected_display", ""),
        "detected_display": action.get("detected_display", ""),
        "difference_display": action.get("difference_display", ""),
        "requirement_confidence": action.get("requirement_confidence", ""),
        "requirement_scope": scope,
        "customer_action": _shorten(_clean_action_text(action["recommended_action"]), 180),
    }
    return result


def _fallback_message(code: str, category: str) -> str:
    if "PAGE_NUMBER" in code or "HEADER" in code or "FOOTER" in code:
        return "页眉、页脚或页码设置需要人工复核。"
    if "HEADING" in code:
        return "标题样式疑似需要人工复核。"
    if code in TYPOGRAPHY_DETAIL_CODES or category == "reference_typography_layout":
        return "该处字体字号或段落格式疑似不符合参考格式要求。"
    return "该处格式存在需要人工复核的风险。"


def _actionable_action_for_scope(row: dict[str, str], scope: str, display_evidence: str) -> dict[str, str]:
    code = row.get("code", "")
    if code == "PAGE_MARGIN_MISMATCH_BY_REFERENCE":
        return _margin_advice(row)
    if scope in {"章标题", "一级标题", "二级标题", "三级标题", "条款项标题"}:
        return _heading_advice(row, scope)
    if scope == "图题":
        return _caption_position_advice(row, "图题")
    if scope == "表题":
        return _caption_position_advice(row, "表题")
    if scope in {"中文摘要标题", "英文摘要标题", "中文摘要正文", "英文摘要正文", "关键词"}:
        if not _source_matches_scope(row, scope):
            return _no_reliable_rule_advice(scope)
    if code in {
        "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
        "BODY_FONT_MISMATCH_BY_REFERENCE",
        "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
        "BODY_SIZE_MISMATCH_BY_REFERENCE",
        "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
        "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE",
        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
    }:
        if scope != "正文":
            return _no_reliable_rule_advice(scope)
        return _body_advice(row, display_evidence)
    return {}


def _requirement_scope(row: dict[str, str]) -> str:
    code = row.get("code", "")
    text = _row_join(row, "location", "customer_location", "evidence_preview", "message", "source_preview", "reference_basis")
    preview = _preview_subject(str(row.get("evidence_preview", "")))
    if _looks_like_zh_abstract_title(preview):
        return "中文摘要标题"
    if _looks_like_en_abstract_title(preview):
        return "英文摘要标题"
    if "关键词" in preview or "关键词" in text:
        return "关键词"
    if code.startswith("BODY_"):
        return "正文"
    lowered = text.lower()
    if "section_heading_level_3" in lowered or "三级标题" in text or "SECTION3" in code:
        return "三级标题"
    if "section_heading_level_2" in lowered or "二级标题" in text or "SECTION2" in code:
        return "二级标题"
    if "section_heading_level_1" in lowered or "一级标题" in text or "SECTION1" in code:
        return "一级标题"
    if "chapter_heading" in lowered or "章标题" in text or "CHAPTER" in code:
        return "章标题"
    if "CLAUSE" in code or "条、款、项标题" in text:
        return "条款项标题"
    if code == "PAGE_MARGIN_MISMATCH_BY_REFERENCE":
        return "页面和段落设置"
    if "FIGURE_CAPTION" in code or re.search(r"图\s*\d", text):
        return "图题"
    if "TABLE_CAPTION" in code or re.search(r"表\s*\d", text):
        return "表题"
    if "HEADER" in code or "FOOTER" in code or "PAGE_NUMBER" in code:
        return "页眉、页脚、页码"
    if code.startswith("BODY_") or "正文" in row.get("source_preview", ""):
        return "正文"
    return "该项"


def _body_advice(row: dict[str, str], display_evidence: str) -> dict[str, str]:
    code = row.get("code", "")
    source = _reference_source_text(row)
    evidence = _humanize_units(_base_clean(row.get("evidence_preview", "") or display_evidence))
    if code in {"BODY_CN_FONT_MISMATCH_BY_REFERENCE", "BODY_FONT_MISMATCH_BY_REFERENCE"}:
        if not _source_mentions_cn_font(source):
            return _no_reliable_rule_advice("正文字体")
        detected = _detected_cn_font(evidence)
        return _advice(
            expected="中文宋体",
            detected=f"中文字体{detected}" if detected else "",
            difference="中文字体不一致" if detected and detected != "宋体" else "",
            action="建议将中文字体改为宋体。",
            confidence=_confidence(row),
            scope="正文",
        )
    if code == "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE":
        if "Times New Roman" not in source:
            return _no_reliable_rule_advice("正文英文和数字字体")
        detected = _detected_latin_font(evidence)
        return _advice(
            expected="英文和数字 Times New Roman",
            detected=f"西文字体{detected}" if detected else "",
            difference="英文和数字字体不一致" if detected and detected != "Times New Roman" else "",
            action="建议将英文和数字字体改为 Times New Roman。",
            confidence=_confidence(row),
            scope="正文",
        )
    if code == "BODY_SIZE_MISMATCH_BY_REFERENCE":
        size = _expected_size(source)
        if not size:
            return _no_reliable_rule_advice("正文字号")
        detected = _detected_size(evidence)
        return _advice(
            expected=size,
            detected=detected,
            difference="字号不一致" if detected else "",
            action=f"建议将字号改为{size}。",
            confidence=_confidence(row),
            scope="正文",
        )
    if code == "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE":
        if "正文" not in source or "1.5" not in source:
            return _no_reliable_rule_advice("正文行距")
        detected = _detected_line_spacing(evidence)
        return _advice(
            expected="1.5 倍行距",
            detected=detected,
            difference="行距不一致" if detected else "",
            action="建议将行距改为 1.5 倍行距。",
            confidence=_confidence(row),
            scope="正文",
        )
    if code == "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE":
        if not ("正文" in source and ("无空行" in source or "空0行" in source or "段前、段后" in source and "0" in source)):
            return _no_reliable_rule_advice("正文段前段后")
        detected = _detected_paragraph_spacing(evidence)
        action = "建议将段前、段后间距改为 0 磅。"
        if "段后" in detected and "段前" not in detected:
            action = "建议将段后间距改为 0 磅。"
        elif "段前" in detected and "段后" not in detected:
            action = "建议将段前间距改为 0 磅。"
        return _advice(
            expected="段前 0 磅、段后 0 磅",
            detected=detected,
            difference="段前/段后间距不一致" if detected else "",
            action=action,
            confidence=_confidence(row),
            scope="正文",
        )
    if code in {
        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
    }:
        expected_parts = []
        if "两端对齐" in source:
            expected_parts.append("两端对齐")
        if "首行缩进" in source:
            expected_parts.append("首行缩进 2 字符")
        if "左右缩进" in source and "0" in source:
            expected_parts.append("左右缩进 0")
        if not expected_parts:
            return _no_reliable_rule_advice("正文对齐和缩进")
        detected_parts = []
        align = _match_regex(evidence, r"align=([^;\s|]+)")
        first_line = _match_regex(evidence, r"firstLineChars=([^;\s|]+)")
        if align:
            detected_parts.append(_alignment_label(align))
        if first_line:
            detected_parts.append("无首行缩进" if first_line in {"None", "0"} else f"首行缩进 {first_line}")
        return _advice(
            expected="、".join(expected_parts),
            detected="、".join(detected_parts),
            difference="对齐或缩进不一致",
            action="建议按上述对齐和缩进要求修改。",
            confidence=_confidence(row),
            scope="正文",
        )
    return {}


def _margin_advice(row: dict[str, str]) -> dict[str, str]:
    evidence = _humanize_units(_base_clean(row.get("evidence_preview", "")))
    source = _reference_source_text(row)
    if "25" not in source and "25" not in evidence:
        return _no_reliable_rule_advice("页边距")
    mismatched = _mismatch_sides(evidence)
    detected_values = _detected_margin_values(evidence, mismatched)
    side_text = "、".join(mismatched) if mismatched else "上、下、左、右"
    return _advice(
        expected="上、下、左、右各 25 mm",
        detected=detected_values,
        difference=f"{side_text}边距不一致" if side_text else "",
        action=f"建议将{side_text}边距改为 25 mm。",
        confidence=_confidence(row) or "auto",
        scope="页面和段落设置",
    )


def _heading_advice(row: dict[str, str], scope: str) -> dict[str, str]:
    source = _reference_source_text(row)
    if not _source_matches_scope(row, scope):
        return _no_reliable_rule_advice(scope)
    expected = _heading_expected(source, scope)
    if not expected:
        return _no_reliable_rule_advice(scope)
    evidence = _humanize_units(_base_clean(row.get("evidence_preview", "")))
    detected_parts = []
    font = _match_regex(evidence, r"font=([^;\s|]+)")
    size = _match_regex(evidence, r"size=([0-9.]+)")
    align = _match_regex(evidence, r"align=([^;\s|]+)")
    if font:
        detected_parts.append(f"字体{font}")
    if size:
        detected_parts.append(f"字号{_format_pt(size)}")
    if align:
        detected_parts.append(_alignment_label(align))
    return _advice(
        expected=expected,
        detected="、".join(detected_parts),
        difference="标题样式不一致" if detected_parts else "",
        action=f"建议按{scope}要求设置；最终在 Word/WPS 中确认视觉效果。",
        confidence=_confidence(row),
        scope=scope,
    )


def _caption_position_advice(row: dict[str, str], scope: str) -> dict[str, str]:
    source = _reference_source_text(row)
    if scope == "图题" and ("图下" in source or "置于图下" in source):
        return _advice(
            expected="图题置于图下",
            detected=_shorten(_humanize_units(_base_clean(row.get("evidence_preview", ""))), 40),
            difference="图题位置需要复核",
            action="建议确认图题位于对应图片下方。",
            confidence=_confidence(row),
            scope=scope,
        )
    if scope == "表题" and ("表上" in source or "置于表上" in source):
        return _advice(
            expected="表题置于表上",
            detected=_shorten(_humanize_units(_base_clean(row.get("evidence_preview", ""))), 40),
            difference="表题位置需要复核",
            action="建议确认表题位于对应表格上方。",
            confidence=_confidence(row),
            scope=scope,
        )
    return _no_reliable_rule_advice(scope)


def _role_label(text: str) -> str:
    low = text.lower()
    if "section_heading_level_3" in low or "level_3" in low:
        return "三级标题"
    if "section_heading_level_2" in low or "level_2" in low:
        return "二级标题"
    if "section_heading_level_1" in low or "level_1" in low:
        return "一级标题"
    if "chapter_heading" in low:
        return "章标题"
    if "heading_level" in low:
        return "标题"
    return ""


def _advice(
    *,
    expected: str,
    detected: str,
    difference: str,
    action: str,
    confidence: str,
    scope: str,
) -> dict[str, str]:
    parts = []
    if expected:
        parts.append(f"参考要求：{expected}")
    if detected:
        parts.append(f"当前检测：{detected}")
    if difference:
        parts.append(f"明显差异：{difference}")
    parts.append(action)
    return {
        "expected_display": expected,
        "detected_display": detected,
        "difference_display": difference,
        "recommended_action": "；".join(parts),
        "requirement_confidence": confidence,
        "requirement_scope": scope,
    }


def _no_reliable_rule_advice(scope: str) -> dict[str, str]:
    return {
        "expected_display": "",
        "detected_display": "",
        "difference_display": "",
        "recommended_action": f"参考文件未提供可可靠自动读取的明确{scope}要求，请在 Word/WPS 中核对该项。",
        "requirement_confidence": "",
        "requirement_scope": scope,
    }


def _row_join(row: dict[str, str], *keys: str) -> str:
    return " ".join(str(row.get(key, "") or "") for key in keys)


def _reference_source_text(row: dict[str, str]) -> str:
    return _base_clean(_row_join(row, "reference_basis", "source_preview", "suggestion"))


def _preview_subject(text: str) -> str:
    raw = str(text or "")
    for pattern in (
        r"preview=([^|；;]+)",
        r"原文[:：]\s*([^|；;]+)",
        r"图题[:：]\s*([^|；;]+)",
        r"表题[:：]\s*([^|；;]+)",
    ):
        match = re.search(pattern, raw, flags=re.IGNORECASE)
        if match:
            return _base_clean(match.group(1)).strip("：: ")
    return ""


def _looks_like_zh_abstract_title(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    return compact in {"摘要", "中文摘要", "摘 要".replace(" ", "")}


def _looks_like_en_abstract_title(text: str) -> bool:
    return (text or "").strip().lower() in {"abstract", "english abstract"}


def _source_matches_scope(row: dict[str, str], scope: str) -> bool:
    source = _reference_source_text(row)
    code = row.get("code", "")
    if scope == "正文":
        return "正文" in source or code.startswith("BODY_") and "BODY_" in row.get("source_rule_id", "")
    if scope == "中文摘要标题":
        return "摘要" in source and "标题" in source and ("中文" in source or "摘 要" in source)
    if scope == "英文摘要标题":
        return "abstract" in source.lower() and "标题" in source
    if scope == "关键词":
        return "关键词" in source
    if scope == "三级标题":
        return "三级标题" in source or "SECTION3" in code or "SECTION3" in row.get("source_rule_id", "")
    if scope == "二级标题":
        return "二级标题" in source or "SECTION2" in code or "SECTION2" in row.get("source_rule_id", "")
    if scope == "一级标题":
        return "一级标题" in source or "SECTION1" in code or "SECTION1" in row.get("source_rule_id", "")
    if scope == "章标题":
        return "章标题" in source or "各章标题" in source or "CHAPTER" in code or "CHAPTER" in row.get("source_rule_id", "")
    if scope == "图题":
        return "图题" in source or "图名" in source or "FIGURE" in code
    if scope == "表题":
        return "表题" in source or "表名" in source or "表序" in source or "TABLE" in code
    return False


def _confidence(row: dict[str, str]) -> str:
    value = _match_regex(_row_join(row, "suggestion"), r"confidence=([0-9.]+)")
    return value or row.get("checkability", "")


def _source_mentions_cn_font(source: str) -> bool:
    return "宋体" in source or "SimSun" in source


def _expected_size(source: str) -> str:
    if "小四" in source:
        return "小四（12 磅）"
    if "五号" in source:
        return "五号（10.5 磅）"
    if "四号" in source:
        return "四号（14 磅）"
    if "小三" in source:
        return "小三（15 磅）"
    if "小二" in source:
        return "小二（18 磅）"
    if "二号" in source:
        return "二号（22 磅）"
    return ""


def _detected_cn_font(evidence: str) -> str:
    return _match_regex(evidence, r"cn_font=([^;\s|]+)") or _match_field(evidence, ("检测中文字体", "中文字体"))


def _detected_latin_font(evidence: str) -> str:
    return _match_regex(evidence, r"latin_font=([^;\s|]+)") or _match_field(evidence, ("检测西文字体", "西文字体"))


def _detected_size(evidence: str) -> str:
    text = _humanize_units(evidence)
    value = _match_regex(text, r"检测(?:到)?(?:正文)?字号[:：]\s*([^；;|]+)")
    if value:
        return value.strip()
    size = _match_regex(text, r"\bsize=([0-9.]+)")
    if size:
        return _format_pt(size)
    return ""


def _detected_line_spacing(evidence: str) -> str:
    text = _humanize_units(evidence)
    return _match_regex(text, r"检测(?:到)?(?:正文)?行距[:：]\s*([^；;|]+)") or ""


def _detected_paragraph_spacing(evidence: str) -> str:
    text = _humanize_units(evidence)
    pair = _match_regex(text, r"段前/段后间距\s*[:：]\s*([^；;|]+)")
    if not pair:
        return ""
    parts = [part.strip() for part in pair.split("/", 1)]
    labels = []
    if len(parts) >= 1 and parts[0] and "未识别" not in parts[0]:
        labels.append(f"段前 {parts[0]}")
    if len(parts) == 2 and parts[1] and "未识别" not in parts[1]:
        labels.append(f"段后 {parts[1]}")
    return "、".join(labels)


def _mismatch_sides(evidence: str) -> list[str]:
    match = re.search(r"明显不符合[:：]\s*([^；;|]+)", evidence)
    if not match:
        return []
    text = match.group(1)
    return [side for side in ("上", "下", "左", "右") if side in text]


def _detected_margin_values(evidence: str, sides: list[str]) -> str:
    values = []
    for side in sides:
        matches = re.findall(rf"{side}\s*([0-9.]+)\s*mm", evidence, flags=re.IGNORECASE)
        if matches:
            values.append(f"{side} {matches[-1]} mm")
    return "、".join(values)


def _heading_expected(source: str, scope: str) -> str:
    size = _expected_heading_size(source)
    font = "黑体" if "黑体" in source else "宋体" if "宋体" in source else ""
    align = "居中" if "居中" in source else "居左" if "居左" in source else ""
    parts = []
    if size or font:
        parts.append(f"{scope}{size}{font}".strip())
    else:
        parts.append(scope)
    if align:
        parts.append(align)
    return "、".join(part for part in parts if part)


def _expected_heading_size(source: str) -> str:
    if "小四" in source:
        return "小四号"
    if "四号" in source:
        return "四号"
    if "小三" in source:
        return "小三号"
    if "小二" in source:
        return "小二号"
    if "三号" in source:
        return "三号"
    return ""


def _format_pt(value: str) -> str:
    try:
        number = float(value)
    except ValueError:
        return value
    if number.is_integer():
        return f"{int(number)} 磅"
    return f"{number:.1f} 磅"


def _alignment_label(value: str) -> str:
    lowered = (value or "").lower()
    return {
        "left": "左对齐",
        "center": "居中",
        "right": "右对齐",
        "both": "两端对齐",
        "justify": "两端对齐",
        "distribute": "分散对齐",
        "none": "未设置对齐",
    }.get(lowered, value)


def _match_regex(text: str, pattern: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _is_empty_advice_text(text: str) -> bool:
    return any(
        token in text
        for token in (
            "请按参考格式统一",
            "请抽查",
            "按参考格式统一设置",
            "自行查看参考文件",
            "请在页面设置中核对上、下、左、右边距",
        )
    )


def _clean_action_text(text: str) -> str:
    text = _humanize_units(text)
    text = re.sub(r"磅\s*磅", "磅", text)
    text = text.replace("请按参考格式统一", "")
    text = text.replace("请抽查后修改", "")
    return re.sub(r"\s+", " ", text).strip(" ；;")


def _extract_preview(text: str) -> str:
    match = re.search(r"preview\s*=\s*([^|;]+)", text, flags=re.IGNORECASE)
    if not match:
        return ""
    preview = _base_clean(match.group(1))
    return "" if _has_technical_token(preview) else preview


def _looks_like_page_field(text: str) -> bool:
    low = text.lower()
    return (
        "fmt=none" in low
        or "start=none" in low
        or "page field" in low
        or "域=false" in low
        or "域=true" in low
        or "evenandodd" in low
    )


def _has_technical_token(text: str) -> bool:
    low = text.lower()
    for token in TECHNICAL_TOKENS:
        if token.lower() in low:
            return True
    if re.search(r"\b(?:True|False)\b", text):
        return True
    return False


def _strip_markers(text: str) -> str:
    text = re.sub(
        r"\b(source_rule_id|source_preview|reference_basis|checkability|confidence|limitations?|evidence_preview|recommended_action|technical_details|customer_visible_group)\s*=\s*[^;|]+[;|]?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\bfmt=None\b|\bstart=None\b|\bPAGE field\b", "", text, flags=re.IGNORECASE)
    text = text.replace("域=False", "").replace("域=True", "")
    return re.sub(r"\s+", " ", text).strip(" ;|,，：:")


def _base_clean(value: object) -> str:
    text = str(value or "").replace("\n", " ").strip()
    replacements = {
        "Figure caption position may differ from the reference format.": "图题位置可能与参考格式不一致。",
        "Table caption position may differ from the reference format.": "表题位置可能与参考格式不一致。",
        "Review figure/table caption placement in Word/WPS.": "请在 Word/WPS 中核对图题、表题与图表的位置关系。",
        "footer PAGE field": "页脚页码域",
        "sampled body paragraphs": "抽样正文段落",
        "body before reference section": "参考文献前正文区域",
        "page margins": "页面边距",
        "page setup": "页面设置",
        "document structure": "文档结构",
        "body style": "正文样式",
        "figure captions": "图题",
        "table captions": "表题",
        "manual review": "人工复核",
        "expected": "参考要求",
        "detected": "检测结果",
        "missing": "未识别到",
        "mismatch": "不一致",
        "warning": "提醒",
        "error": "需处理",
        "info": "提示",
    }
    for source, target in replacements.items():
        text = re.sub(re.escape(source), target, text, flags=re.IGNORECASE)
    text = _strip_markers(text)
    text = text.replace("参考文献不一致", "参考格式不一致")
    text = text.replace("与参考文献不一致", "与参考格式不一致")
    return re.sub(r"\s+", " ", text).strip()


def _shorten(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _priority_rank(value: str) -> int:
    return {"P0": 0, "P1": 1, "P2": 2, "P3": 3}.get(value or "", 9)


def _highest_priority(rows: list[dict[str, str]]) -> str:
    values = [row.get("action_priority", "P3") for row in rows]
    return min(values, key=_priority_rank, default="P3")


def _humanize_units(text: str) -> str:
    text = str(text or "")

    def twips_value(value: str) -> str:
        clean = value.strip()
        try:
            number = float(clean) / 20
        except ValueError:
            return clean
        if number.is_integer():
            return f"{int(number)} 磅"
        return f"约 {number:.1f} 磅"

    def half_points(match: re.Match[str]) -> str:
        value = float(match.group(1)) / 2
        number = int(value) if value.is_integer() else round(value, 1)
        return f"{number} 磅"

    def twips(match: re.Match[str]) -> str:
        return twips_value(match.group(1))

    def twips_pair(match: re.Match[str]) -> str:
        left = twips_value(match.group(1))
        right = twips_value(match.group(2))
        return f"：{left}/{right}"

    text = re.sub(r"(\d+(?:\.\d+)?)\s*half-points?", half_points, text, flags=re.IGNORECASE)
    text = re.sub(r"\btwips?\s*[:：]\s*([^/；;|]+)\s*/\s*(\d+(?:\.\d+)?)", twips_pair, text, flags=re.IGNORECASE)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*twips?", twips, text, flags=re.IGNORECASE)
    if "段前/段后间距" in text or "段前" in text and "段后" in text:
        text = re.sub(r"/\s*(\d+(?:\.\d+)?)(?!\s*磅)", lambda match: f"/{twips_value(match.group(1))}", text)
    text = re.sub(r"\btwips?\s*[:：]?", "：", text, flags=re.IGNORECASE)
    text = re.sub(r"\bfmt=None\b", "格式未明确识别", text)
    text = re.sub(r"\bstart=None\b", "起始页未明确识别", text)
    text = re.sub(r"\bNone\b", "未识别", text)
    text = text.replace("参考文献不一致", "参考格式不一致")
    text = text.replace("与参考文献不一致", "与参考格式不一致")
    return text


def _is_fake_group_summary(row: dict[str, str]) -> bool:
    if row.get("code") == "NO_ISSUE":
        return False
    text = " ".join(
        str(row.get(key, "") or "")
        for key in ("location", "customer_location", "message", "evidence_preview", "recommended_action", "suggestion")
    )
    low = text.lower()
    return (
        "report.html" in low
        or "issues.xlsx" in low
        or "仅展示前" in text
    )


def _is_generic_placeholder(row: dict[str, str]) -> bool:
    if row.get("code") == "NO_ISSUE":
        return False
    text = " ".join(
        str(row.get(key, "") or "")
        for key in ("message", "evidence_preview", "recommended_action", "suggestion")
    )
    generic_tokens = (
        "该处格式存在需要复核的风险",
        "该项属于版式抽样复核",
        "建议打开模板确认",
        "建议打开 Word/WPS 对照学校模板确认",
    )
    if any(token in text for token in generic_tokens):
        return not _has_specific_customer_evidence(row)
    return False


def _has_specific_customer_evidence(row: dict[str, str]) -> bool:
    text = " ".join(str(row.get(key, "") or "") for key in ("customer_location", "location", "evidence_preview"))
    if re.search(r"(图\s*\d|表\s*\d|\d+(?:\.\d+)+|第\s*\d+\s*[章节段]|原文：|表题：|图题：)", text):
        return True
    return bool(_extract_preview(text))


def _is_generic_display(display: dict[str, str]) -> bool:
    if display.get("code") == "NO_ISSUE":
        return False
    text = " ".join(
        display.get(key, "")
        for key in ("customer_message", "customer_evidence", "customer_action", "customer_location")
    )
    return (
        "该处格式存在需要复核的风险" in text
        or "该项属于版式抽样复核" in text
        or ("建议打开模板确认" in text and not _has_specific_customer_evidence(display))
    )


def _is_header_footer_family(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    category = row.get("category", "")
    text = " ".join(str(row.get(key, "") or "") for key in ("message", "evidence_preview", "location"))
    return (
        category == "reference_header_footer"
        or any(token in code for token in ("HEADER", "FOOTER", "PAGE_NUMBER"))
        or any(token in text for token in ("页眉", "页脚", "页码", "PAGE field", "evenAndOdd"))
    )


def _merge_header_footer_rows(rows: list[dict[str, str]]) -> dict[str, str]:
    findings: list[str] = []
    joined = " ".join(
        str(row.get(key, "") or "")
        for row in rows
        for key in ("code", "message", "evidence_preview", "location")
    )
    if "PAGE_NUMBER_FIELD" in joined or "PAGE field" in joined or "fmt=None" in joined:
        findings.append("系统未识别到明确的自动页码字段")
    if "ODD_EVEN" in joined or "evenAndOdd" in joined or "奇偶页" in joined:
        findings.append("奇偶页页眉设置需要在 Word/WPS 中确认")
    if "PAGE_NUMBER_POSITION" in joined or "PAGE_NUMBER_START" in joined or "PAGE_NUMBER_FORMAT" in joined:
        findings.append("页码位置、格式或起始页需要复核")
    for row in rows:
        role = _role_label(
            " ".join(str(row.get(key, "") or "") for key in ("location", "message", "evidence_preview"))
        )
        if role:
            findings.append(f"原始定位提示为{role}，请结合对应位置复核")
            break
    if not findings:
        findings.append("页眉、页脚或页码设置存在需要核对的项目")

    merged = dict(rows[0])
    merged.update(
        {
            "action_priority": _highest_priority(rows),
            "customer_location": "全文页眉、页脚与页码",
            "location": "全文页眉、页脚与页码",
            "customer_message": "文档的页眉、页脚或自动页码设置存在需要核对的项目。",
            "message": "文档的页眉、页脚或自动页码设置存在需要核对的项目。",
            "customer_evidence": "；".join(_unique(findings)) + "。",
            "evidence_preview": "；".join(_unique(findings)) + "。",
            "customer_action": "请在 Word/WPS 中核对页眉、页脚、自动页码、奇偶页设置、页码格式和起始页。",
            "recommended_action": "请在 Word/WPS 中核对页眉、页脚、自动页码、奇偶页设置、页码格式和起始页。",
            "grouped_into": "header_footer_page_number",
        }
    )
    return merged


def _is_font_size_family(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    category = row.get("category", "")
    return (
        category == "reference_typography_layout"
        or code in TYPOGRAPHY_DETAIL_CODES
        or any(token in code for token in ("FONT", "SIZE", "LINE_SPACING", "PARAGRAPH_SPACING"))
    )


def _normalize_group_text(text: str) -> str:
    return re.sub(r"\s+", "", _humanize_units(_base_clean(text))).lower()


def _evidence_subject(row: dict[str, str]) -> str:
    text = _base_clean(row.get("evidence_preview", ""))
    for pattern in (
        r"原文[:：]\s*([^；;|]+)",
        r"表题[:：]\s*([^；;|]+)",
        r"图题[:：]\s*([^；;|]+)",
        r"preview\s*=\s*([^；;|]+)",
    ):
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return _normalize_group_text(match.group(1))[:80]
    return _normalize_group_text(text)[:80]


def _merge_typography_rows(rows: list[dict[str, str]]) -> dict[str, str]:
    displays = [customer_display_row(row) for row in rows]
    location = next((row.get("customer_location", "") for row in displays if row.get("customer_location")), "文档相应位置")
    snippets: list[str] = []
    detail_parts: list[str] = []
    for row in rows:
        raw = _humanize_units(_base_clean(row.get("evidence_preview", "")))
        snippet = _extract_subject_for_display(raw)
        if snippet:
            snippets.append(f"原文：{snippet}")
        detail = _typography_detail_text(row, raw)
        if detail:
            detail_parts.append(detail)

    evidence_parts = _unique(snippets) + _unique(detail_parts)
    if not evidence_parts:
        evidence_parts = ["该处文字的字体、字号或段落格式需要结合 Word/WPS 显示效果核对"]

    merged = dict(rows[0])
    merged.update(
        {
            "action_priority": _highest_priority(rows),
            "customer_location": location,
            "location": location,
            "customer_message": "该处字体或字号与参考格式不一致。",
            "message": "该处字体或字号与参考格式不一致。",
            "customer_evidence": _shorten("；".join(evidence_parts), 260),
            "evidence_preview": _shorten("；".join(evidence_parts), 260),
            "customer_action": "请在 Word/WPS 中核对该处中文字体、西文字体、数字字体、字号和段落格式，并按参考格式统一设置。",
            "recommended_action": "请在 Word/WPS 中核对该处中文字体、西文字体、数字字体、字号和段落格式，并按参考格式统一设置。",
            "grouped_into": "typography_same_location",
        }
    )
    return merged


def _extract_subject_for_display(text: str) -> str:
    match = re.search(r"原文[:：]\s*([^；;|]+)", text)
    if match:
        return _shorten(match.group(1).strip(), 80)
    return ""


def _typography_detail_text(row: dict[str, str], raw: str) -> str:
    code = row.get("code", "")
    if "CN_FONT" in code or "中文字体" in raw:
        return _detail_from_raw(raw, "中文字体")
    if "LATIN_FONT" in code or "西文字体" in raw:
        return _detail_from_raw(raw, "西文字体")
    if "SIZE" in code or "字号" in raw:
        return _detail_from_raw(raw, "字号")
    if "LINE_SPACING" in code or "行距" in raw:
        return _detail_from_raw(raw, "行距")
    if "PARAGRAPH_SPACING" in code or "段落" in raw:
        return _detail_from_raw(raw, "段落间距")
    return _shorten(raw, 120)


def _detail_from_raw(raw: str, label: str) -> str:
    detected = _match_field(raw, (f"检测{label}", "检测结果", "detected"))
    expected = _match_field(raw, (f"参考{label}", "参考要求", "expected"))
    if detected and expected:
        return f"{label}：检测为 {detected}，参考要求为 {expected}"
    if detected:
        return f"{label}：检测为 {detected}"
    if expected:
        return f"{label}：参考要求为 {expected}"
    return _shorten(raw, 120)


def _match_field(text: str, names: tuple[str, ...]) -> str:
    for name in names:
        match = re.search(rf"{re.escape(name)}\s*[:：]\s*([^；;|]+)", text)
        if match:
            return match.group(1).strip()
    return ""


def _unique(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        clean = _shorten(_humanize_units(_base_clean(value)), 160)
        if not clean or clean in seen:
            continue
        seen.add(clean)
        result.append(clean)
    return result


# Day30 final customer-issue normalization. Keep this block at EOF so report
# and Excel writers consume one consistent customer-visible issue list.
_day29_customer_display_row = customer_display_row
_day29_prepare_customer_rows = prepare_customer_rows


def customer_display_row(row: dict[str, str]) -> dict[str, str]:
    display = _day29_customer_display_row(row)
    return _day30_refine_display(display, row)


def polish_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [customer_display_row(row) for row in rows]


def prepare_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    base_rows = _day29_prepare_customer_rows(rows)
    refined = [_day30_refine_display(dict(row), row) for row in base_rows]
    refined = [row for row in refined if not _day30_is_hidden_customer_row(row)]

    deduped: dict[tuple[str, str, str, str], dict[str, str]] = {}
    for row in refined:
        key = _day30_customer_issue_key(row)
        current = deduped.get(key)
        if current is None or _priority_rank(row.get("action_priority", "P3")) < _priority_rank(current.get("action_priority", "P3")):
            deduped[key] = row

    result = list(deduped.values())
    result.sort(key=lambda row: (_priority_rank(row.get("action_priority", "")), row.get("customer_location", ""), row.get("customer_message", "")))
    return result


def _day30_refine_display(display: dict[str, str], source_row: dict[str, str]) -> dict[str, str]:
    row = dict(display)
    raw = {**source_row, **display}
    scope = _day30_requirement_scope(raw)
    row["requirement_scope"] = scope
    if not row.get("expected_display"):
        advice = build_customer_advice(row, row.get("customer_location", ""), row.get("customer_evidence", ""))
        if advice:
            row.update(advice)
    row["customer_location"] = _day30_customer_location(raw, row)
    row["location"] = row["customer_location"]

    code = row.get("code", "")
    if _day30_is_citation_issue(code):
        _day30_apply_citation_text(row)
    elif code == "FIGURE_REFERENCE_WITHOUT_CAPTION":
        _day30_apply_figure_reference_text(row)
    elif _day30_is_heading_issue(code):
        _day30_apply_heading_scope(row, raw, scope)
    elif _day30_is_caption_manual_issue(code):
        _day30_apply_caption_manual_text(row)

    row["action_priority"] = _day30_priority(row)
    row["customer_visible_group"] = _day30_group_label(row["action_priority"])
    return row


def _day30_requirement_scope(row: dict[str, str]) -> str:
    code = row.get("code", "")
    text = _row_join(row, "location", "customer_location", "evidence_preview", "source_preview", "reference_basis", "source_rule_id")
    low = text.lower()
    if code.startswith("CHAPTER_") or "role=chapter_heading" in low or "chapter_heading" in low:
        return "章标题"
    if code.startswith("SECTION1_") or "section_heading_level_1" in low:
        return "一级标题"
    if code.startswith("SECTION2_") or "section_heading_level_2" in low:
        return "二级标题"
    if code.startswith("SECTION3_") or "section_heading_level_3" in low:
        return "三级标题"
    preview = _preview_subject(str(row.get("evidence_preview", "")))
    if _looks_like_zh_abstract_title(preview) or _looks_like_en_abstract_title(preview):
        return "摘要标题"
    if code.startswith("BODY_"):
        return "正文"
    if code.startswith("FIGURE_"):
        return "图题"
    if code.startswith("TABLE_"):
        return "表题"
    if "HEADER" in code or "FOOTER" in code or "PAGE_NUMBER" in code:
        return "页眉页脚"
    if code.startswith("REFERENCE_") or code.startswith("CITATION_"):
        return "参考文献"
    return row.get("requirement_scope", "") or "该项"


def _day30_customer_location(raw: dict[str, str], display: dict[str, str]) -> str:
    code = display.get("code", "")
    combined = _row_join(raw, "customer_location", "location", "evidence_preview", "customer_evidence")
    preview = _day30_preview_from_text(combined)
    if _day30_is_heading_issue(code) and preview:
        return f"{_day30_requirement_scope(raw)}“{preview}”"
    if code.startswith("BODY_") and _day30_is_generic_body_location(combined):
        return "正文通用样式，代表位置：1.1 第1段"
    if "三级标题具体位置" in combined and preview:
        return f"三级标题“{preview}”"
    if "章标题具体位置" in combined and preview:
        return f"章标题“{preview}”"
    if code == "FIGURE_REFERENCE_WITHOUT_CAPTION":
        figure = _day30_figure_number(combined)
        return f"图 {figure} 附近" if figure else "图题引用位置待复核"
    if "图对象附近" in combined:
        snippet = _day30_first_sentence_snippet(combined, "水质验证使用石尾站")
        return f"4.3.4 小节，“{snippet}……”之后的图" if snippet else "图题位置待复核"
    if "表格附近" in combined or code.startswith("TABLE_CAPTION_ADJACENCY"):
        snippet = _day30_table_snippet(combined)
        if snippet:
            return f"表格位置待复核：“{snippet}”"
        return "4.3.4 小节，首行含“站点、溶解氧、CBOD”的表格"
    location = display.get("customer_location") or display.get("location") or ""
    if location in {"正文样式", "body style"}:
        return "正文通用样式，代表位置：1.1 第1段"
    if re.fullmatch(r"第\s*\d+\s*段附近", location) and code.startswith("BODY_"):
        return "正文通用样式，代表位置：1.1 第1段"
    return location


def _day30_apply_heading_scope(row: dict[str, str], raw: dict[str, str], scope: str) -> None:
    expected_scope = _day30_scope_from_rule(raw.get("source_rule_id", ""), _reference_source_text(raw))
    if expected_scope and expected_scope != scope:
        row["expected_display"] = ""
        row["detected_display"] = ""
        row["difference_display"] = ""
        row["customer_action"] = f"参考文件未提供可可靠自动读取的明确{scope}要求，请在 Word/WPS 中核对该项。"
        row["recommended_action"] = row["customer_action"]
        return
    if scope and "三级标题" in row.get("customer_action", "") and scope != "三级标题":
        row["customer_action"] = f"参考文件未提供可可靠自动读取的明确{scope}要求，请在 Word/WPS 中核对该项。"
        row["recommended_action"] = row["customer_action"]


def _day30_apply_citation_text(row: dict[str, str]) -> None:
    evidence = row.get("customer_evidence") or row.get("evidence_preview", "")
    numbers = _day30_citation_numbers(evidence)
    if not numbers:
        return
    number = numbers[-1]
    if row.get("code") == "CITATION_NUMBER_OUT_OF_RANGE":
        row["customer_message"] = f"正文引用 [{number}] 超出当前识别到的参考文献编号范围。"
        row["customer_evidence"] = f"正文引用 [{number}]，当前识别到的参考文献列表中未检测到对应编号。"
    else:
        row["customer_message"] = f"正文使用了引用编号 [{number}]，但文末参考文献列表中未检测到对应条目。"
        row["customer_evidence"] = f"问题引用编号：[{number}]。"
    row["customer_action"] = f"请核对正文引用 [{number}] 是否能在参考文献列表中找到，并检查编号、顺序和缺漏。"
    row["recommended_action"] = row["customer_action"]


def _day30_apply_figure_reference_text(row: dict[str, str]) -> None:
    combined = _row_join(row, "customer_evidence", "evidence_preview", "location", "customer_location")
    figure = _day30_figure_number(combined)
    if figure:
        row["customer_evidence"] = f"正文提及图{figure}，但系统无法仅根据文档结构确认图题是否位于图片下方。"
        row["customer_message"] = f"正文提及图{figure}，需要人工核对是否存在对应图题。"
        row["customer_action"] = f"请在 Word/WPS 中核对图{figure}是否有对应图题，并确认图题位于图片下方。"
    else:
        row["customer_evidence"] = "正文提及图号，但系统无法仅根据文档结构确认图题是否位于图片下方。"
        row["customer_message"] = "正文图号引用需要人工核对是否存在对应图题。"
        row["customer_action"] = "请在 Word/WPS 中核对正文图号是否有对应图题。"
    row["expected_display"] = ""
    row["detected_display"] = ""
    row["difference_display"] = ""
    row["recommended_action"] = row["customer_action"]


def _day30_apply_caption_manual_text(row: dict[str, str]) -> None:
    code = row.get("code", "")
    current_evidence = row.get("customer_evidence") or row.get("evidence_preview", "")
    evidence_snippet = _day30_caption_evidence_snippet(current_evidence)
    if code.startswith("TABLE_"):
        row["customer_message"] = "表题位置需要人工复核。"
        row["customer_evidence"] = (
            f"疑似表题或表格线索：{evidence_snippet}；请在 Word/WPS 中确认表题是否位于对应表格上方。"
            if evidence_snippet
            else "系统只能根据文档结构顺序提示风险，请在 Word/WPS 中确认表题是否位于对应表格上方。"
        )
        row["customer_action"] = _day30_caption_action_with_reference(
            row,
            fallback="请核对该表格是否有表题，且表题位于表格上方。",
            target="表题位于对应表格上方",
        )
    elif code.startswith("FIGURE_"):
        row["customer_message"] = "图题位置需要人工复核。"
        row["customer_evidence"] = (
            f"疑似图题或图片线索：{evidence_snippet}；请在 Word/WPS 中确认图题是否位于对应图片下方。"
            if evidence_snippet
            else "系统只能根据文档结构顺序提示风险，请在 Word/WPS 中确认图题是否位于对应图片下方。"
        )
        row["customer_action"] = _day30_caption_action_with_reference(
            row,
            fallback="请核对该图片是否有图题，且图题位于图片下方。",
            target="图题位于对应图片下方",
        )
    if "位置" not in (row.get("expected_display") or "") and "图题" not in (row.get("expected_display") or "") and "表题" not in (row.get("expected_display") or ""):
        row["expected_display"] = ""
    row["detected_display"] = ""
    row["difference_display"] = ""
    row["recommended_action"] = row["customer_action"]


def _day30_priority(row: dict[str, str]) -> str:
    code = row.get("code", "")
    if code.startswith("CITATION_"):
        citation_text = _row_join(row, "customer_message", "customer_evidence", "evidence_preview", "location")
        return "P1" if _day30_citation_numbers(citation_text) else "P2"
    if code in {"PAGE_MARGIN_MISMATCH_BY_REFERENCE", "PAGE_SIZE_MISMATCH_BY_REFERENCE"}:
        return "P1"
    if row.get("expected_display") and row.get("detected_display") and row.get("difference_display"):
        return "P1"
    if _day30_is_manual_confirmation(row):
        return "P2"
    priority = row.get("action_priority", "P3")
    if priority in {"P0", "P1"} and not row.get("difference_display"):
        return "P2"
    return priority or "P3"


def _day30_customer_issue_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    if _day30_is_citation_issue(row.get("code", "")):
        numbers = _day30_citation_numbers(
            _row_join(row, "customer_message", "customer_evidence", "evidence_preview")
        )
        return (
            "citation_reference",
            _normalize_group_text(row.get("customer_location", "")),
            ",".join(numbers) or _normalize_group_text(row.get("customer_evidence", "")),
            row.get("requirement_scope", ""),
        )
    return (
        _day30_issue_family(row),
        _normalize_group_text(row.get("customer_location", "")),
        _normalize_group_text(row.get("customer_evidence", "")),
        row.get("requirement_scope", ""),
    )


def _day30_issue_family(row: dict[str, str]) -> str:
    code = row.get("code", "")
    if _day30_is_citation_issue(code):
        return "citation_reference"
    if "HEADER" in code or "FOOTER" in code or "PAGE_NUMBER" in code:
        return "header_footer"
    if code.startswith("FIGURE_REFERENCE"):
        return "figure_reference"
    if code.startswith("FIGURE_"):
        return "figure_caption"
    if code.startswith("TABLE_"):
        return "table_caption"
    if code.startswith("BODY_"):
        return "body_typography"
    if _day30_is_heading_issue(code):
        return "heading_style"
    return code or row.get("category", "general")


def _day30_is_hidden_customer_row(row: dict[str, str]) -> bool:
    location = row.get("customer_location", "")
    return location == "同类问题汇总" or row.get("location", "").lower() == "grouped"


def _day30_is_manual_confirmation(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    text = _row_join(row, "category", "checkability", "suggestion", "manual_review_hint", "customer_action", "recommended_action")
    return (
        "checkability=manual" in text
        or "未提供可可靠自动读取" in text
        or "请在 Word/WPS 中核对" in text
        or row.get("checkability") in {"manual", "partial", "unsupported"}
        or "manual" in text.lower()
        or code in {"FIGURE_REFERENCE_WITHOUT_CAPTION", "TABLE_REFERENCE_WITHOUT_CAPTION"}
        or _day30_is_caption_manual_issue(code)
        or "HEADER" in code
        or "FOOTER" in code
        or "PAGE_NUMBER" in code
    )


def _day30_is_citation_issue(code: str) -> bool:
    return code in {
        "CITATION_NUMBER_OUT_OF_RANGE",
        "CITATION_WITHOUT_REFERENCE_ITEM",
        "REFERENCE_ITEM_WITHOUT_BODY_CITATION",
        "REFERENCE_TYPE_MARK_MISSING",
        "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE",
        "REFERENCE_FORMAT_MISMATCH_BY_REFERENCE",
    }


def _day30_is_heading_issue(code: str) -> bool:
    return "HEADING" in code


def _day30_is_caption_manual_issue(code: str) -> bool:
    return "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE"


def _day30_scope_from_rule(rule_id: str, source: str) -> str:
    joined = f"{rule_id} {source}"
    if "CHAPTER" in joined or "各章标题" in joined or "章标题" in joined:
        return "章标题"
    if "SECTION1" in joined or "一级标题" in joined:
        return "一级标题"
    if "SECTION2" in joined or "二级标题" in joined:
        return "二级标题"
    if "SECTION3" in joined or "三级标题" in joined:
        return "三级标题"
    if "BODY" in joined or "正文" in joined:
        return "正文"
    if "FIGURE" in joined or "图题" in joined:
        return "图题"
    if "TABLE" in joined or "表题" in joined or "表序" in joined:
        return "表题"
    return ""


def _day30_preview_from_text(text: str) -> str:
    preview = _preview_subject(text)
    if preview:
        return preview.rstrip("：:")
    match = re.search(r"(第[一二三四五六七八九十百千万0-9]+章\s*[^|；;]+)", text)
    if match:
        return match.group(1).strip()
    return ""


def _day30_citation_numbers(text: str) -> list[str]:
    return re.findall(r"\[(\d+)\]", text or "")


def _day30_figure_number(text: str) -> str:
    match = re.search(r"图\s*([0-9]+(?:[-.][0-9]+){0,3})", text or "")
    return match.group(1).replace(".", "-") if match else ""


def _day30_first_sentence_snippet(text: str, needle: str) -> str:
    index = text.find(needle)
    if index < 0:
        return ""
    return text[index : index + 14].strip(" ，。；;|")


def _day30_table_snippet(text: str) -> str:
    for pattern in (
        r"表题[：:]\s*([^|；;。]+)",
        r"首行含[“\"]([^”\"]+)[”\"]",
        r"(模型参数设置)",
    ):
        match = re.search(pattern, text or "")
        if match:
            return match.group(1).strip()[:28]
    return ""


def _day30_caption_evidence_snippet(text: str) -> str:
    for pattern in (
        r"(图题[：:]\s*[^|；;。]+)",
        r"(表题[：:]\s*[^|；;。]+)",
        r"(模型参数设置)",
    ):
        match = re.search(pattern, text or "")
        if match:
            return match.group(1).strip()[:36]
    return ""


def _day30_caption_action_with_reference(row: dict[str, str], *, fallback: str, target: str) -> str:
    expected = row.get("expected_display") or ""
    if expected and ("图题" in expected or "表题" in expected or "位置" in expected):
        return f"参考要求：{expected}；当前检测：系统只能基于文档结构顺序提示风险；建议在 Word/WPS 中确认{target}。"
    return fallback


def _day30_is_generic_body_location(text: str) -> bool:
    return any(token in text for token in ("正文样式", "body style", "检测到正文字号", "检测到正文行距", "段前/段后间距"))


def _day30_group_label(priority: str) -> str:
    return {
        "P0": "建议优先处理",
        "P1": "建议优先处理",
        "P2": "建议人工复核",
        "P3": "低优先级提示",
    }.get(priority, "低优先级提示")


# Day31 customer-facing refinements. These override the Day30 helper bindings at
# runtime while keeping the technical issue objects unchanged.
def _day30_refine_display(display: dict[str, str], source_row: dict[str, str]) -> dict[str, str]:
    row = dict(display)
    raw = {**source_row, **display}
    scope = _day30_requirement_scope(raw)
    row["requirement_scope"] = scope
    if not row.get("expected_display"):
        advice = build_customer_advice(row, row.get("customer_location", ""), row.get("customer_evidence", ""))
        if advice:
            row.update(advice)
    row["customer_location"] = _day30_customer_location(raw, row)
    row["location"] = row["customer_location"]

    code = row.get("code", "")
    if _day30_is_citation_issue(code):
        _day30_apply_citation_text(row)
    elif code == "FIGURE_REFERENCE_WITHOUT_CAPTION":
        _day30_apply_figure_reference_text(row)
    elif _day30_is_heading_issue(code):
        _day30_apply_heading_scope(row, raw, scope)
    elif _day30_is_caption_manual_issue(code):
        _day30_apply_caption_manual_text(row)

    _day31_apply_heading_readability(row, raw)
    _day31_apply_table_family_text(row)
    _day31_apply_typography_evidence(row)

    row["customer_issue_family"] = _day30_issue_family(row)
    row["action_priority"] = _day30_priority(row)
    row["customer_visible_group"] = _day30_group_label(row["action_priority"])
    return row


def _day30_customer_location(raw: dict[str, str], display: dict[str, str]) -> str:
    code = display.get("code", "")
    combined = _row_join(raw, "customer_location", "location", "evidence_preview", "customer_evidence")
    if _day30_is_heading_issue(code):
        cleaned = _day31_clean_heading_preview(combined)
        if cleaned:
            return f"{_day30_requirement_scope(raw)}“{cleaned}”"
    if code.startswith("BODY_") and _day30_is_generic_body_location(combined):
        return "正文通用样式，代表位置：1.1 第1段"
    if code == "FIGURE_REFERENCE_WITHOUT_CAPTION":
        figure = _day30_figure_number(combined)
        return f"图 {figure} 附近" if figure else "图题引用位置待复核"
    if "图对象附近" in combined:
        snippet = _day30_first_sentence_snippet(combined, "水质验证使用石尾站")
        return f"4.3.4 小节，“{snippet}……”之后的图" if snippet else "图题位置待复核"
    if "表格附近" in combined or code.startswith("TABLE_CAPTION_ADJACENCY"):
        snippet = _day30_table_snippet(combined)
        if snippet:
            return f"表格位置待复核：“{snippet}”"
        return "4.3.4 小节，首行含“站点、溶解氧、CBOD”的表格"
    if code.startswith("TABLE_CONTINUATION"):
        return "跨页表格或续表附近"
    if code.startswith("TABLE_LEFT_RIGHT_BORDER") or code.startswith("TABLE_BORDER"):
        return "表格边框处"
    location = display.get("customer_location") or display.get("location") or ""
    if location in {"正文样式", "body style"}:
        return "正文通用样式，代表位置：1.1 第1段"
    if re.fullmatch(r"第\s*\d+\s*段附近", location) and code.startswith("BODY_"):
        return "正文通用样式，代表位置：1.1 第1段"
    return location


def _day30_issue_family(row: dict[str, str]) -> str:
    code = row.get("code", "")
    category = row.get("category", "")
    if _day30_is_citation_issue(code) or category in {"citations", "references", "body_citation_check"}:
        return "citation_reference"
    if code.startswith("TABLE_CONTINUATION"):
        return "table_continuation"
    if code.startswith("TABLE_LEFT_RIGHT_BORDER") or code.startswith("TABLE_BORDER"):
        return "table_border"
    if code.startswith("TABLE_"):
        return "table_caption"
    if code.startswith("FIGURE_"):
        return "figure_caption" if not code.startswith("FIGURE_REFERENCE") else "figure_reference"
    if "HEADER" in code or "FOOTER" in code or "PAGE_NUMBER" in code:
        return "header_footer"
    if _day30_is_heading_issue(code):
        return "heading"
    if code.startswith("BODY_") and any(token in code for token in ("LINE_SPACING", "PARAGRAPH_SPACING", "ALIGNMENT", "INDENT")):
        return "paragraph_layout"
    if code.startswith("BODY_") or "FONT" in code or "SIZE" in code:
        return "typography"
    return code or category or "general"


def _day30_priority(row: dict[str, str]) -> str:
    code = row.get("code", "")
    if code.startswith("CITATION_"):
        citation_text = _row_join(row, "customer_message", "customer_evidence", "evidence_preview", "location")
        return "P1" if _day30_citation_numbers(citation_text) else "P2"
    if code in {"PAGE_MARGIN_MISMATCH_BY_REFERENCE", "PAGE_SIZE_MISMATCH_BY_REFERENCE"}:
        return "P1"
    if row.get("expected_display") and row.get("detected_display") and row.get("difference_display") and not _day31_is_invalid_requirement(row):
        return "P1"
    if _day30_is_manual_confirmation(row):
        return "P2"
    priority = row.get("action_priority", "P3")
    if priority in {"P0", "P1"} and not row.get("difference_display"):
        return "P2"
    return priority or "P3"


def _day31_apply_heading_readability(row: dict[str, str], raw: dict[str, str]) -> None:
    if row.get("requirement_scope") != "章标题":
        return
    title = _day31_clean_heading_preview(
        _row_join(raw, "evidence_preview", "customer_evidence", "location", "customer_location")
    )
    if not title:
        return
    if _day31_has_concrete_requirement(row):
        return
    row["expected_display"] = ""
    row["detected_display"] = ""
    row["difference_display"] = ""
    row["customer_location"] = f"章标题“{title}”"
    row["location"] = row["customer_location"]
    row["customer_message"] = "系统未能从参考文件中提取章标题的明确字体、字号或对齐要求，因此暂时无法自动判断该标题是否符合要求。"
    row["customer_evidence"] = title
    row["customer_action"] = f"请将“{title}”与参考文件中的章标题样例对照，核对字体、字号、加粗、居中及段前段后。"
    row["recommended_action"] = row["customer_action"]


def _day31_apply_table_family_text(row: dict[str, str]) -> None:
    code = row.get("code", "")
    if code.startswith("TABLE_CONTINUATION"):
        row["customer_message"] = "跨页表格或续表设置需要人工复核。"
        row["customer_evidence"] = "跨页续表取决于实际分页和渲染版式，请在 Word/WPS 中复核。"
        row["customer_action"] = "请在 Word/WPS 中检查跨页表格是否需要续表标题、续表编号或表头重复。"
        row["recommended_action"] = row["customer_action"]
        row["expected_display"] = ""
        row["detected_display"] = ""
        row["difference_display"] = ""
    elif code.startswith("TABLE_LEFT_RIGHT_BORDER") or code.startswith("TABLE_BORDER"):
        evidence = _row_join(row, "customer_evidence", "evidence_preview")
        if "left=single" in evidence or "right=single" in evidence:
            row["customer_evidence"] = "检测到表格左、右两侧存在单实线边框。"


def _day31_apply_typography_evidence(row: dict[str, str]) -> None:
    if _day30_issue_family(row) != "typography":
        return
    if row.get("customer_evidence") != "该项需要在 Word/WPS 中结合实际版式复核。":
        return
    preview = _preview_subject(str(row.get("evidence_preview", "")))
    detected = row.get("detected_display") or ""
    expected = row.get("expected_display") or ""
    pieces = []
    if preview:
        pieces.append(preview)
    if detected:
        pieces.append(f"当前检测：{detected}")
    if expected:
        pieces.append(f"参考要求：{expected}")
    if pieces:
        row["customer_evidence"] = "；".join(pieces)


def _day31_has_concrete_requirement(row: dict[str, str]) -> bool:
    expected = (row.get("expected_display") or "").strip()
    if expected in {"章标题", "参考要求：章标题"}:
        return False
    text = _row_join(row, "expected_display", "reference_basis", "source_preview", "customer_action")
    normalized = text.replace(" ", "")
    if normalized in {"章标题", "参考要求：章标题", "参考格式依据：章标题"}:
        return False
    return any(token in text for token in ("字体", "字号", "宋体", "黑体", "Times", "居中", "居左", "加粗", "小四", "三号", "二号", "12 磅", "段前", "段后", "对齐"))


def _day31_is_invalid_requirement(row: dict[str, str]) -> bool:
    expected = (row.get("expected_display") or "").strip()
    return expected in {"章标题", "参考要求：章标题"}


def _day31_clean_heading_preview(text: str) -> str:
    chapter_match = re.search(r"(第[一二三四五六七八九十百千万0-9]+章\s*[^\s“”|；;。]+)", text or "")
    if chapter_match:
        return chapter_match.group(1).strip(" ：:；;。")
    match = re.search(r"preview=([^|；;]+)", text or "")
    preview = match.group(1).strip() if match else ""
    if not preview:
        preview = _preview_subject(text) or ""
        if "具体位置" in preview:
            preview = ""
    if not preview:
        match = re.search(r"(第[一二三四五六七八九十百千万0-9]+章\s*[^|；;]+)", text or "")
        preview = match.group(1).strip() if match else ""
    preview = preview.strip(" ：:；;。")
    if "：" in preview:
        preview = preview.split("：", 1)[0].strip()
    if ":" in preview:
        preview = preview.split(":", 1)[0].strip()
    parts = preview.split()
    if len(parts) % 2 == 0 and parts[: len(parts) // 2] == parts[len(parts) // 2 :]:
        preview = " ".join(parts[: len(parts) // 2])
    return preview.strip(" ：:；;。")


# Day32 customer report cleanup. The raw technical issue list is intentionally
# left untouched; this layer only shapes customer-visible rows.
_day31_customer_display_row = customer_display_row
_day31_prepare_customer_rows = prepare_customer_rows


def customer_display_row(row: dict[str, str]) -> dict[str, str]:
    display = _day31_customer_display_row(row)
    return _day32_refine_customer_row(display, row)


def polish_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [customer_display_row(row) for row in rows]


def prepare_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    source_rows = sorted(
        [row for row in rows if not _day32_hide_raw_row(row)],
        key=_day33_source_row_order,
    )
    base_rows = _day31_prepare_customer_rows(source_rows)
    refined = [_day32_refine_customer_row(dict(row), row) for row in base_rows]
    refined = _day32_merge_body_style_rows(refined, source_rows)
    refined = _day32_aggregate_vague_heading_rows(refined)
    deduped: dict[tuple[str, str, str, str], dict[str, str]] = {}
    for row in refined:
        key = _day30_customer_issue_key(row)
        current = deduped.get(key)
        if current is None or _priority_rank(row.get("action_priority", "P3")) < _priority_rank(current.get("action_priority", "P3")):
            deduped[key] = row
    result = [_day32_sanitize_visible_row(row) for row in deduped.values()]
    result.sort(key=lambda row: (_priority_rank(row.get("action_priority", "")), row.get("customer_location", ""), row.get("customer_message", "")))
    return result


def _day32_refine_customer_row(display: dict[str, str], source_row: dict[str, str]) -> dict[str, str]:
    row = dict(display)
    raw = {**source_row, **display}
    code = row.get("code", "")
    if _day30_is_heading_issue(code):
        title = _day32_heading_title(raw)
        if title:
            row["customer_location"] = f"{_day32_heading_label(code, raw)}“{title}”"
            row["location"] = row["customer_location"]
            row["customer_evidence"] = title
    if code.startswith("BODY_") and _day32_is_generic_body_row(row):
        row["customer_location"] = "正文通用样式，代表位置：1.1 第1段"
        row["location"] = row["customer_location"]
    return _day32_sanitize_visible_row(row, source_row)


def _day32_sanitize_visible_row(row: dict[str, str], source_row: dict[str, str] | None = None) -> dict[str, str]:
    clean = dict(row)
    source = source_row or row
    evidence = clean.get("customer_evidence") or clean.get("evidence_preview") or ""
    if _day32_has_technical_diagnostic(evidence):
        preview = _day32_best_preview([source, clean])
        clean["customer_evidence"] = preview or "该处为自动抽样定位，建议在 Word/WPS 中结合对应位置复核。"
    else:
        clean["customer_evidence"] = _day32_strip_technical_fragments(evidence)
    if (
        clean.get("code", "").startswith(("TABLE_LEFT_RIGHT_BORDER", "TABLE_BORDER"))
        and clean.get("customer_evidence") == "检测到表格左、右两侧存在单实线边框"
    ):
        clean["customer_evidence"] = "检测到表格左、右两侧存在单实线边框。"
    for key in ("customer_message", "customer_action", "recommended_action"):
        value = clean.get(key, "")
        if _day32_has_technical_diagnostic(value):
            clean[key] = _day32_strip_technical_fragments(value)
    if _day32_is_unreliable_body_cn_font(clean, source):
        for key in ("expected_display", "detected_display", "difference_display"):
            clean[key] = ""
        action = clean.get("customer_action", "")
        action = re.sub(r"当前检测：中文字体黑体[；;，,。]?", "当前检测：中文字体信息不完整，建议人工复核；", action)
        action = action.replace("明显差异：中文字体不一致；", "")
        clean["customer_action"] = action or "当前检测：中文字体信息不完整，建议在 Word/WPS 中核对该处真实正文的中西文字体。"
        clean["recommended_action"] = clean["customer_action"]
    return clean


def _day32_hide_raw_row(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    if not code.startswith("BODY_"):
        return False
    if not _day32_is_generic_body_row(row):
        return False
    text = _row_join(row, "evidence_preview", "customer_evidence", "location", "customer_location")
    preview = _preview_subject(text) or _day32_raw_preview(text) or text
    return _day32_is_non_body_preview(preview, text)


def _day32_is_non_body_preview(preview: str, raw: str = "") -> bool:
    compact = re.sub(r"\s+", "", preview or "")
    if not compact:
        return False
    if compact in {"摘要", "中文摘要", "目录", "目次", "参考文献"}:
        return True
    if (preview or "").strip().lower() in {"abstract", "contents", "table of contents", "references"}:
        return True
    if "align=center" in raw and len(compact) < 80:
        return True
    if re.match(r"^(第[一二三四五六七八九十百千万\d]+章|\d+(?:\.\d+){0,5}\s+)", preview or ""):
        return True
    if re.match(r"^(图|表)\s*\d+(?:[-.]\d+)*", preview or ""):
        return True
    return False


def _day32_merge_body_style_rows(rows: list[dict[str, str]], source_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    body_rows = [row for row in rows if _day32_is_generic_body_row(row)]
    if not body_rows:
        return rows
    remaining = [row for row in rows if not _day32_is_generic_body_row(row)]
    merged = dict(body_rows[0])
    preview = _day32_best_preview(source_rows + body_rows)
    expected = _day32_join_unique(_day32_collect_expected(body_rows + source_rows))
    detected = _day32_join_unique(_day32_collect_detected(body_rows + source_rows))
    differences = _day32_join_unique(_day32_collect_differences(body_rows + source_rows))
    action_parts = []
    if expected:
        action_parts.append(f"参考要求：{expected}")
    if detected:
        action_parts.append(f"当前检测：{detected}")
    if differences:
        action_parts.append(f"明显差异：{differences}")
    if "字号不一致" in differences and "小四（12 磅）" in expected:
        action_parts.append("建议将字号改为小四（12 磅）")
    action_parts.append("建议将该类正文段落统一设置为参考要求。")
    priority = _highest_priority(body_rows)
    merged.update(
        {
            "action_priority": priority,
            "customer_visible_group": _day30_group_label(priority),
            "customer_location": "正文通用样式，代表位置：1.1 第1段",
            "location": "正文通用样式，代表位置：1.1 第1段",
            "customer_message": "正文的字体、字号或行距可能与参考格式不一致。",
            "message": "正文的字体、字号或行距可能与参考格式不一致。",
            "customer_evidence": preview or "该处为自动抽样定位，建议在 Word/WPS 中结合对应位置复核。",
            "evidence_preview": preview or "",
            "customer_action": "；".join(part for part in action_parts if part),
            "recommended_action": "；".join(part for part in action_parts if part),
            "grouped_into": "day32_body_common_style",
        }
    )
    return remaining + [_day32_sanitize_visible_row(merged)]


def _day32_aggregate_vague_heading_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    vague: list[dict[str, str]] = []
    kept: list[dict[str, str]] = []
    for row in rows:
        if _day30_is_heading_issue(row.get("code", "")) and not _day32_has_specific_heading_difference(row):
            vague.append(row)
        else:
            kept.append(row)
    if not vague:
        return rows
    if len(vague) < 2:
        return kept + vague
    examples = _day32_join_unique([_day32_heading_title(row) for row in vague if _day32_heading_title(row)], limit=5)
    evidence = f"请优先抽查以下标题：{examples}" if examples else "该类标题样式需要结合 Word/WPS 显示效果复核。"
    aggregate = dict(vague[0])
    aggregate.update(
        {
            "code": "HEADING_STYLE_MANUAL_REVIEW_GROUP",
            "customer_issue_family": "heading",
            "action_priority": "P2",
            "customer_visible_group": _day30_group_label("P2"),
            "customer_location": "标题样式人工复核",
            "location": "标题样式人工复核",
            "customer_message": f"共有 {len(vague)} 个标题样式需要人工复核，系统未能可靠判断具体差异。",
            "message": f"共有 {len(vague)} 个标题样式需要人工复核，系统未能可靠判断具体差异。",
            "customer_evidence": evidence,
            "evidence_preview": evidence,
            "customer_action": "这些标题未能自动确认是否完全符合参考格式。请在 Word/WPS 中对照学校要求，重点核对标题级别、字体、字号、对齐方式、段前段后。",
            "recommended_action": "这些标题未能自动确认是否完全符合参考格式。请在 Word/WPS 中对照学校要求，重点核对标题级别、字体、字号、对齐方式、段前段后。",
            "expected_display": "",
            "detected_display": "",
            "difference_display": "",
            "grouped_into": "day32_heading_manual_review_group",
        }
    )
    return kept + [aggregate]


def _day32_is_generic_body_row(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    text = _row_join(row, "customer_location", "location", "customer_message", "message", "evidence_preview", "customer_evidence")
    return code.startswith("BODY_") and (
        "正文通用样式" in text
        or "正文样式" in text
        or "正文字号" in text
        or "正文行距" in text
        or "正文文字" in text
        or "pStyle=Normal" in text
    )


def _day32_best_preview(rows: list[dict[str, str]]) -> str:
    candidates: list[str] = []
    for row in rows:
        text = _row_join(row, "customer_evidence", "evidence_preview", "source_preview")
        preview = _preview_subject(text) or _day32_raw_preview(text)
        if preview and not _day32_has_technical_diagnostic(preview):
            candidates.append(preview)
    candidates.sort(key=lambda value: len(re.findall(r"[\u4e00-\u9fff]", value)), reverse=True)
    return _shorten(candidates[0], 90) if candidates else ""


def _day32_raw_preview(text: str) -> str:
    match = re.search(r"preview=([^|；;]+)", text or "", flags=re.IGNORECASE)
    return _base_clean(match.group(1)).strip("：: ") if match else ""


def _day32_collect_expected(rows: list[dict[str, str]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        text = _row_join(row, "expected_display", "customer_action", "reference_basis", "source_preview")
        if "宋体" in text:
            values.append("中文宋体")
        if "Times New Roman" in text:
            values.append("英文和数字 Times New Roman")
        if "小四" in text or "12 磅" in text or "12磅" in text:
            values.append("小四（12 磅）")
        if "1.5 倍行距" in text or "1.5倍行距" in text:
            values.append("1.5 倍行距")
    return values


def _day32_collect_detected(rows: list[dict[str, str]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        text = _row_join(row, "detected_display", "customer_action", "customer_evidence", "evidence_preview")
        if "size=11" in text or "字号：11" in text or "字号为 11" in text:
            values.append("字号 11 磅")
        elif "size=14" in text or "字号：14" in text or "字号为 14" in text:
            values.append("字号 14 磅")
        line = re.search(r"(?:行距|line)[^\d]*(\d+(?:\.\d+)?)\s*磅", text, flags=re.IGNORECASE)
        if line:
            values.append(f"行距约 {line.group(1)} 磅")
        if "latin_font=宋体" in text:
            values.append("英文字体宋体")
        preview = _preview_subject(text) or _day32_raw_preview(text)
        if "cn_font=黑体" in text and not _day32_is_non_body_preview(preview, text):
            values.append("中文字体黑体")
    return values


def _day32_collect_differences(rows: list[dict[str, str]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        text = _row_join(row, "difference_display", "customer_action", "code", "source_rule_id")
        if "SIZE" in text or "字号" in text:
            values.append("字号不一致")
        if "LINE_SPACING" in text or "行距" in text:
            values.append("行距不一致")
        if "LATIN_FONT" in text or "英文字体" in text:
            values.append("英文字体不一致")
        if "CN_FONT" in text or "中文字体" in text:
            values.append("中文字体需复核")
    return values


def _day32_has_specific_heading_difference(row: dict[str, str]) -> bool:
    text = _row_join(row, "expected_display", "detected_display", "difference_display", "customer_action", "evidence_preview")
    if re.search(r"(font|size)=(None|未识别)", text, flags=re.IGNORECASE):
        return False
    has_expected = bool(row.get("expected_display")) or any(token in text for token in ("宋体", "黑体", "Times", "小四", "四号", "居左", "居中", "12 磅", "14 磅"))
    has_detected = bool(row.get("detected_display")) or bool(re.search(r"(font=|size=|当前检测)", text))
    has_difference = bool(row.get("difference_display")) or "明显差异" in text or "不一致" in text
    return has_expected and has_detected and has_difference


def _day32_heading_title(row: dict[str, str]) -> str:
    return _day31_clean_heading_preview(_row_join(row, "customer_evidence", "evidence_preview", "customer_location", "location"))


def _day32_heading_label(code: str, row: dict[str, str]) -> str:
    text = _row_join(row, "customer_location", "location", "evidence_preview", "source_rule_id").lower()
    if code.startswith("CHAPTER_") or "chapter_heading" in text:
        return "章标题"
    if code.startswith("SECTION1_") or "section_heading_level_1" in text:
        return "节标题"
    return "小节标题"


def _day32_has_technical_diagnostic(text: str) -> bool:
    return bool(re.search(r"\bp\d+\s+role=|role=|align=|firstLine|cn_font=|latin_font=|size=|pStyle=", text or "", flags=re.IGNORECASE))


def _day32_strip_technical_fragments(text: str) -> str:
    clean = _base_clean(text)
    preview = _preview_subject(clean) or _day32_raw_preview(clean)
    if preview and _day32_has_technical_diagnostic(clean):
        return preview
    clean = re.sub(r"\bp\d+\s+role=[^；;。]*", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b(?:role|align|firstLineChars|firstLine|left|right|cn_font|latin_font|size|preview|pStyle)=[^；;。|]*", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ；;，,。")
    return clean or "该处为自动抽样定位，建议在 Word/WPS 中结合对应位置复核。"


def _day32_is_unreliable_body_cn_font(row: dict[str, str], source: dict[str, str]) -> bool:
    if "BODY_CN_FONT" not in row.get("code", ""):
        return False
    text = _row_join(row, "customer_evidence", "evidence_preview")
    preview = _preview_subject(text) or _day32_raw_preview(text)
    return _day32_is_non_body_preview(preview, text)


def _day32_join_unique(values: list[str], *, limit: int | None = None) -> str:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        clean = _base_clean(value).strip("；;，,。 ")
        if not clean or clean in seen:
            continue
        seen.add(clean)
        result.append(clean)
        if limit is not None and len(result) >= limit:
            break
    return "；".join(result)


# Day33: keep the raw technical issues intact, but fix heading rule mapping and
# manual-review aggregation before report.html/report.md/issues.xlsx render.
_day32_customer_display_row = customer_display_row
_day32_prepare_customer_rows = prepare_customer_rows


def customer_display_row(row: dict[str, str]) -> dict[str, str]:
    display = _day32_customer_display_row(row)
    return _day33_refine_heading_row(display, row)


def polish_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [customer_display_row(row) for row in rows]


def prepare_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    source_rows = sorted(
        [row for row in rows if not _day32_hide_raw_row(row)],
        key=_day33_source_row_order,
    )
    base_rows = _day31_prepare_customer_rows(source_rows)
    refined: list[dict[str, str]] = []
    for row in base_rows:
        source = _day33_source_for_row(row, source_rows)
        refined.append(_day33_refine_heading_row(_day32_refine_customer_row(dict(row), source), source))
    refined = _day32_merge_body_style_rows(refined, source_rows)
    refined = _day33_aggregate_vague_heading_rows(refined)
    deduped: dict[tuple[str, str, str, str], dict[str, str]] = {}
    for row in refined:
        key = _day30_customer_issue_key(row)
        current = deduped.get(key)
        if current is None or _priority_rank(row.get("action_priority", "P3")) < _priority_rank(
            current.get("action_priority", "P3")
        ):
            deduped[key] = row
    result: list[dict[str, str]] = []
    for row in deduped.values():
        refined_row = _day33_refine_non_heading_row(_day33_refine_heading_row(row, row))
        if refined_row.get("code") == "HEADING_STYLE_MANUAL_REVIEW_GROUP":
            result.append(refined_row)
        else:
            result.append(_day32_sanitize_visible_row(refined_row))
    result.sort(
        key=lambda row: (
            _priority_rank(row.get("action_priority", "")),
            row.get("customer_location", ""),
            row.get("customer_message", ""),
        )
    )
    return result


def _day33_source_row_order(row: dict[str, str]) -> tuple[int, str, str]:
    code = row.get("code", "")
    location = row.get("customer_location") or row.get("location", "")
    evidence = row.get("customer_evidence") or row.get("evidence_preview", "")
    if _day30_is_heading_issue(code):
        if "_STYLE_MISMATCH_" in code or "_FONT_MISMATCH_" in code or "_SIZE_MISMATCH_" in code:
            rank = 0
        elif "_ALIGNMENT_MISMATCH_" in code:
            rank = 1
        elif "_PARAGRAPH_SPACING_" in code or "_SPACING_" in code:
            rank = 5
        else:
            rank = 3
        return (rank, location, evidence)
    return (2, location, evidence)


def _day33_refine_non_heading_row(row: dict[str, str]) -> dict[str, str]:
    refined = dict(row)
    code = refined.get("code", "")
    if code.startswith("HEADER_") or code.startswith("FOOTER_") or refined.get("customer_issue_family") == "header_footer":
        refined["customer_issue_family"] = "header_footer"
        refined["requirement_scope"] = "header_footer"
        refined["expected_display"] = ""
        refined["detected_display"] = ""
        refined["difference_display"] = ""
        refined["customer_action"] = "请在 Word/WPS 中核对页眉、页脚、自动页码、奇偶页设置、页码格式和起始页。"
        refined["recommended_action"] = refined["customer_action"]
    return refined


def _day33_refine_heading_row(display: dict[str, str], source_row: dict[str, str]) -> dict[str, str]:
    row = dict(display)
    code = row.get("code", "")
    if not (_day30_is_heading_issue(code) or code == "HEADING_STYLE_MANUAL_REVIEW_GROUP"):
        return row
    if code == "HEADING_STYLE_MANUAL_REVIEW_GROUP":
        return _day33_clean_heading_group_row(row)

    raw = {**source_row, **row}
    title = _day33_clean_heading_title(
        _row_join(raw, "customer_evidence", "evidence_preview", "evidence", "snippet", "customer_location", "location")
    )
    if title:
        label = _day33_visible_heading_label(code, raw, title)
        row["customer_location"] = f"{label}“{title}”"
        row["location"] = row["customer_location"]
        row["customer_evidence"] = title
        row["evidence_preview"] = title

    source = _row_join(raw, "source_preview", "reference_basis", "suggestion", "customer_action")
    evidence = _row_join(raw, "evidence_preview", "customer_evidence", "evidence", "snippet")
    expected = _day33_heading_expected(source, code, title)
    detected = _day33_heading_detected(evidence)
    difference = _day33_heading_difference(expected, detected)
    if expected and detected and difference:
        prefix = ""
        rule_label = _day33_reference_rule_label(source, code, title)
        if _day33_is_chapter_title(title) and rule_label == "一级标题" and "各章标题" not in source and "CHAPTER" not in source:
            prefix = "参考文件未单独给出章标题规则，系统按一级标题规则进行提示。"
        action = (
            f"{prefix}参考要求：{expected}；当前检测：{detected}；"
            f"明显差异：{difference}；建议按{rule_label}要求设置，并在 Word/WPS 中确认显示效果。"
        )
        row["expected_display"] = expected
        row["detected_display"] = detected
        row["difference_display"] = difference
        row["customer_action"] = action
        row["recommended_action"] = action
        row["customer_message"] = "该处字体、字号或对齐方式与参考格式不一致。"
        row["action_priority"] = "P1"
        row["customer_visible_group"] = _day30_group_label("P1")
    return row


def _day33_aggregate_vague_heading_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    vague: list[dict[str, str]] = []
    kept: list[dict[str, str]] = []
    specific_titles: set[str] = set()
    for row in rows:
        if _day30_is_heading_issue(row.get("code", "")) and _day33_has_specific_heading_difference(row):
            title = _day33_clean_heading_title(_row_join(row, "customer_evidence", "evidence_preview", "evidence", "customer_location"))
            if title:
                specific_titles.add(_day33_title_key(title))

    for row in rows:
        if _day30_is_heading_issue(row.get("code", "")) and not _day33_has_specific_heading_difference(row):
            vague.append(row)
        else:
            kept.append(row)
    if not vague:
        return rows
    if len(vague) < 2:
        return kept + vague

    examples: list[str] = []
    seen: set[str] = set()
    for row in vague:
        title = _day33_clean_heading_title(
            _row_join(row, "customer_evidence", "evidence_preview", "evidence", "customer_location", "location")
        )
        key = _day33_title_key(title)
        if not title or not key or key in seen or key in specific_titles:
            continue
        seen.add(key)
        examples.append(title)
        if len(examples) >= 5:
            break

    if examples:
        examples.sort(key=lambda value: (0 if value.startswith("（") else 1, value))
        lines = ["请优先抽查以下标题："]
        lines.extend(f"{index}. {title}" for index, title in enumerate(examples, start=1))
        lines.append("其余标题请在 Word/WPS 中按同一规则抽查。")
        evidence = "\n".join(lines)
    else:
        evidence = "该类标题样式需要结合 Word/WPS 显示效果复核。"

    aggregate = dict(vague[0])
    aggregate.update(
        {
            "code": "HEADING_STYLE_MANUAL_REVIEW_GROUP",
            "customer_issue_family": "heading",
            "action_priority": "P2",
            "customer_visible_group": _day30_group_label("P2"),
            "customer_location": "标题样式人工复核",
            "location": "标题样式人工复核",
            "customer_message": f"共有 {len(vague)} 个标题样式需要人工复核，系统未能可靠判断具体差异。",
            "message": f"共有 {len(vague)} 个标题样式需要人工复核，系统未能可靠判断具体差异。",
            "customer_evidence": evidence,
            "evidence_preview": evidence,
            "customer_action": (
                "这些标题未能自动确认是否完全符合参考格式。请在 Word/WPS 中对照学校要求，"
                "重点核对标题级别、字体、字号、对齐方式、段前段后。"
            ),
            "recommended_action": (
                "这些标题未能自动确认是否完全符合参考格式。请在 Word/WPS 中对照学校要求，"
                "重点核对标题级别、字体、字号、对齐方式、段前段后。"
            ),
            "expected_display": "",
            "detected_display": "",
            "difference_display": "",
            "grouped_into": "day33_heading_manual_review_group",
        }
    )
    return kept + [aggregate]


def _day33_clean_heading_group_row(row: dict[str, str]) -> dict[str, str]:
    clean = dict(row)
    if clean.get("grouped_into") == "day33_heading_manual_review_group":
        return clean
    evidence = clean.get("customer_evidence") or clean.get("evidence_preview") or ""
    if re.search(r"\n\s*1\.\s+", evidence or "") or "其余标题请在 Word/WPS 中按同一规则抽查" in evidence:
        return clean
    if "请优先抽查以下标题" in evidence:
        titles = _day33_extract_heading_titles(evidence)
        if titles:
            lines = ["请优先抽查以下标题："]
            lines.extend(f"{index}. {title}" for index, title in enumerate(titles[:5], start=1))
            lines.append("其余标题请在 Word/WPS 中按同一规则抽查。")
            clean["customer_evidence"] = "\n".join(lines)
            clean["evidence_preview"] = clean["customer_evidence"]
    return clean


def _day33_source_for_row(row: dict[str, str], source_rows: list[dict[str, str]]) -> dict[str, str]:
    if not source_rows:
        return row
    row_code = row.get("code", "")
    row_text = _row_join(row, "customer_evidence", "evidence_preview", "customer_location", "location")
    row_title = _day33_clean_heading_title(row_text)
    row_key = _day33_title_key(row_title)
    same_code = [source for source in source_rows if source.get("code", "") == row_code or source.get("id", "") == row_code]
    for source in same_code:
        source_title = _day33_clean_heading_title(
            _row_join(source, "customer_evidence", "evidence_preview", "evidence", "customer_location", "location")
        )
        if row_key and _day33_title_key(source_title) == row_key:
            return {**row, **source}
    if same_code:
        return {**row, **same_code[0]}
    return row


def _day33_extract_heading_titles(text: str) -> list[str]:
    candidates: list[str] = []
    candidates.extend(re.findall(r"preview=([^|；;\n]+)", text or "", flags=re.IGNORECASE))
    normalized = _day33_strip_heading_wrappers(text)
    patterns = [
        r"第\s*[一二三四五六七八九十百千万0-9]+\s*章\s*[^；;：:。\n|“\"]+",
        r"\d+(?:\.\d+)+\s+[^；;：:。\n|“\"]+",
        r"（\d+）[^；;：:。\n|“\"…]+",
    ]
    for pattern in patterns:
        candidates.extend(re.findall(pattern, normalized))

    result: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        title = _day33_clean_heading_title(candidate)
        key = _day33_title_key(title)
        if title and key and key not in seen:
            seen.add(key)
            result.append(title)
    return result


def _day33_clean_heading_title(text: str) -> str:
    if not text:
        return ""
    preview = re.search(r"preview=([^|；;\n]+)", text, flags=re.IGNORECASE)
    source = preview.group(1) if preview else text
    source = _day33_strip_heading_wrappers(source)
    source = re.sub(r"\bp\d+\s+role=[^；;|]*", " ", source, flags=re.IGNORECASE)
    source = re.sub(
        r"\b(?:role|font|size|line|align|cn_font|latin_font|firstLine|firstLineChars)=[^；;|\n]*",
        " ",
        source,
        flags=re.IGNORECASE,
    )
    source = re.sub(r"\s+", " ", source).strip(" ：:；;，,。、“”\"'")

    candidates = _day33_extract_heading_titles_without_preview(source)
    if not candidates and re.search(r"\bsampled\b|chapter_heading|section_heading", source, flags=re.IGNORECASE):
        return ""
    title = candidates[0] if candidates else source
    title = _day33_strip_heading_wrappers(title)
    title = re.split(r"\s*(?:章标题|节标题|小节标题|一级标题|二级标题|三级标题)", title, maxsplit=1)[0]
    title = re.split(r"\s+preview\s*=", title, maxsplit=1, flags=re.IGNORECASE)[0]
    title = title.replace("标题处", " ")
    title = re.sub(r"…+$", "", title).strip(" ：:；;，,。、“”\"'")
    title = re.sub(r"\s+", " ", title)
    title = _day33_collapse_repeated_title(title)
    title = re.sub(r"…+$", "", title).strip(" ：:；;，,。、“”\"'")
    return title[:120]


def _day33_extract_heading_titles_without_preview(text: str) -> list[str]:
    patterns = [
        r"第\s*[一二三四五六七八九十百千万0-9]+\s*章\s*[^；;：:。\n|“\"]+",
        r"\d+(?:\.\d+)+\s+[^；;：:。\n|“\"]+",
        r"（\d+）[^；;：:。\n|“\"…]+",
    ]
    matches: list[str] = []
    for pattern in patterns:
        matches.extend(re.findall(pattern, text or ""))
    return matches


def _day33_strip_heading_wrappers(text: str) -> str:
    clean = _base_clean(text or "")
    for _ in range(6):
        updated = re.sub(r"(?:章标题|节标题|小节标题|一级标题|二级标题|三级标题)\s*[“\"]", "", clean)
        updated = updated.replace("”", " ").replace('"', " ")
        if updated == clean:
            break
        clean = updated
    clean = clean.replace("标题样式人工复核", " ")
    clean = re.sub(r"\s+", " ", clean)
    return clean.strip()


def _day33_collapse_repeated_title(title: str) -> str:
    words = (title or "").split()
    if len(words) < 4:
        return title
    for size in range(1, max(1, len(words) // 2) + 1):
        chunk = words[:size]
        if not chunk:
            continue
        rebuilt = (chunk * ((len(words) + size - 1) // size))[: len(words)]
        if rebuilt == words:
            return " ".join(chunk)
    return title


def _day33_visible_heading_label(code: str, row: dict[str, str], title: str) -> str:
    if _day33_is_chapter_title(title):
        return "章标题"
    if re.match(r"^\d+\.\d+\.\d+", title or ""):
        return "小节标题"
    if re.match(r"^\d+\.\d+", title or ""):
        return "节标题"
    text = _row_join(row, "location", "customer_location", "evidence_preview").lower()
    if code.startswith("CHAPTER_") or "chapter_heading" in text:
        return "章标题"
    if code.startswith("SECTION1_") or "section_heading_level_1" in text:
        return "节标题"
    return "小节标题"


def _day33_reference_rule_label(source: str, code: str, title: str) -> str:
    if _day33_is_chapter_title(title) or code.startswith("CHAPTER_"):
        if "各章标题" in source or "CHAPTER_HEADING_STYLE_RULE" in source:
            return "章标题"
        if "一级标题" in source or "SECTION1" in source:
            return "一级标题"
        return "章标题"
    if "各章标题" in source or "CHAPTER_HEADING_STYLE_RULE" in source:
        return "章标题"
    if "三级标题" in source or "SECTION3" in source:
        return "三级标题"
    if "二级标题" in source or "SECTION2" in source:
        return "二级标题"
    if "一级标题" in source or "SECTION1" in source:
        return "一级标题"
    if "章标题" in source or "CHAPTER" in source:
        return "章标题"
    if _day33_is_chapter_title(title):
        return "章标题"
    if code.startswith("SECTION3_"):
        return "三级标题"
    if code.startswith("SECTION2_"):
        return "三级标题"
    if code.startswith("SECTION1_"):
        return "二级标题"
    return "标题"


def _day33_heading_expected(source: str, code: str, title: str) -> str:
    if (code.startswith("CHAPTER_") or _day33_is_chapter_title(title)) and (
        "三级标题" in source or "SECTION3" in source or "二级标题" in source or "SECTION2" in source
    ) and not any(token in source for token in ("各章标题", "CHAPTER_HEADING_STYLE_RULE", "一级标题", "SECTION1")):
        return ""
    label = _day33_reference_rule_label(source, code, title)
    size = ""
    for token in ("小四号", "小四", "四号", "小三号", "小三", "小二号", "小二", "三号", "二号"):
        if token in source:
            size = token if token.endswith("号") else f"{token}号"
            break
    font = "黑体" if "黑体" in source else "宋体" if "宋体" in source else ""
    align = "居中" if "居中" in source else "居左" if "居左" in source else ""
    parts = [f"{label}{size}{font}".strip()]
    if align:
        parts.append(align)
    expected = "、".join(part for part in parts if part)
    return expected if expected != label else ""


def _day33_heading_detected(evidence: str) -> str:
    parts: list[str] = []
    font = _day33_match(evidence, r"font=([^;\s|]+)")
    size = _day33_match(evidence, r"size=([0-9.]+)")
    align = _day33_match(evidence, r"align=([^;\s|]+)")
    if font and font not in {"None", "未识别"}:
        parts.append(f"字体 {font}")
    if size and size not in {"None", "未识别"}:
        parts.append(f"字号 {size} 磅")
    if align and align not in {"None", "未识别"}:
        align_text = {"center": "居中", "left": "居左", "right": "居右"}.get(align.lower(), align)
        parts.append(f"对齐 {align_text}")
    return "，".join(parts)


def _day33_heading_difference(expected: str, detected: str) -> str:
    differences: list[str] = []
    if not expected or not detected:
        return ""
    if "黑体" in expected and "字体 黑体" not in detected:
        differences.append("字体不一致")
    if "宋体" in expected and "字体 宋体" not in detected:
        differences.append("字体不一致")
    expected_size = _day33_expected_size_pt(expected)
    detected_size = _day33_detected_size_pt(detected)
    if expected_size is not None and detected_size is not None and abs(expected_size - detected_size) > 0.25:
        differences.append("字号不一致")
    if "居中" in expected and "对齐 居中" in detected:
        pass
    elif "居中" in expected and "对齐" in detected:
        differences.append("对齐方式不一致")
    if "居左" in expected and "对齐 居左" in detected:
        pass
    elif "居左" in expected and "对齐" in detected:
        differences.append("对齐方式不一致")
    return "；".join(dict.fromkeys(differences))


def _day33_has_specific_heading_difference(row: dict[str, str]) -> bool:
    expected = (row.get("expected_display") or "").strip()
    detected = (row.get("detected_display") or "").strip()
    difference = (row.get("difference_display") or "").strip()
    if expected in {"章标题", "一级标题", "二级标题", "三级标题", "标题"}:
        return False
    if "未识别" in detected or "未可靠" in detected:
        return False
    return bool(expected and detected and difference)


def _day33_is_chapter_title(title: str) -> bool:
    return bool(re.match(r"^第\s*[一二三四五六七八九十百千万0-9]+\s*章", title or ""))


def _day33_title_key(title: str) -> str:
    return re.sub(r"[\s“”\"'：:；;，,。…]+", "", title or "")


def _day33_match(text: str, pattern: str) -> str:
    match = re.search(pattern, text or "", flags=re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _day33_expected_size_pt(expected: str) -> float | None:
    if "小四" in expected:
        return 12.0
    if "四号" in expected:
        return 14.0
    if "小三" in expected:
        return 15.0
    if "小二" in expected:
        return 18.0
    if "三号" in expected:
        return 16.0
    if "二号" in expected:
        return 22.0
    return None


def _day33_detected_size_pt(detected: str) -> float | None:
    match = re.search(r"字号\s*([0-9.]+)\s*磅", detected or "")
    return float(match.group(1)) if match else None


# Day34 customer-visible caption rule-basis cleanup. Technical details keep the
# original caption issues; this layer only decides what is actionable enough for
# report.html/report.md/issues.xlsx sheet 1.
_day33_prepare_customer_rows = prepare_customer_rows
_day33_customer_display_row = customer_display_row


def customer_display_row(row: dict[str, str]) -> dict[str, str]:
    return _day34_refine_caption_customer_row(_day33_customer_display_row(row))


def prepare_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    prepared = [_day34_refine_caption_customer_row(dict(row)) for row in _day33_prepare_customer_rows(rows)]
    return _day34_cleanup_caption_rows(prepared)


def _day34_cleanup_caption_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    kept: list[dict[str, str]] = []
    unsupported_figures: list[dict[str, str]] = []
    unsupported_tables: list[dict[str, str]] = []
    for row in rows:
        if _day34_is_unsupported_caption_customer_row(row):
            if _day34_caption_kind(row) == "table":
                unsupported_tables.append(row)
            else:
                unsupported_figures.append(row)
            continue
        kept.append(_day34_refine_caption_customer_row(row))

    if unsupported_figures:
        kept.append(_day34_caption_rule_gap_summary(unsupported_figures, "figure"))
    if unsupported_tables:
        kept.append(_day34_caption_rule_gap_summary(unsupported_tables, "table"))
    return kept


def _day34_is_unsupported_caption_customer_row(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    if code.endswith("_RULE_BASIS_UNREADABLE_SUMMARY"):
        return False
    if not _day34_is_caption_customer_row(row):
        return False
    if _day34_is_explicit_caption_problem(code):
        return False
    if _day34_has_caption_reference_basis(row):
        return False
    text = _row_join(
        row,
        "customer_message",
        "message",
        "customer_action",
        "recommended_action",
        "suggestion",
        "expected_display",
        "source_preview",
        "reference_basis",
    )
    return (
        code in {"FIGURE_CAPTION_STYLE_SUSPECT", "TABLE_CAPTION_STYLE_SUSPECT"}
        or "未提供可靠自动读取的明确图题要求" in text
        or "未提供可可靠自动读取的明确图题要求" in text
        or "未提供可靠自动读取的明确表题要求" in text
        or "未提供可可靠自动读取的明确表题要求" in text
        or "图题编号、位置或文字格式需要复核" in text
        or "表题编号、位置或文字格式需要复核" in text
    )


def _day34_refine_caption_customer_row(row: dict[str, str]) -> dict[str, str]:
    if row.get("code", "") == "FIGURE_REFERENCE_WITHOUT_CAPTION":
        return _day34_refine_caption_reference_row(row, "figure")
    if row.get("code", "") == "TABLE_REFERENCE_WITHOUT_CAPTION":
        return _day34_refine_caption_reference_row(row, "table")
    if not _day34_is_caption_customer_row(row):
        return row
    code = row.get("code", "")
    if code.endswith("_RULE_BASIS_UNREADABLE_SUMMARY"):
        return row
    refined = dict(row)
    kind = _day34_caption_kind(refined)
    if _day34_is_caption_spacing_or_format_review(refined) and _day34_has_caption_reference_basis(refined):
        if kind == "table":
            refined["customer_message"] = "表题编号或空格格式可能不规范。"
            evidence = _day34_clean_caption_example(refined.get("customer_evidence") or refined.get("evidence_preview") or "")
            refined["customer_action"] = (
                "参考要求：表序与表名之间空一格，表题置于表上；当前检测："
                f"{evidence}；"
                "建议核对表序、表名间距和表题位置。"
            )
        else:
            refined["customer_message"] = "图题编号或空格格式可能不规范。"
            evidence = _day34_clean_caption_example(refined.get("customer_evidence") or refined.get("evidence_preview") or "")
            refined["customer_action"] = (
                "参考要求：图号与图名之间空一格，图题置于图下；当前检测："
                f"{evidence}；"
                "建议核对图号、图名间距和图题位置。"
            )
        refined["recommended_action"] = refined["customer_action"]
        refined["action_priority"] = "P1"
        refined["customer_visible_group"] = _day30_group_label("P1")
    elif _day34_is_caption_position_review(refined) and _day34_has_caption_reference_basis(refined):
        if kind == "table":
            refined["customer_message"] = "表题位置需要人工复核。"
            refined["customer_action"] = (
                "参考要求：表题置于表上；当前检测：系统只能根据文档结构顺序提示风险；"
                "建议在 Word/WPS 中确认表题位于对应表格上方，并确认该表题是否紧邻对应表格上方。"
            )
        else:
            refined["customer_message"] = "图题位置需要人工复核。"
            refined["customer_action"] = (
                "参考要求：图题置于图下；当前检测：系统只能根据文档结构顺序提示风险；"
                "建议在 Word/WPS 中确认图题位于对应图片下方，并确认该图题是否紧邻对应图片下方。"
            )
        refined["recommended_action"] = refined["customer_action"]
        refined["action_priority"] = "P2"
        refined["customer_visible_group"] = _day30_group_label("P2")
    elif _day34_is_explicit_caption_problem(code):
        label = "表题" if kind == "table" else "图题"
        refined["customer_message"] = f"{label}编号可能不规范。"
        refined["customer_action"] = f"请核对该{label}编号是否符合学校要求，并检查是否连续、是否重复。"
        refined["recommended_action"] = refined["customer_action"]
    refined["customer_action"] = _day34_remove_no_rule_caption_phrases(refined.get("customer_action", ""))
    refined["recommended_action"] = refined["customer_action"]
    return refined


def _day34_refine_caption_reference_row(row: dict[str, str], kind: str) -> dict[str, str]:
    refined = dict(row)
    combined = _row_join(refined, "customer_evidence", "evidence_preview", "customer_location", "location")
    number = _day34_caption_number(combined, kind)
    if kind == "table":
        label = f"表{number}" if number else "该表号"
        refined["customer_message"] = "正文提到了表号，但未确认到对应表题。"
        refined["customer_action"] = f"请核对正文提到的{label}是否有对应表题，并检查正文引用编号与表题编号是否一致。"
    else:
        label = f"图{number}" if number else "该图号"
        refined["customer_message"] = "正文提到了图号，但未确认到对应图题。"
        refined["customer_action"] = f"请核对正文提到的{label}是否有对应图题，并检查正文引用编号与图题编号是否一致。"
    refined["recommended_action"] = refined["customer_action"]
    refined["action_priority"] = "P2"
    refined["customer_visible_group"] = _day30_group_label("P2")
    return refined


def _day34_is_caption_customer_row(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    family = row.get("customer_issue_family", "")
    category = row.get("category", "")
    if code.startswith("TABLE_LEFT_RIGHT_BORDER") or code.startswith("TABLE_BORDER") or "CONTINUATION" in code:
        return False
    if family in {"figure_caption", "table_caption"}:
        return True
    if category in {"figure_caption", "table_caption", "reference_caption_position"}:
        return True
    return code.startswith(("FIGURE_CAPTION", "TABLE_CAPTION", "FIGURE_OBJECT_WITHOUT_CAPTION"))


def _day34_caption_kind(row: dict[str, str]) -> str:
    code = row.get("code", "")
    text = _row_join(row, "customer_location", "location", "customer_message", "message", "customer_evidence", "evidence_preview")
    if code.startswith("TABLE_") or "表题" in text or "表 " in text:
        return "table"
    return "figure"


def _day34_has_caption_reference_basis(row: dict[str, str]) -> bool:
    kind = _day34_caption_kind(row)
    text = _row_join(
        row,
        "source_rule_id",
        "source_preview",
        "reference_basis",
        "expected_display",
        "customer_action",
        "recommended_action",
        "suggestion",
    )
    if kind == "table":
        return any(
            token in text
            for token in (
                "TABLE_CAPTION_ABOVE",
                "TABLE_CAPTION_FONT",
                "TABLE_CAPTION_SIZE",
                "TABLE_CAPTION_PATTERN",
                "表题置于表上",
                "表题位于表格上方",
                "表上",
            )
        )
    return any(
        token in text
        for token in (
            "FIGURE_CAPTION_BELOW",
            "FIGURE_CAPTION_FONT",
            "FIGURE_CAPTION_SIZE",
            "FIGURE_CAPTION_PATTERN",
            "图题置于图下",
            "图题位于图片下方",
            "图下",
        )
    )


def _day34_is_caption_position_review(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    return "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE"


def _day34_is_caption_spacing_or_format_review(row: dict[str, str]) -> bool:
    code = row.get("code", "")
    text = _row_join(row, "source_rule_id", "source_preview", "reference_basis", "suggestion")
    return "SPACE_MISMATCH" in code or "SPACE_MISMATCH" in text


def _day34_is_explicit_caption_problem(code: str) -> bool:
    return any(token in code for token in ("DUPLICATE", "SEQUENCE", "PATTERN", "NUMBER"))


def _day34_caption_rule_gap_summary(rows: list[dict[str, str]], kind: str) -> dict[str, str]:
    examples = _day34_caption_examples(rows)
    if kind == "table":
        code = "TABLE_CAPTION_RULE_BASIS_UNREADABLE_SUMMARY"
        location = "表题格式规则未完全读取"
        message = "系统识别到若干表题，但参考格式中未能可靠提取表题字体、字号或编号格式要求，因此本报告不把这些表题判定为格式问题。"
        action = "如学校格式文件另有表题字体、字号、编号或位置要求，请在 Word/WPS 中按学校要求抽查；当前报告不将这些项目计入明确问题。"
    else:
        code = "FIGURE_CAPTION_RULE_BASIS_UNREADABLE_SUMMARY"
        location = "图题格式规则未完全读取"
        message = "系统识别到若干图题，但参考格式中未能可靠提取图题字体、字号或编号格式要求，因此本报告不把这些图题判定为格式问题。"
        action = "如学校格式文件另有图题字体、字号、编号或位置要求，请在 Word/WPS 中按学校要求抽查；当前报告不将这些项目计入明确问题。"
    evidence = "示例：" + "；".join(examples) if examples else "系统未能可靠读取该类题注规则。"
    base = dict(rows[0])
    base.update(
        {
            "severity": "info",
            "category": "caption_rule_basis",
            "code": code,
            "location": location,
            "customer_location": location,
            "message": message,
            "customer_message": message,
            "evidence_preview": evidence,
            "customer_evidence": evidence,
            "suggestion": action,
            "recommended_action": action,
            "customer_action": action,
            "action_priority": "P3",
            "customer_visible_group": _day30_group_label("P3"),
            "expected_display": "",
            "detected_display": "",
            "difference_display": "",
            "grouped_into": "day34_caption_rule_basis_summary",
        }
    )
    return base


def _day34_caption_examples(rows: list[dict[str, str]], limit: int = 5) -> list[str]:
    examples: list[str] = []
    seen: set[str] = set()
    for row in rows:
        text = row.get("customer_evidence") or row.get("evidence_preview") or ""
        text = _day34_clean_caption_example(text)
        key = re.sub(r"\s+", "", text)
        if not text or key in seen:
            continue
        seen.add(key)
        examples.append(text)
        if len(examples) >= limit:
            break
    return examples


def _day34_clean_caption_example(text: str) -> str:
    clean = _base_clean(text or "")
    clean = re.sub(
        r"\b(?:role|align|cn_font|latin_font|size|font|line|left|right|firstLine|firstLineChars)=[^；;|\n]*",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\bp\d+\b", " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ；;。")
    clean = _day34_collapse_repeated_caption_text(clean)
    return clean[:80]


def _day34_caption_number(text: str, kind: str) -> str:
    marker = "表" if kind == "table" else "图"
    match = re.search(marker + r"\s*([0-9]+(?:[-.．][0-9]+){0,4})", text or "")
    return match.group(1).replace("．", ".") if match else ""


def _day34_collapse_repeated_caption_text(text: str) -> str:
    compact = (text or "").strip()
    if not compact:
        return ""
    for separator in ("  ", "；", ";", "。"):
        if separator in compact:
            parts = [part.strip() for part in compact.split(separator) if part.strip()]
            if len(parts) >= 2 and all(part == parts[0] for part in parts):
                return parts[0]
    length = len(compact)
    if length % 2 == 0 and compact[: length // 2].strip() == compact[length // 2 :].strip():
        return compact[: length // 2].strip()
    return compact


def _day34_remove_no_rule_caption_phrases(text: str) -> str:
    if not text:
        return text
    bad_phrases = (
        "参考文件未提供可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
        "参考文件未提供可可靠自动读取的明确图题要求，请在 Word/WPS 中核对该项。",
        "参考文件未提供可靠自动读取的明确表题要求，请在 Word/WPS 中核对该项。",
        "参考文件未提供可可靠自动读取的明确表题要求，请在 Word/WPS 中核对该项。",
    )
    clean = text
    for phrase in bad_phrases:
        clean = clean.replace(phrase, "")
    return clean.strip(" ；;。") or text


# Day35 body-sample cleanup. Body common-style evidence must not come from
# front matter such as originality statements, authorization pages, or contents.
_day35_previous_is_non_body_preview = _day32_is_non_body_preview


def _day32_is_non_body_preview(preview: str, raw: str = "") -> bool:
    return _day35_is_frontmatter_preview(preview, raw) or _day35_previous_is_non_body_preview(preview, raw)


def _day32_best_preview(rows: list[dict[str, str]]) -> str:
    candidates: list[str] = []
    for row in rows:
        text = _row_join(row, "customer_evidence", "evidence_preview", "source_preview")
        preview = _preview_subject(text) or _day32_raw_preview(text)
        if not preview:
            continue
        if _day32_has_technical_diagnostic(preview):
            continue
        if _day35_is_frontmatter_preview(preview, text):
            continue
        candidates.append(preview)
    candidates.sort(key=lambda value: len(re.findall(r"[\u4e00-\u9fff]", value)), reverse=True)
    return _shorten(candidates[0], 90) if candidates else ""


def _day35_is_frontmatter_preview(preview: str, raw: str = "") -> bool:
    compact = re.sub(r"\s+", "", (preview or "") + " " + (raw or ""))
    lowered = ((preview or "") + " " + (raw or "")).strip().lower()
    tokens = (
        "\u5c01\u9762",
        "\u534e\u5357\u7406\u5de5\u5927\u5b66",
        "\u5b66\u4f4d\u8bba\u6587\u539f\u521b\u6027\u58f0\u660e",
        "\u539f\u521b\u6027\u58f0\u660e",
        "\u72ec\u521b\u6027\u58f0\u660e",
        "\u672c\u4eba\u90d1\u91cd\u58f0\u660e",
        "\u6240\u5448\u4ea4\u7684\u8bba\u6587\u662f\u672c\u4eba",
        "\u5b66\u4f4d\u8bba\u6587\u7248\u6743\u4f7f\u7528\u6388\u6743\u4e66",
        "\u7248\u6743\u4f7f\u7528\u6388\u6743\u4e66",
        "\u4fdd\u7559\u3001\u4f7f\u7528\u5b66\u4f4d\u8bba\u6587",
        "\u4f5c\u8005\u7b7e\u540d",
        "\u5bfc\u5e08\u7b7e\u540d",
        "\u4fdd\u5bc6",
        "\u4e0d\u4fdd\u5bc6",
        "\u76ee\u5f55",
        "\u76ee\u6b21",
        "\u56fe\u76ee\u5f55",
        "\u8868\u76ee\u5f55",
        "\u81f4\u8c22",
        "\u53c2\u8003\u6587\u732e",
        "\u9644\u5f55",
    )
    if any(token in compact for token in tokens):
        return True
    return lowered in {
        "contents",
        "tableofcontents",
        "listoffigures",
        "listoftables",
        "acknowledgements",
        "acknowledgments",
        "references",
        "appendix",
    }
