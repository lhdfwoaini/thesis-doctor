from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from thesis_doctor.docx_reader import make_preview, read_docx_snapshot
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile, StyleObservation
from thesis_doctor.style_extractor import extract_docx_style_profile, is_a4_page
from thesis_doctor.word_units import chinese_font_size_to_pt, twips_to_mm


KIND_NORMATIVE = "normative_spec"
KIND_TEMPLATE = "template_sample"
KIND_MIXED = "mixed"
KIND_UNKNOWN = "unknown"

CHECK_AUTO = "auto"
CHECK_PARTIAL = "partial"
CHECK_MANUAL = "manual"
CHECK_UNSUPPORTED = "unsupported"


def build_reference_profile(path: Path, *, source_type: str = "auto") -> ReferenceProfile:
    snapshot = read_docx_snapshot(path)
    style_profile = extract_docx_style_profile(path)
    paragraphs = [p.text_for_checks for p in snapshot.paragraphs if p.text_for_checks]
    kind, kind_confidence, kind_reasons = _resolve_reference_kind(
        source_type,
        paragraphs,
        snapshot.heading_candidate_count,
    )

    profile = ReferenceProfile(
        source_file=path.name,
        source_type=_legacy_source_type(kind),
        reference_kind=kind,
        reference_kind_confidence=kind_confidence,
        reference_kind_reasons=kind_reasons,
    )
    profile.rules.extend(_extract_text_rules(paragraphs))
    _append_style_inferred_rules(profile, style_profile)
    _append_style_observations(profile, style_profile)

    profile.warnings.extend(style_profile.warnings)
    if not profile.rules:
        profile.warnings.append("No explicit reference format rules were extracted.")
    return profile


def _extract_text_rules(paragraphs: list[str]) -> list[FormatRule]:
    rules: list[FormatRule] = []
    for index, text in enumerate(paragraphs, start=1):
        compact = re.sub(r"\s+", "", text)
        preview = make_preview(text, max_chars=120)

        if _mentions_a4(text):
            rules.append(
                _rule(
                    "PAGE_SIZE_A4",
                    "page_setup",
                    "page_size",
                    {"page_size": "A4", "width_mm": 210, "height_mm": 297},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_25mm_margins(text):
            rules.append(
                _rule(
                    "PAGE_MARGIN_25MM",
                    "page_setup",
                    "margins",
                    {"top_mm": 25, "bottom_mm": 25, "left_mm": 25, "right_mm": 25},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_header_margin_15mm(text):
            rules.append(
                _rule(
                    "PAGE_HEADER_MARGIN_15MM",
                    "page_setup",
                    "header_margin",
                    {"header_mm": 15},
                    preview,
                    index,
                    confidence=0.75,
                    checkability=CHECK_PARTIAL,
                    limitations=["Current comparison reports this as a manual review item."],
                )
            )

        if _mentions_footer_margin_15mm(text):
            rules.append(
                _rule(
                    "PAGE_FOOTER_MARGIN_15MM",
                    "page_setup",
                    "footer_margin",
                    {"footer_mm": 15},
                    preview,
                    index,
                    confidence=0.75,
                    checkability=CHECK_PARTIAL,
                    limitations=["Current comparison reports this as a manual review item."],
                )
            )

        rules.extend(_extract_header_footer_rules(text, preview, index))

        if _body_font_songti(text):
            rules.append(
                _rule(
                    "BODY_FONT_SONGTI",
                    "body_style",
                    "body_font",
                    {"font_family_cn": "宋体", "font_family_candidates": ["宋体", "SimSun", "瀹嬩綋"]},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                )
            )

        if _body_latin_font_times(text):
            rules.append(
                _rule(
                    "BODY_LATIN_FONT_TIMES_NEW_ROMAN",
                    "body_style",
                    "body_latin_font",
                    {"font_family_latin": "Times New Roman", "font_family_candidates": ["Times New Roman"]},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["ASCII/hAnsi font inheritance and WPS compatibility may require manual review."],
                )
            )

        if _body_size_xiaosi(text):
            rules.append(
                _rule(
                    "BODY_SIZE_XIAOSI",
                    "body_style",
                    "body_size",
                    {"font_size_cn": "小四", "font_size_pt": 12.0},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                )
            )

        if _mentions_body_justify(text):
            rules.append(
                _rule(
                    "BODY_ALIGNMENT_JUSTIFY",
                    "body_style",
                    "body_alignment",
                    {"alignment": "justify", "accepted_values": ["both", "justify", "distribute"]},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["Paragraph alignment is inferred from docx XML and style inheritance; verify visually in Word/WPS."],
                )
            )

        if _mentions_first_line_indent_2chars(text):
            rules.append(
                _rule(
                    "BODY_FIRST_LINE_INDENT_2CHARS",
                    "body_style",
                    "first_line_indent",
                    {"first_line_chars": 200, "description": "首行缩进 2 字符"},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["Word stores character indentation in different units; final layout should be reviewed in Word/WPS."],
                )
            )

        if _mentions_left_right_indent_zero(text):
            rules.append(
                _rule(
                    "BODY_LEFT_RIGHT_INDENT_ZERO",
                    "body_style",
                    "left_right_indent",
                    {"left_twips": 0, "right_twips": 0},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["Direct paragraph and inherited style indentation are checked; rendered layout remains manual review."],
                )
            )

        if _mentions_line_spacing_1_5(text):
            rules.append(
                _rule(
                    "BODY_LINE_SPACING_1_5",
                    "body_style",
                    "line_spacing",
                    {"line_spacing": 1.5, "line_spacing_twips": 360},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                )
            )

        if _mentions_paragraph_spacing_zero(text):
            rules.append(
                _rule(
                    "BODY_PARAGRAPH_SPACING_ZERO",
                    "body_style",
                    "paragraph_spacing",
                    {"before_twips": 0, "after_twips": 0},
                    preview,
                    index,
                    confidence=0.7,
                    checkability=CHECK_PARTIAL,
                )
            )

        rules.extend(_extract_heading_style_rules(text, preview, index))
        heading_spacing_rule = _extract_heading_spacing_rule(text, preview, index)
        if heading_spacing_rule:
            rules.append(heading_spacing_rule)
        heading_text_rule = _extract_heading_text_rule(text, preview, index)
        if heading_text_rule:
            rules.append(heading_text_rule)

        if _mentions_section_order(text):
            sections = _extract_sections(text)
            if sections:
                rules.append(
                    _rule(
                        "REQUIRED_SECTION_ORDER",
                        "structure",
                        "section_order",
                        {"sections": [{"name": section, "requirement": "required"} for section in sections]},
                        preview,
                        index,
                        confidence=0.75,
                        checkability=CHECK_PARTIAL,
                    )
                )

        if _mentions_keywords(text) and re.search(r"3\s*[-至到]\s*5|3-5", text):
            rules.append(
                _rule(
                    "KEYWORDS_COUNT_3_TO_5",
                    "abstract_keywords",
                    "keywords_count",
                    {"min": 3, "max": 5},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_keywords(text) and _contains_any(text, ("分号", "semicolon", "鍒嗗彿", ";", "；")):
            rules.append(
                _rule(
                    "KEYWORDS_SEPARATOR_SEMICOLON",
                    "abstract_keywords",
                    "keywords_separator",
                    {"separator": "semicolon"},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_keywords_no_end_punctuation(text):
            rules.append(
                _rule(
                    "KEYWORDS_END_PUNCTUATION_FORBIDDEN",
                    "abstract_keywords",
                    "keywords_end_punctuation",
                    {"allow_end_punctuation": False},
                    preview,
                    index,
                    confidence=0.8,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_figure_below(text):
            rules.append(
                _rule(
                    "FIGURE_CAPTION_BELOW",
                    "figure_caption",
                    "figure_caption_position",
                    {"position": "below"},
                    preview,
                    index,
                    confidence=0.75,
                    checkability=CHECK_PARTIAL,
                    limitations=["Current version infers position from text order only."],
                )
            )

        caption_rules = _extract_caption_typography_rules(text, preview, index)
        rules.extend(caption_rules)

        if _mentions_figure_pattern(text):
            rules.append(
                _rule(
                    "FIGURE_CAPTION_PATTERN_CHAPTER",
                    "figure_caption",
                    "figure_caption_pattern",
                    {"pattern": "图 1-1", "numbering": "chapter"},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_table_above(text):
            rules.append(
                _rule(
                    "TABLE_CAPTION_ABOVE",
                    "table_caption",
                    "table_caption_position",
                    {"position": "above"},
                    preview,
                    index,
                    confidence=0.75,
                    checkability=CHECK_PARTIAL,
                    limitations=["Current version infers position from text order only."],
                )
            )

        if _mentions_table_no_left_right_border(text):
            rules.append(
                _rule(
                    "TABLE_LEFT_RIGHT_BORDER_FORBIDDEN",
                    "table_border",
                    "left_right_border",
                    {"allow_left_right_border": False},
                    preview,
                    index,
                    confidence=0.75,
                    checkability=CHECK_PARTIAL,
                    limitations=["Only explicit table left/right border settings in docx XML can be checked automatically."],
                )
            )

        if _mentions_table_continuation(text):
            rules.append(
                _rule(
                    "TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE",
                    "table_caption",
                    "table_continuation",
                    {"requires_continuation_marker": True},
                    preview,
                    index,
                    confidence=0.65,
                    checkability=CHECK_MANUAL,
                    limitations=["Cross-page table continuation depends on rendered pagination and requires manual review."],
                )
            )

        if _mentions_table_pattern(text):
            rules.append(
                _rule(
                    "TABLE_CAPTION_PATTERN_CHAPTER",
                    "table_caption",
                    "table_caption_pattern",
                    {"pattern": "表 1-1", "numbering": "chapter"},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_formula_pattern(text):
            rules.append(
                _rule(
                    "FORMULA_NUMBER_PATTERN_CHAPTER",
                    "formula",
                    "formula_number_pattern",
                    {"pattern": "(1-1)", "numbering": "chapter"},
                    preview,
                    index,
                    confidence=0.7,
                    checkability=CHECK_UNSUPPORTED,
                    limitations=["Formula object parsing is not implemented in this version."],
                )
            )

        if re.search(r"GB/?T?\s*7714|GB7714|GB/T\s*7714", text, re.IGNORECASE):
            rules.append(
                _rule(
                    "REFERENCE_STYLE_GB7714",
                    "references",
                    "reference_style",
                    {"style": "GB/T 7714"},
                    preview,
                    index,
                    confidence=0.85,
                    checkability=CHECK_MANUAL,
                    limitations=["This tool does not verify reference authenticity or full bibliographic correctness."],
                )
            )

        if re.search(r"\[\s*(J|M|D|C|P|S|N|R|DB/OL)\s*\]", compact, re.IGNORECASE):
            rules.append(
                _rule(
                    "REFERENCE_TYPE_MARK_REQUIRED",
                    "references",
                    "reference_type_mark",
                    {"allowed_marks": ["J", "M", "D", "C", "P", "S", "N", "R", "DB/OL"]},
                    preview,
                    index,
                    checkability=CHECK_AUTO,
                )
            )

        if _mentions_manual_review_rule(text):
            rules.append(
                _rule(
                    "REFERENCE_RULE_MANUAL_ONLY",
                    "manual_review",
                    "manual_review_item",
                    {"item": "manual review required"},
                    preview,
                    index,
                    confidence=0.65,
                    checkability=CHECK_MANUAL,
                    limitations=["Physical submission or signature rules require human review."],
                )
            )
    return _dedupe_rules(rules)


def _append_style_inferred_rules(profile: ReferenceProfile, style_profile) -> None:
    if is_a4_page(style_profile) and not _has_rule(profile.rules, "PAGE_SIZE_A4"):
        profile.rules.append(
            _rule(
                "PAGE_SIZE_A4",
                "page_setup",
                "page_size",
                {"page_size": "A4", "width_mm": 210, "height_mm": 297},
                "reference document page size is close to A4",
                None,
                confidence=0.7,
                source_type="style_inference",
                checkability=CHECK_AUTO,
            )
        )
    if style_profile.margins_twips and not _has_rule(profile.rules, "PAGE_MARGIN_25MM"):
        margins_mm = {f"{side}_mm": round(twips_to_mm(value), 1) for side, value in style_profile.margins_twips.items()}
        profile.rules.append(
            _rule(
                "PAGE_MARGIN_FROM_STYLE",
                "page_setup",
                "margins",
                margins_mm,
                "reference document margins inferred from Word section properties",
                None,
                confidence=0.65,
                source_type="style_inference",
                checkability=CHECK_AUTO,
            )
        )


def _append_style_observations(profile: ReferenceProfile, style_profile) -> None:
    if style_profile.margins_twips:
        profile.style_observations.append(
            StyleObservation("page", "margins_twips", str(style_profile.margins_twips), "style_inference")
        )
    if style_profile.header_footer_snapshot:
        profile.style_observations.append(
            StyleObservation(
                "page",
                "header_footer_snapshot",
                str(style_profile.header_footer_snapshot.to_summary()),
                "xml_structure",
            )
        )
    if style_profile.layout_snapshot:
        profile.style_observations.append(
            StyleObservation(
                "layout",
                "block_and_table_snapshot",
                str(style_profile.layout_snapshot.to_summary()),
                "xml_structure",
            )
        )
    if style_profile.body_font:
        profile.style_observations.append(
            StyleObservation("body", "font", style_profile.body_font, "style_inference")
        )
    if style_profile.body_size_half_points:
        profile.style_observations.append(
            StyleObservation("body", "size_half_points", str(style_profile.body_size_half_points), "style_inference")
        )
    if style_profile.body_line_spacing_twips:
        profile.style_observations.append(
            StyleObservation("body", "line_spacing_twips", str(style_profile.body_line_spacing_twips), "style_inference")
        )
    if style_profile.paragraph_styles:
        profile.style_observations.append(
            StyleObservation(
                "styles",
                "effective_paragraph_styles",
                str(len(style_profile.paragraph_styles)),
                "style_inheritance",
            )
        )


def _resolve_reference_kind(
    requested: str,
    paragraphs: list[str],
    heading_count: int,
) -> tuple[str, float, list[str]]:
    requested = _normalize_requested_kind(requested)
    if requested != "auto":
        return requested, 1.0, ["Reference kind was provided by CLI option."]

    text = "\n".join(paragraphs)
    normative_hits = _keyword_hits(
        text,
        (
            "格式要求",
            "撰写规范",
            "书写规范",
            "页面设置",
            "页边距",
            "字体",
            "字号",
            "图题",
            "表题",
            "参考文献",
            "鏍煎紡瑕佹眰",
            "椤佃竟璺",
            "瀛椾綋",
            "瀛楀彿",
            "鍥惧彿",
            "琛ㄥ簭",
            "鍙傝€冩枃鐚",
        ),
    )
    template_hits = _keyword_hits(
        text,
        (
            "论文题目",
            "作者姓名",
            "指导教师",
            "所在学院",
            "摘要",
            "目录",
            "封面",
            "璁烘枃棰樼洰",
            "浣滆€呭鍚",
            "鎸囧鏁欏笀",
            "鎽樿",
            "鐩綍",
        ),
    )
    attachment_hits = _keyword_hits(text, ("附件", "提名页", "闄勪欢", "鎻愬悕椤"))

    reasons: list[str] = []
    if normative_hits:
        reasons.append(f"Detected normative rule terms: {', '.join(normative_hits[:5])}")
    if template_hits or heading_count:
        reasons.append("Detected template-like placeholders or heading structure.")
    if attachment_hits:
        reasons.append(f"Detected attachment/sample markers: {', '.join(attachment_hits[:3])}")

    if normative_hits and (template_hits or attachment_hits or heading_count >= 3):
        return KIND_MIXED, min(0.95, 0.65 + 0.04 * len(normative_hits)), reasons
    if normative_hits:
        return KIND_NORMATIVE, min(0.95, 0.55 + 0.05 * len(normative_hits)), reasons
    if template_hits or heading_count:
        return KIND_TEMPLATE, 0.65, reasons or ["Detected template-like document structure."]
    return KIND_UNKNOWN, 0.3, ["Not enough textual or style evidence to classify reference format."]


def _normalize_requested_kind(requested: str) -> str:
    aliases = {
        "specification": KIND_NORMATIVE,
        "normative_spec": KIND_NORMATIVE,
        "sample_template": KIND_TEMPLATE,
        "template_sample": KIND_TEMPLATE,
        "mixed": KIND_MIXED,
        "unknown": KIND_UNKNOWN,
        "auto": "auto",
    }
    return aliases.get(requested, requested)


def _legacy_source_type(kind: str) -> str:
    if kind == KIND_NORMATIVE:
        return "specification"
    if kind == KIND_TEMPLATE:
        return "sample_template"
    return kind


def _rule(
    code: str,
    category: str,
    target: str,
    expected: Any,
    preview: str,
    paragraph_index: int | None,
    *,
    confidence: float = 0.9,
    source_type: str = "normative_text",
    checkability: str = CHECK_AUTO,
    limitations: list[str] | None = None,
) -> FormatRule:
    return FormatRule(
        code=code,
        category=category,
        target=target,
        expected=expected,
        confidence=confidence,
        source=source_type,
        source_type=source_type,
        source_preview=preview[:120],
        source_paragraph_index=paragraph_index,
        checkability=checkability,
        limitations=limitations or [],
    )


def _dedupe_rules(rules: list[FormatRule]) -> list[FormatRule]:
    seen: set[tuple[str, str]] = set()
    deduped: list[FormatRule] = []
    for rule in rules:
        key = (rule.code, rule.target)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(rule)
    return deduped


def _has_rule(rules: list[FormatRule], code: str) -> bool:
    return any(rule.code == code for rule in rules)


def _mentions_a4(text: str) -> bool:
    return bool(re.search(r"\bA4\b|210\s*[x×脳]\s*297\s*mm", text, re.IGNORECASE))


def _mentions_25mm_margins(text: str) -> bool:
    has_margin_word = _contains_any(text, ("页边距", "边距", "上、下、左、右", "椤佃竟璺", "杈硅窛"))
    return has_margin_word and bool(re.search(r"25\s*mm", text, re.IGNORECASE))


def _mentions_header_margin_15mm(text: str) -> bool:
    return _contains_any(text, ("页眉", "header", "椤电湁")) and bool(re.search(r"15\s*mm", text, re.IGNORECASE))


def _mentions_footer_margin_15mm(text: str) -> bool:
    return _contains_any(text, ("页脚", "footer", "椤佃剼")) and bool(re.search(r"15\s*mm", text, re.IGNORECASE))


def _extract_header_footer_rules(text: str, preview: str, index: int) -> list[FormatRule]:
    rules: list[FormatRule] = []
    if _mentions_header_footer_rule(text):
        rules.append(
            _rule(
                "HEADER_FOOTER_RULE_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "header_footer_rule",
                {"requires_header_footer_review": True},
                preview,
                index,
                confidence=0.7,
                checkability=CHECK_MANUAL,
                limitations=["Header/footer visual content and section start require manual review in Word/WPS."],
            )
        )
    if _mentions_odd_even_header_rule(text):
        rules.append(
            _rule(
                "ODD_EVEN_HEADER_RULE_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "odd_even_headers",
                {"requires_odd_even_headers": True},
                preview,
                index,
                confidence=0.7,
                checkability=CHECK_MANUAL,
                limitations=["Odd/even header behavior can be detected structurally, but the actual text needs manual review."],
            )
        )
    if _mentions_header_line_rule(text):
        rules.append(
            _rule(
                "HEADER_LINE_RULE_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "header_line",
                {"requires_header_line": True},
                preview,
                index,
                confidence=0.65,
                checkability=CHECK_MANUAL,
                limitations=["Header line thickness and visual placement are not safely judged by the lightweight XML parser."],
            )
        )
    if _mentions_page_number_rule(text):
        rules.append(
            _rule(
                "PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "page_number_position",
                {"position": "footer_center"},
                preview,
                index,
                confidence=0.75,
                checkability=CHECK_MANUAL,
                limitations=["The checker can detect PAGE fields, but final page-number position requires Word/WPS review."],
            )
        )
    if _mentions_front_matter_roman_rule(text):
        rules.append(
            _rule(
                "FRONT_MATTER_ROMAN_PAGE_NUMBER_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "front_matter_page_numbers",
                {"format": "roman"},
                preview,
                index,
                confidence=0.65,
                checkability=CHECK_MANUAL,
                limitations=["Front-matter pagination depends on sections and rendered pages; review manually."],
            )
        )
    if _mentions_body_page_start_rule(text):
        rules.append(
            _rule(
                "BODY_PAGE_NUMBER_START_MANUAL_REVIEW_BY_REFERENCE",
                "page_setup",
                "body_page_number_start",
                {"format": "arabic", "starts_from_body": True},
                preview,
                index,
                confidence=0.65,
                checkability=CHECK_MANUAL,
                limitations=["Body page-number start depends on section breaks and rendered pages; review manually."],
            )
        )
    return rules


def _mentions_header_footer_rule(text: str) -> bool:
    lowered = text.lower()
    return (
        "header" in lowered
        or "footer" in lowered
        or _contains_any(text, ("页眉", "页脚", "椤电湁", "椤佃剼"))
    )


def _mentions_odd_even_header_rule(text: str) -> bool:
    lowered = text.lower()
    return "odd and even" in lowered or _contains_any(text, ("奇偶", "奇数页", "偶数页"))


def _mentions_header_line_rule(text: str) -> bool:
    lowered = text.lower()
    return ("header" in lowered and "line" in lowered) or _contains_any(text, ("页眉线", "横线", "实线", "1.5磅", "1.5 磅"))


def _mentions_page_number_rule(text: str) -> bool:
    lowered = text.lower()
    return (
        "page number" in lowered
        or "page numbers" in lowered
        or _contains_any(text, ("页码", "頁碼", "页脚居中", "页脚", "连续码", "编码"))
    )


def _mentions_front_matter_roman_rule(text: str) -> bool:
    lowered = text.lower()
    return (
        "front matter" in lowered
        or "roman" in lowered
        or _contains_any(text, ("罗马",))
        or (_contains_any(text, ("摘要", "目录", "图表清单")) and _mentions_page_number_rule(text))
    )


def _mentions_body_page_start_rule(text: str) -> bool:
    lowered = text.lower()
    return ("body" in lowered or _contains_any(text, ("正文", "主体"))) and _mentions_page_number_rule(text)


def _body_font_songti(text: str) -> bool:
    return _contains_any(text, ("正文", "姝ｆ枃")) and _contains_any(text, ("宋体", "瀹嬩綋", "畫浣"))


def _body_latin_font_times(text: str) -> bool:
    lowered = text.lower()
    has_times = "times new roman" in lowered
    has_latin_target = _contains_any(text, ("英文", "数字", "字母", "符号", "英文字母", "数字和字母"))
    return has_times and has_latin_target


def _body_size_xiaosi(text: str) -> bool:
    return _contains_any(text, ("正文", "姝ｆ枃")) and _contains_any(text, ("小四", "小四号", "灏忓洓"))


def _mentions_body_justify(text: str) -> bool:
    compact = re.sub(r"\s+", "", text)
    return "两端对齐" in compact and (
        "正文" in compact or "段落" in compact or "正文两端对齐" in compact or compact == "两端对齐"
    )


def _mentions_first_line_indent_2chars(text: str) -> bool:
    compact = re.sub(r"\s+", "", text)
    if "首行缩进" not in compact:
        return False
    return bool(re.search(r"首行缩进(?:2|两|二)(?:个)?(?:字符|汉字)?", compact)) or "正文首行缩进" in compact or "段落首行缩进" in compact


def _mentions_left_right_indent_zero(text: str) -> bool:
    compact = re.sub(r"\s+", "", text)
    return "左右缩进" in compact and ("为0" in compact or "0" in compact)


def _extract_caption_typography_rules(text: str, preview: str, index: int) -> list[FormatRule]:
    compact = re.sub(r"\s+", "", text)
    targets: list[str] = []
    if _contains_any(compact, ("图题", "图名")):
        targets.append("figure")
    if _contains_any(compact, ("表题", "表名")):
        targets.append("table")
    if _contains_any(compact, ("图表标题", "图题/表题", "图名/表名")):
        targets.extend(["figure", "table"])
    if not targets:
        return []

    rules: list[FormatRule] = []
    unique_targets = sorted(set(targets))
    has_songti = _contains_any(text, ("宋体", "瀹嬩綋", "畫浣"))
    size_name = _extract_cn_size_name(text)
    size_pt = chinese_font_size_to_pt(size_name) if size_name else None
    for target in unique_targets:
        label = "FIGURE_CAPTION" if target == "figure" else "TABLE_CAPTION"
        category = "figure_caption" if target == "figure" else "table_caption"
        if has_songti:
            rules.append(
                _rule(
                    f"{label}_FONT_SONGTI",
                    category,
                    f"{target}_caption_font",
                    {"font_family_cn": "宋体", "font_family_candidates": ["宋体", "SimSun", "瀹嬩綋"]},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["Caption font is checked from paragraph effective style; mixed runs may require manual review."],
                )
            )
        if size_name and size_pt is not None:
            rules.append(
                _rule(
                    f"{label}_SIZE_{_size_code_suffix(size_name)}",
                    category,
                    f"{target}_caption_size",
                    {"font_size_cn": size_name, "font_size_pt": size_pt},
                    preview,
                    index,
                    checkability=CHECK_PARTIAL,
                    limitations=["Caption size is checked from paragraph effective style; mixed runs may require manual review."],
                )
            )
    return rules


def _extract_cn_size_name(text: str) -> str | None:
    for name in ("小四", "五号", "四号", "小三", "小二", "二号"):
        if name in text:
            return name
    return None


def _size_code_suffix(size_name: str) -> str:
    return {
        "小四": "XIAOSI",
        "五号": "WUHAO",
        "四号": "SIHAO",
        "小三": "XIAOSAN",
        "小二": "XIAOER",
        "二号": "ERHAO",
    }.get(size_name, "CN_SIZE")


def _mentions_line_spacing_1_5(text: str) -> bool:
    return "1.5" in text and _contains_any(text, ("行距", "倍行距", "琛岃窛", "鍊嶈"))


def _mentions_paragraph_spacing_zero(text: str) -> bool:
    has_spacing_words = _contains_any(text, ("段前", "段后", "娈靛墠", "娈靛悗"))
    has_zero_words = _contains_any(text, ("无", "0", "鏃", "无空行"))
    return has_spacing_words and has_zero_words


def _mentions_section_order(text: str) -> bool:
    return _contains_any(text, ("结构顺序", "论文结构", "缁撴瀯椤哄簭", "璁烘枃缁撴瀯"))


def _extract_heading_style_rules(text: str, preview: str, index: int) -> list[FormatRule]:
    compact = re.sub(r"\s+", "", text)
    specs = [
        ("论文题目", "THESIS_TITLE_STYLE_RULE", "thesis_title", 22.0, "二号", "center"),
        ("各章标题", "CHAPTER_HEADING_STYLE_RULE", "chapter_heading", 18.0, "小二", "center"),
        ("各节一级标题", "SECTION1_HEADING_STYLE_RULE", "section_heading_level_1", 15.0, "小三", "left"),
        ("各节二级标题", "SECTION2_HEADING_STYLE_RULE", "section_heading_level_2", 14.0, "四号", "left"),
        ("各节三级标题", "SECTION3_HEADING_STYLE_RULE", "section_heading_level_3", 12.0, "小四", "left"),
        ("条、款、项标题", "CLAUSE_HEADING_STYLE_RULE", "clause_heading", 12.0, "小四", "left"),
    ]
    rules: list[FormatRule] = []
    for label, code, role, size_pt, cn_size, default_alignment in specs:
        if label not in compact or "黑体" not in compact:
            continue
        alignment = "center" if "居中" in compact else "left" if "居左" in compact else default_alignment
        rules.append(
            _rule(
                code,
                "heading_style",
                role,
                {
                    "role": role,
                    "font_family_cn": "黑体",
                    "font_family_candidates": ["黑体", "SimHei", "Heiti"],
                    "font_size_cn": cn_size,
                    "font_size_pt": size_pt,
                    "alignment": alignment,
                },
                preview,
                index,
                confidence=0.9,
                checkability=CHECK_PARTIAL,
                limitations=["Heading role detection and Word style inheritance are heuristic; review final layout in Word/WPS."],
            )
        )
    return rules


def _extract_heading_spacing_rule(text: str, preview: str, index: int) -> FormatRule | None:
    compact = re.sub(r"\s+", "", text)
    if not ("标题" in compact and "单倍行距" in compact):
        return None
    return _rule(
        "HEADING_SPACING_RULE",
        "heading_style",
        "heading_spacing",
        {
            "roles": [
                "chapter_heading",
                "section_heading_level_1",
                "section_heading_level_2",
                "section_heading_level_3",
                "clause_heading",
            ],
            "line_spacing": 1.0,
            "spacing_before_pt": 6.0,
            "spacing_after_pt": 6.0,
        },
        preview,
        index,
        confidence=0.8,
        checkability=CHECK_PARTIAL,
        limitations=["0.5 line spacing is approximated as 6pt before/after spacing for sampled paragraphs."],
    )


def _extract_heading_text_rule(text: str, preview: str, index: int) -> FormatRule | None:
    compact = re.sub(r"\s+", "", text)
    if not ("标题" in compact and ("15字" in compact or "15个字" in compact or "不得使用标点" in compact)):
        return None
    return _rule(
        "HEADING_TEXT_RULE",
        "heading_style",
        "heading_text",
        {"max_chars": 15, "forbid_end_punctuation": True},
        preview,
        index,
        confidence=0.75,
        checkability=CHECK_PARTIAL,
        limitations=["Heading length and punctuation checks are heuristic and should be reviewed manually."],
    )


def _mentions_keywords(text: str) -> bool:
    return _contains_any(text, ("关键词", "鍏抽敭璇"))


def _mentions_keywords_no_end_punctuation(text: str) -> bool:
    if not _mentions_keywords(text):
        return False
    return _contains_any(text, ("不加标点", "不打标点", "后不打标点", "涓嶅姞鏍囩偣", "涓嶆墦鏍囩偣"))


def _mentions_figure_below(text: str) -> bool:
    has_figure = _contains_any(text, ("图题", "图号", "图名", "鍥惧彿", "鍥鹃", "浘棰"))
    has_below = _contains_any(text, ("图下", "置于图下", "浘涓嬶"))
    lowered = text.lower()
    return (has_figure and has_below) or ("figure" in lowered and "caption" in lowered and "below" in lowered)


def _mentions_figure_pattern(text: str) -> bool:
    has_figure = _contains_any(text, ("图", "图号", "图题", "鍥", "浘"))
    return has_figure and bool(re.search(r"1[-.]\s*1", text))


def _mentions_table_above(text: str) -> bool:
    has_table = _contains_any(text, ("表题", "表序", "表名", "琛ㄥ簭", "琛ㄩ", "琛ㄥ"))
    has_above = _contains_any(text, ("表上", "置于表上", "琛ㄤ笂", "〃涓婏"))
    lowered = text.lower()
    return (has_table and has_above) or ("table caption" in lowered and "above" in lowered) or ("table captions are above" in lowered)


def _mentions_table_no_left_right_border(text: str) -> bool:
    lowered = text.lower()
    chinese = _contains_any(text, ("左边线", "右边线", "左右边线", "左、右边线", "左、右边框", "边框"))
    no_border = _contains_any(text, ("不加", "不得", "不使用", "无", "没有"))
    english = "left or right borders" in lowered or "left/right border" in lowered or "left and right borders" in lowered
    return (chinese and no_border) or ("should not use" in lowered and english) or ("no left" in lowered and "right border" in lowered)


def _mentions_table_continuation(text: str) -> bool:
    lowered = text.lower()
    return ("continued" in lowered and "table" in lowered) or _contains_any(text, ("续表", "跨页表格", "重复表"))


def _mentions_table_pattern(text: str) -> bool:
    has_table = _contains_any(text, ("表", "表序", "表题", "琛"))
    return has_table and bool(re.search(r"1[-.]\s*1", text))


def _mentions_formula_pattern(text: str) -> bool:
    return _contains_any(text, ("公式", "鍏紡")) and bool(re.search(r"\(?1[-.]\s*1\)?", text))


def _mentions_manual_review_rule(text: str) -> bool:
    return _contains_any(text, ("签名", "胶装", "双面", "答辩委员会", "绛惧悕", "鑳惰", "鍙岄潰"))


def _extract_sections(text: str) -> list[str]:
    tail = re.split(r"[:：]", text, maxsplit=1)
    candidate = tail[1] if len(tail) == 2 else text
    raw_parts = re.split(r"[、,，;；。]", candidate)
    ignored = {
        "论文结构顺序",
        "结构顺序",
        "璁烘枃缁撴瀯椤哄簭",
        "缁撴瀯椤哄簭",
    }
    sections = [part.strip(" .:：;；。") for part in raw_parts]
    return [part for part in sections if part and len(part) <= 18 and part not in ignored]


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _keyword_hits(text: str, keywords: tuple[str, ...]) -> list[str]:
    return [keyword for keyword in keywords if keyword in text]
