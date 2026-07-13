from __future__ import annotations

from dataclasses import replace
import re

from thesis_doctor.docx_reader import make_preview
from thesis_doctor.models import DocumentSnapshot, Issue
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.style_extractor import DocxStyleProfile, ParagraphStyleSample, is_a4_page
from thesis_doctor.word_units import mm_to_twips, twips_to_mm


HEADING_ROLE_RULE_CODES = {
    "thesis_title": "THESIS_TITLE_STYLE_RULE",
    "chapter_heading": "CHAPTER_HEADING_STYLE_RULE",
    "section_heading_level_1": "SECTION1_HEADING_STYLE_RULE",
    "section_heading_level_2": "SECTION2_HEADING_STYLE_RULE",
    "section_heading_level_3": "SECTION3_HEADING_STYLE_RULE",
    "clause_heading": "CLAUSE_HEADING_STYLE_RULE",
}

DAY33_HEADING_ROLE_RULE_CANDIDATES = {
    "thesis_title": ("THESIS_TITLE_STYLE_RULE",),
    "chapter_heading": ("CHAPTER_HEADING_STYLE_RULE", "SECTION1_HEADING_STYLE_RULE"),
    "section_heading_level_1": ("SECTION2_HEADING_STYLE_RULE",),
    "section_heading_level_2": ("SECTION3_HEADING_STYLE_RULE",),
    "section_heading_level_3": ("SECTION3_HEADING_STYLE_RULE",),
    "clause_heading": ("CLAUSE_HEADING_STYLE_RULE", "SECTION3_HEADING_STYLE_RULE"),
}

HEADING_STYLE_ISSUE_CODES = {
    "thesis_title": ("THESIS_TITLE_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "THESIS_TITLE_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
    "chapter_heading": ("CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "CHAPTER_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
    "section_heading_level_1": ("SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "SECTION1_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
    "section_heading_level_2": ("SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "SECTION2_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
    "section_heading_level_3": ("SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "SECTION3_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
    "clause_heading": ("SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", "SECTION3_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE"),
}

DAY19_TYPOGRAPHY_CODES = {
    "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
    "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
    "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
    "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
    "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
    "BODY_SIZE_MISMATCH_BY_REFERENCE",
    "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
    "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
    "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
    "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
}


def compare_to_reference_profile(
    thesis: DocumentSnapshot,
    thesis_style: DocxStyleProfile,
    reference_profile: ReferenceProfile,
) -> tuple[list[Issue], dict[str, object]]:
    issues: list[Issue] = []
    rules = {rule.code: rule for rule in reference_profile.rules}

    if "PAGE_SIZE_A4" in rules and not is_a4_page(thesis_style):
        issues.append(
            _issue(
                "PAGE_SIZE_MISMATCH_BY_REFERENCE",
                "warning",
                "reference_format_page",
                "page setup",
                "页面尺寸疑似不符合参考格式的 A4 要求。",
                f"检测到页面尺寸：{thesis_style.page_width_twips} x {thesis_style.page_height_twips} twips。",
                rules["PAGE_SIZE_A4"],
            )
        )

    margin_mismatches = _margin_mismatches(thesis_style.margins_twips, rules["PAGE_MARGIN_25MM"]) if "PAGE_MARGIN_25MM" in rules else []
    if "PAGE_MARGIN_25MM" in rules and margin_mismatches:
        issues.append(
            _issue(
                "PAGE_MARGIN_MISMATCH_BY_REFERENCE",
                "warning",
                "reference_format_page",
                "page margins",
                "页边距疑似不符合参考格式要求。",
                _format_margin_mismatch_evidence(thesis_style.margins_twips, rules["PAGE_MARGIN_25MM"], margin_mismatches),
                rules["PAGE_MARGIN_25MM"],
            )
        )

    if "BODY_FONT_SONGTI" in rules and thesis_style.body_font and not _font_matches(thesis_style.body_font, rules["BODY_FONT_SONGTI"]):
        issues.append(
            _issue(
                "BODY_FONT_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_body",
                "body style",
                "正文字体疑似不符合参考格式要求。",
                f"检测到正文字体：{thesis_style.body_font}",
                rules["BODY_FONT_SONGTI"],
            )
        )

    if "BODY_SIZE_XIAOSI" in rules and thesis_style.body_size_half_points not in {_expected_half_points(rules["BODY_SIZE_XIAOSI"]), None}:
        issues.append(
            _issue(
                "BODY_SIZE_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_body",
                "body style",
                "正文字号疑似不符合参考格式要求。",
                f"检测到正文字号：{thesis_style.body_size_half_points} half-points",
                rules["BODY_SIZE_XIAOSI"],
            )
        )

    if "BODY_LINE_SPACING_1_5" in rules and thesis_style.body_line_spacing_twips not in {_expected_line_spacing_twips(rules["BODY_LINE_SPACING_1_5"]), None}:
        issues.append(
            _issue(
                "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_body",
                "body style",
                "正文行距疑似不符合参考格式要求。",
                f"检测到正文行距：{thesis_style.body_line_spacing_twips} twips",
                rules["BODY_LINE_SPACING_1_5"],
            )
        )

    if "BODY_PARAGRAPH_SPACING_ZERO" in rules and not _paragraph_spacing_zero(thesis_style):
        issues.append(
            _issue(
                "BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_body",
                "body style",
                "正文段前/段后间距疑似不符合参考格式要求。",
                (
                    "检测到段前/段后间距 twips："
                    f"{thesis_style.body_spacing_before_twips}/{thesis_style.body_spacing_after_twips}"
                ),
                rules["BODY_PARAGRAPH_SPACING_ZERO"],
            )
        )

    style_sample_counts = _style_sample_counts(thesis_style)
    day19_issues = _check_typography_layout_samples(thesis_style, rules)
    issues.extend(day19_issues)
    issues.extend(_check_body_effective_style_samples(thesis_style, rules))
    heading_issues = _check_heading_effective_style_samples(thesis_style, rules)
    issues.extend(heading_issues)
    header_footer_issues = _check_header_footer_rules(thesis_style, rules)
    layout_issues = _check_layout_rules(thesis_style, rules)
    issues.extend(header_footer_issues)
    issues.extend(layout_issues)

    if "REQUIRED_SECTION_ORDER" in rules:
        issues.extend(_check_required_sections(thesis, rules["REQUIRED_SECTION_ORDER"]))

    if "KEYWORDS_COUNT_3_TO_5" in rules or "KEYWORDS_SEPARATOR_SEMICOLON" in rules:
        issues.extend(_check_keywords(thesis, rules))

    if "FIGURE_CAPTION_PATTERN_CHAPTER" in rules:
        issues.extend(_check_caption_pattern(thesis, "figure", rules["FIGURE_CAPTION_PATTERN_CHAPTER"]))

    if "TABLE_CAPTION_PATTERN_CHAPTER" in rules:
        issues.extend(_check_caption_pattern(thesis, "table", rules["TABLE_CAPTION_PATTERN_CHAPTER"]))

    if "REFERENCE_TYPE_MARK_REQUIRED" in rules:
        issues.extend(_check_reference_type_marks(thesis, rules["REFERENCE_TYPE_MARK_REQUIRED"]))

    stats = {
        "template_issue_count": len(issues),
        "unchecked_rule_count": _unchecked_rule_count(reference_profile),
        "auto_count": _checkability_count(reference_profile, "auto"),
        "partial_count": _checkability_count(reference_profile, "partial"),
        "manual_count": _checkability_count(reference_profile, "manual"),
        "unsupported_count": _checkability_count(reference_profile, "unsupported"),
        "machine_checkable_count": _checkability_count(reference_profile, "auto"),
        "partially_checkable_count": _checkability_count(reference_profile, "partial"),
        "manual_only_count": _checkability_count(reference_profile, "manual"),
        "not_supported_yet_count": _checkability_count(reference_profile, "unsupported"),
        "style_sample_counts": style_sample_counts,
        "heading_style_sample_count": _heading_style_sample_count(thesis_style),
        "heading_style_mismatch_count": len(heading_issues),
        "heading_role_counts": _heading_role_counts(thesis_style),
        "heading_style_issue_count": len(heading_issues),
        "header_footer_issue_count": len(header_footer_issues),
        "figure_caption_position_issue_count": sum(1 for issue in layout_issues if issue.id.startswith("FIGURE_")),
        "table_caption_position_issue_count": sum(1 for issue in layout_issues if issue.id.startswith("TABLE_CAPTION")),
        "table_border_issue_count": sum(1 for issue in layout_issues if issue.id.startswith("TABLE_LEFT_RIGHT_BORDER")),
        "typography_layout_issue_count": len(day19_issues),
        "body_alignment_issue_count": sum(1 for issue in day19_issues if issue.id == "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE"),
        "body_indent_issue_count": sum(1 for issue in day19_issues if "INDENT" in issue.id),
        "body_font_issue_count": sum(1 for issue in day19_issues if issue.id in {"BODY_CN_FONT_MISMATCH_BY_REFERENCE", "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE"}),
        "body_size_issue_count": sum(1 for issue in day19_issues if issue.id == "BODY_SIZE_MISMATCH_BY_REFERENCE"),
        "figure_caption_typography_issue_count": sum(1 for issue in day19_issues if issue.id.startswith("FIGURE_CAPTION_")),
        "table_caption_typography_issue_count": sum(1 for issue in day19_issues if issue.id.startswith("TABLE_CAPTION_")),
    }
    return issues, stats


def _check_header_footer_rules(
    thesis_style: DocxStyleProfile,
    rules: dict[str, FormatRule],
) -> list[Issue]:
    snapshot = thesis_style.header_footer_snapshot
    if snapshot is None:
        return []
    issues: list[Issue] = []
    header_rule = _first_rule(
        rules,
        (
            "HEADER_FOOTER_RULE_MANUAL_REVIEW_BY_REFERENCE",
            "PAGE_HEADER_MARGIN_15MM",
            "PAGE_FOOTER_MARGIN_15MM",
        ),
    )
    if header_rule is not None and snapshot.header_reference_count + snapshot.footer_reference_count == 0:
        issues.append(
            _issue(
                "HEADER_FOOTER_MISSING_BY_REFERENCE",
                "warning",
                "reference_header_footer",
                "section header/footer",
                "参考格式包含页眉/页脚要求，但论文中未检测到页眉/页脚引用。",
                f"检测到页眉/页脚引用数量：{snapshot.header_reference_count}/{snapshot.footer_reference_count}",
                header_rule,
            )
        )
    odd_even_rule = rules.get("ODD_EVEN_HEADER_RULE_MANUAL_REVIEW_BY_REFERENCE")
    if odd_even_rule is not None and not snapshot.has_even_and_odd_headers:
        issues.append(
            _issue(
                "ODD_EVEN_HEADER_RULE_MANUAL_REVIEW_BY_REFERENCE",
                "info",
                "reference_header_footer",
                "document settings",
                "参考格式包含奇偶页页眉规则，需要人工复核。",
                "未检测到 evenAndOddHeaders 启用，或无法确认实际版式；请在 Word/WPS 中复核。",
                odd_even_rule,
            )
        )
    header_line_rule = rules.get("HEADER_LINE_RULE_MANUAL_REVIEW_BY_REFERENCE")
    if header_line_rule is not None:
        issues.append(
            _issue(
                "HEADER_LINE_RULE_MANUAL_REVIEW_BY_REFERENCE",
                "info",
                "reference_header_footer",
                "header visual line",
                "参考格式包含页眉线规则，需要人工复核。",
                "页眉线粗细和位置需要在 Word/WPS 渲染版式中复核。",
                header_line_rule,
            )
        )
    page_rule = _first_rule(
        rules,
        (
            "PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE",
            "FRONT_MATTER_ROMAN_PAGE_NUMBER_MANUAL_REVIEW_BY_REFERENCE",
            "BODY_PAGE_NUMBER_START_MANUAL_REVIEW_BY_REFERENCE",
        ),
    )
    if page_rule is not None and not snapshot.page_number_field_found:
        issues.append(
            _issue(
                "PAGE_NUMBER_FIELD_MISSING_BY_REFERENCE",
                "warning",
                "reference_header_footer",
                "footer PAGE field",
                "参考格式包含页码要求，但未在页眉/页脚 XML 中检测到 PAGE 域。",
                f"检测到页脚短片段：{snapshot.footer_previews}",
                page_rule,
            )
        )
    for code in (
        "PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE",
        "FRONT_MATTER_ROMAN_PAGE_NUMBER_MANUAL_REVIEW_BY_REFERENCE",
        "BODY_PAGE_NUMBER_START_MANUAL_REVIEW_BY_REFERENCE",
    ):
        rule = rules.get(code)
        if rule is None:
            continue
        issues.append(
            _issue(
                code,
                "info",
                "reference_header_footer",
                "page number review",
                "参考格式包含页码细节，需要人工复核。",
                (
                    "检测到页码结构："
                    f"field={snapshot.page_number_field_found}, fmt={snapshot.page_number_format}, start={snapshot.page_number_start}"
                ),
                rule,
            )
        )
    return issues


def _check_layout_rules(
    thesis_style: DocxStyleProfile,
    rules: dict[str, FormatRule],
) -> list[Issue]:
    layout = thesis_style.layout_snapshot
    if layout is None:
        return []
    issues: list[Issue] = []
    figure_rule = rules.get("FIGURE_CAPTION_BELOW")
    if figure_rule is not None:
        issues.extend(_check_figure_caption_positions(layout.blocks, figure_rule))
    table_rule = rules.get("TABLE_CAPTION_ABOVE")
    if table_rule is not None:
        issues.extend(_check_table_caption_positions(layout.blocks, table_rule))
    border_rule = rules.get("TABLE_LEFT_RIGHT_BORDER_FORBIDDEN")
    if border_rule is not None:
        issues.extend(_check_table_left_right_borders(layout.table_borders, border_rule))
    continuation_rule = rules.get("TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE")
    if continuation_rule is not None and thesis_style.layout_snapshot.table_borders:
        issues.append(
            _issue(
                "TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE",
                "info",
                "reference_table_caption",
                "table continuation",
                "参考格式包含续表规则，需要人工复核。",
                "跨页续表取决于实际分页和渲染版式，请在 Word/WPS 中复核。",
                continuation_rule,
            )
        )
    return issues


def _check_figure_caption_positions(blocks, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    for block in blocks:
        if not block.has_drawing_or_picture:
            continue
        previous_caption = _nearest_caption(blocks, block.block_index, "figure", direction=-1)
        next_caption = _nearest_caption(blocks, block.block_index, "figure", direction=1)
        if next_caption is not None and next_caption.block_index - block.block_index <= 2:
            continue
        if previous_caption is not None and block.block_index - previous_caption.block_index <= 2:
            issues.append(
                _issue(
                    "FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE",
                    "info",
                    "reference_figure_caption_position",
                    f"block {block.block_index}",
                    "图题位置疑似需要复核：参考格式通常要求图题置于图下。",
                    f"基于 docx XML 顺序，检测到图题候选在图对象之前：block {previous_caption.block_index}；请在 Word/WPS 中核对视觉版式。",
                    rule,
                    evidence=previous_caption.text_preview,
                )
            )
            continue
        if next_caption is None and previous_caption is None:
            issues.append(
                _issue(
                    "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE",
                    "warning",
                    "reference_figure_caption_position",
                    f"block {block.block_index}",
                    "图对象附近未检测到明确图题，疑似需要复核。",
                    "工具仅基于 docx XML 顺序和短片段判断，请在 Word/WPS 中核对图题是否置于图下。",
                    rule,
                    evidence=block.text_preview,
                )
            )
            continue
        issues.append(
            _issue(
                "FIGURE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                "info",
                "reference_figure_caption_position",
                f"block {block.block_index}",
                "图题与图对象的相邻关系疑似需要复核。",
                "工具仅基于 docx XML 顺序判断，请在 Word/WPS 中核对图题是否置于图下。",
                rule,
            )
        )
    return issues


def _check_table_caption_positions(blocks, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    for block in blocks:
        if block.block_type != "table":
            continue
        previous_caption = _nearest_caption(blocks, block.block_index, "table", direction=-1)
        next_caption = _nearest_caption(blocks, block.block_index, "table", direction=1)
        if previous_caption is not None and block.block_index - previous_caption.block_index <= 2:
            continue
        if next_caption is not None and next_caption.block_index - block.block_index <= 2:
            issues.append(
                _issue(
                    "TABLE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE",
                    "info",
                    "reference_table_caption_position",
                    f"table {block.table_index}",
                    "表题位置疑似需要复核：参考格式通常要求表题置于表上。",
                    f"基于 docx XML 顺序，检测到表题候选在表格之后：block {next_caption.block_index}；请在 Word/WPS 中核对视觉版式。",
                    rule,
                    evidence=next_caption.text_preview,
                )
            )
            continue
        if previous_caption is None and next_caption is None:
            issues.append(
                _issue(
                    "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                    "info",
                    "reference_table_caption_position",
                    f"table {block.table_index}",
                    "表格附近未检测到明确表题，疑似需要复核。",
                    "工具仅基于 docx XML 顺序判断，请在 Word/WPS 中核对表题是否存在且置于表上。",
                    rule,
                )
            )
            continue
        issues.append(
            _issue(
                "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                "info",
                "reference_table_caption_position",
                f"table {block.table_index}",
                "表题与表格的相邻关系疑似需要复核。",
                "工具仅基于 docx XML 顺序判断，请在 Word/WPS 中核对表题是否置于表上。",
                rule,
            )
        )
    return issues


def _check_table_left_right_borders(table_borders, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    inheritance_reported = False
    for border in table_borders:
        if border.has_explicit_left_right_border():
            issues.append(
                _issue(
                    "TABLE_LEFT_RIGHT_BORDER_MISMATCH_BY_REFERENCE_SAMPLE",
                    "info",
                    "reference_table_border",
                    f"table {border.table_index}",
                    "表格左右边框疑似不符合参考格式要求。",
                    f"检测到显式左右边框：left={border.left.val}, right={border.right.val}",
                    rule,
                )
            )
        elif border.left_right_unknown() and not inheritance_reported:
            issues.append(
                _issue(
                    "TABLE_BORDER_INHERITANCE_MANUAL_REVIEW_BY_REFERENCE",
                    "info",
                    "reference_table_border",
                    f"table {border.table_index}",
                    "表格左右边框未在表格 XML 中明确声明，需要人工复核。",
                    "最终边框可能来自表格样式继承，请在 Word/WPS 中复核。",
                    rule,
                )
            )
            inheritance_reported = True
    return issues


def _nearest_caption(blocks, block_index: int, family: str, *, direction: int):
    candidates = [block for block in blocks if block.block_type == "paragraph"]
    if direction < 0:
        candidates = [block for block in candidates if block.block_index < block_index]
        candidates = sorted(candidates, key=lambda item: item.block_index, reverse=True)
    else:
        candidates = [block for block in candidates if block.block_index > block_index]
        candidates = sorted(candidates, key=lambda item: item.block_index)
    for block in candidates:
        if abs(block.block_index - block_index) > 4:
            break
        if family == "figure" and block.is_figure_caption_candidate:
            return block
        if family == "table" and block.is_table_caption_candidate:
            return block
    return None


def _first_rule(rules: dict[str, FormatRule], codes: tuple[str, ...]) -> FormatRule | None:
    for code in codes:
        rule = rules.get(code)
        if rule is not None:
            return rule
    return None


def _check_required_sections(thesis: DocumentSnapshot, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    sections = _expected_sections(rule)
    section_positions: dict[str, int] = {}
    all_paragraphs = [(p.index, p.text_for_checks) for p in thesis.paragraphs]
    for section, requirement in sections:
        for index, text in all_paragraphs:
            if section in text:
                section_positions[section] = index
                break
        if section in section_positions:
            continue
        if requirement == "conditional":
            issues.append(
                _issue(
                    "CONDITIONAL_SECTION_NEEDS_MANUAL_REVIEW",
                    "info",
                    "reference_format_structure",
                    "document structure",
                    f"Reference format contains conditional section: {section}.",
                    "Whether this section is required depends on the submission scope.",
                    rule,
                )
            )
            continue
        if requirement == "optional":
            continue
        issues.append(
            _issue(
                "REQUIRED_SECTION_MISSING_BY_REFERENCE",
                "warning",
                "reference_format_structure",
                "document structure",
                f"Reference format expects section: {section}.",
                "Section was not detected in thesis preview text.",
                rule,
            )
        )

    ordered_positions = [section_positions[section] for section, _req in sections if section in section_positions]
    if ordered_positions != sorted(ordered_positions):
        issues.append(
            _issue(
                "SECTION_ORDER_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_structure",
                "document structure",
                "Detected section order differs from reference format.",
                f"Detected positions: {section_positions}",
                rule,
            )
        )
    return issues


def _check_keywords(thesis: DocumentSnapshot, rules: dict[str, FormatRule]) -> list[Issue]:
    keyword_text = next(
        (
            p.text_for_checks
            for p in thesis.paragraphs
            if "关键词" in p.text_for_checks or "鍏抽敭璇" in p.text_for_checks or "Keywords" in p.text_for_checks
        ),
        "",
    )
    if not keyword_text:
        return []
    issues: list[Issue] = []
    if "KEYWORDS_COUNT_3_TO_5" in rules:
        keyword_tail = re.split(r"[:：]", keyword_text, maxsplit=1)
        terms_text = keyword_tail[1] if len(keyword_tail) == 2 else keyword_text
        terms = [term.strip() for term in re.split(r"[;；,，、]", terms_text) if term.strip()]
        expected = rules["KEYWORDS_COUNT_3_TO_5"].expected
        min_count = expected.get("min", 3) if isinstance(expected, dict) else 3
        max_count = expected.get("max", 5) if isinstance(expected, dict) else 5
        if terms and not min_count <= len(terms) <= max_count:
            issues.append(
                _issue(
                    "KEYWORDS_COUNT_MISMATCH_BY_REFERENCE",
                    "info",
                    "reference_format_abstract_keywords",
                    "keywords",
                    f"Reference format expects {min_count}-{max_count} keywords.",
                    f"Detected keyword count: {len(terms)}",
                    rules["KEYWORDS_COUNT_3_TO_5"],
                    evidence=make_preview(keyword_text),
                )
            )
    if "KEYWORDS_SEPARATOR_SEMICOLON" in rules and "," in keyword_text:
        issues.append(
            _issue(
                "KEYWORDS_SEPARATOR_MISMATCH_BY_REFERENCE",
                "info",
                "reference_format_abstract_keywords",
                "keywords",
                "Reference format expects semicolon-separated keywords.",
                "Detected comma-like keyword separators.",
                rules["KEYWORDS_SEPARATOR_SEMICOLON"],
                evidence=make_preview(keyword_text),
            )
        )
    if "KEYWORDS_END_PUNCTUATION_FORBIDDEN" in rules and re.search(r"[。.;；]\s*$", keyword_text):
        issues.append(
            _issue(
                "KEYWORDS_END_PUNCTUATION_BY_REFERENCE",
                "info",
                "reference_format_abstract_keywords",
                "keywords",
                "Reference format expects no punctuation after the last keyword.",
                "Detected punctuation at the end of keyword paragraph.",
                rules["KEYWORDS_END_PUNCTUATION_FORBIDDEN"],
                evidence=make_preview(keyword_text),
            )
        )
    return issues


def _check_caption_pattern(thesis: DocumentSnapshot, family: str, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    if family == "figure":
        candidates = [p for p in thesis.paragraphs if p.is_figure_caption_candidate or p.text_for_checks.startswith(("图", "鍥"))]
        code = "FIGURE_CAPTION_PATTERN_MISMATCH_BY_REFERENCE"
        expected = r"^(图|鍥)\s*\d+[-.]\d+"
        space_code = "FIGURE_CAPTION_SPACE_MISMATCH_BY_REFERENCE"
        label = "figure captions"
    else:
        candidates = [p for p in thesis.paragraphs if p.is_table_caption_candidate or p.text_for_checks.startswith(("表", "琛"))]
        code = "TABLE_CAPTION_PATTERN_MISMATCH_BY_REFERENCE"
        expected = r"^(表|琛)\s*\d+[-.]\d+"
        space_code = "TABLE_CAPTION_SPACE_MISMATCH_BY_REFERENCE"
        label = "table captions"
    for paragraph in candidates[:1]:
        if not re.match(expected, paragraph.text_for_checks):
            issues.append(
                _issue(
                    code,
                    "info",
                    f"reference_format_{family}_caption",
                    f"paragraph {paragraph.index}",
                    f"Reference format expects chapter-based {label} numbering.",
                    "Detected caption does not look like chapter-based numbering.",
                    rule,
                    evidence=paragraph.text_preview,
                )
            )
        elif re.match(r"^(图|鍥|表|琛)\s*\d+[-.]\d+\S", paragraph.text_for_checks):
            issues.append(_caption_space_issue(space_code, paragraph.index, paragraph.text_preview, rule))
    return issues


def _check_reference_type_marks(thesis: DocumentSnapshot, rule: FormatRule) -> list[Issue]:
    issues: list[Issue] = []
    in_references = False
    for paragraph in thesis.paragraphs:
        text = paragraph.text_for_checks
        if "参考文献" in text or "鍙傝€冩枃鐚" in text or "References" in text:
            in_references = True
            continue
        if in_references and re.match(r"^\s*(\[\d+\]|\d+[.)、])", text) and not re.search(r"\[(J|M|D|C|P|S|N|R|DB/OL)\]", text):
            issues.append(
                _issue(
                    "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE",
                    "info",
                    "reference_format_references",
                    f"paragraph {paragraph.index}",
                    "Reference format expects literature type marks such as [J], [M], or [D].",
                    "Detected a numbered reference item without a common type mark.",
                    rule,
                    evidence=paragraph.text_preview,
                )
            )
            break
    return issues


def _check_typography_layout_samples(
    thesis_style: DocxStyleProfile,
    rules: dict[str, FormatRule],
) -> list[Issue]:
    issues: list[Issue] = []
    body_samples = [sample for sample in thesis_style.paragraph_style_samples if sample.role == "body"]
    caption_samples = {
        "figure": [
            sample
            for sample in thesis_style.paragraph_style_samples
            if sample.role == "figure_caption" or sample.text_preview.startswith(("图", "Fig", "Figure"))
        ],
        "table": [
            sample
            for sample in thesis_style.paragraph_style_samples
            if sample.role == "table_caption" or sample.text_preview.startswith(("表", "Table"))
        ],
    }

    if "BODY_ALIGNMENT_JUSTIFY" in rules:
        for sample in body_samples:
            if not _alignment_is_justify(sample.effective_alignment):
                issues.append(
                    _sample_detail_issue(
                        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文段落疑似未按参考格式设置为两端对齐。",
                        _sample_layout_evidence(sample),
                        rules["BODY_ALIGNMENT_JUSTIFY"],
                    )
                )

    if "BODY_FIRST_LINE_INDENT_2CHARS" in rules:
        for sample in body_samples:
            if not _first_line_indent_matches(sample):
                issues.append(
                    _sample_detail_issue(
                        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文段落首行缩进疑似不符合参考格式要求。",
                        _sample_layout_evidence(sample),
                        rules["BODY_FIRST_LINE_INDENT_2CHARS"],
                    )
                )

    if "BODY_LEFT_RIGHT_INDENT_ZERO" in rules:
        for sample in body_samples:
            if _left_right_indent_mismatch(sample):
                issues.append(
                    _sample_detail_issue(
                        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文段落左右缩进疑似不符合参考格式要求。",
                        _sample_layout_evidence(sample),
                        rules["BODY_LEFT_RIGHT_INDENT_ZERO"],
                    )
                )

    if "BODY_FONT_SONGTI" in rules:
        for sample in body_samples:
            if sample.effective_cn_font and not _font_matches(sample.effective_cn_font, rules["BODY_FONT_SONGTI"]):
                issues.append(
                    _sample_detail_issue(
                        "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文中文字体疑似不符合参考格式要求。",
                        _sample_layout_evidence(sample),
                        rules["BODY_FONT_SONGTI"],
                    )
                )

    if "BODY_LATIN_FONT_TIMES_NEW_ROMAN" in rules:
        for sample in body_samples:
            if sample.effective_latin_font and not _latin_font_matches(sample.effective_latin_font, rules["BODY_LATIN_FONT_TIMES_NEW_ROMAN"]):
                issues.append(
                    _sample_detail_issue(
                        "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文英文、数字或符号字体疑似不符合参考格式要求。",
                        _sample_layout_evidence(sample),
                        rules["BODY_LATIN_FONT_TIMES_NEW_ROMAN"],
                    )
                )

    if "BODY_SIZE_XIAOSI" in rules:
        expected_pt = _expected_half_points(rules["BODY_SIZE_XIAOSI"]) / 2
        for sample in body_samples:
            if sample.effective_size_pt is not None and abs(sample.effective_size_pt - expected_pt) > 0.25:
                issues.append(
                    _sample_detail_issue(
                        "BODY_SIZE_MISMATCH_BY_REFERENCE",
                        "reference_typography_layout",
                        f"paragraph {sample.index}",
                        "正文字号疑似不符合参考格式要求。",
                        _sample_layout_evidence(sample),
                        rules["BODY_SIZE_XIAOSI"],
                    )
                )

    caption_rule_groups = (
        ("figure", "FIGURE_CAPTION_FONT_SONGTI", "FIGURE_CAPTION_SIZE_WUHAO", "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE", "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE"),
        ("table", "TABLE_CAPTION_FONT_SONGTI", "TABLE_CAPTION_SIZE_WUHAO", "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE", "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE"),
    )
    for family, font_rule_code, size_rule_code, font_issue_code, size_issue_code in caption_rule_groups:
        samples = caption_samples[family]
        font_rule = rules.get(font_rule_code)
        size_rule = rules.get(size_rule_code)
        if font_rule is not None:
            for sample in samples:
                if sample.effective_cn_font and not _font_matches(sample.effective_cn_font, font_rule):
                    issues.append(
                        _sample_detail_issue(
                            font_issue_code,
                            "reference_typography_layout",
                            f"paragraph {sample.index}",
                            f"{_caption_family_label(family)}字体疑似不符合参考格式要求。",
                            _sample_layout_evidence(sample),
                            font_rule,
                        )
                    )
        if size_rule is not None:
            expected_pt = _expected_font_size_pt(size_rule)
            for sample in samples:
                if expected_pt is not None and sample.effective_size_pt is not None and abs(sample.effective_size_pt - expected_pt) > 0.25:
                    issues.append(
                        _sample_detail_issue(
                            size_issue_code,
                            "reference_typography_layout",
                            f"paragraph {sample.index}",
                            f"{_caption_family_label(family)}字号疑似不符合参考格式要求。",
                            _sample_layout_evidence(sample),
                            size_rule,
                        )
                    )
    return issues


def _alignment_is_justify(value: str | None) -> bool:
    return (value or "").lower() in {"both", "justify", "distribute"}


def _first_line_indent_matches(sample: ParagraphStyleSample) -> bool:
    if sample.effective_first_line_chars is not None:
        return sample.effective_first_line_chars >= 180
    if sample.effective_first_line_twips is not None:
        return sample.effective_first_line_twips >= 400
    return False


def _left_right_indent_mismatch(sample: ParagraphStyleSample) -> bool:
    left = sample.effective_left_indent_twips or 0
    right = sample.effective_right_indent_twips or 0
    return abs(left) > 120 or abs(right) > 120


def _latin_font_matches(detected_font: str, rule: FormatRule) -> bool:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    candidates = expected.get("font_family_candidates", ["Times New Roman"])
    lowered = detected_font.lower()
    return any(str(candidate).lower() in lowered for candidate in candidates)


def _expected_font_size_pt(rule: FormatRule) -> float | None:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    value = expected.get("font_size_pt")
    if value is None:
        return None
    return float(value)


def _caption_family_label(family: str) -> str:
    return "图题" if family == "figure" else "表题"


def _sample_layout_evidence(sample: ParagraphStyleSample) -> str:
    return make_preview(
        (
            f"p{sample.index} role={sample.role} align={sample.effective_alignment} "
            f"firstLineChars={sample.effective_first_line_chars} firstLine={sample.effective_first_line_twips} "
            f"left={sample.effective_left_indent_twips} right={sample.effective_right_indent_twips} "
            f"cn_font={sample.effective_cn_font} latin_font={sample.effective_latin_font} "
            f"size={sample.effective_size_pt} preview={sample.text_preview}"
        ),
        max_chars=160,
    )


def _sample_detail_issue(
    code: str,
    category: str,
    location: str,
    message: str,
    evidence: str,
    rule: FormatRule,
) -> Issue:
    return _issue(
        code,
        "info",
        category,
        location,
        message,
        "当前检查基于 docx 段落 XML 和样式继承结果，最终以 Word/WPS 实际显示为准。",
        rule,
        evidence=evidence,
    )


def _check_body_effective_style_samples(
    thesis_style: DocxStyleProfile,
    rules: dict[str, FormatRule],
) -> list[Issue]:
    body_samples = [sample for sample in thesis_style.paragraph_style_samples if sample.role == "body"]
    if not body_samples:
        return []
    issues: list[Issue] = []
    if "BODY_FONT_SONGTI" in rules:
        mismatches = [sample for sample in body_samples if sample.effective_font and not _font_matches(sample.effective_font, rules["BODY_FONT_SONGTI"])]
        if _sample_majority(mismatches, body_samples):
            issues.append(
                _sample_issue(
                    "BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE",
                    "Body paragraph effective font samples may not match the reference format.",
                    _sample_evidence(mismatches),
                    rules["BODY_FONT_SONGTI"],
                )
            )
    if "BODY_SIZE_XIAOSI" in rules:
        expected_pt = _expected_half_points(rules["BODY_SIZE_XIAOSI"]) / 2
        mismatches = [
            sample
            for sample in body_samples
            if sample.effective_size_pt is not None and abs(sample.effective_size_pt - expected_pt) > 0.25
        ]
        if _sample_majority(mismatches, body_samples):
            issues.append(
                _sample_issue(
                    "BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE",
                    "Body paragraph effective size samples may not match the reference format.",
                    _sample_evidence(mismatches),
                    rules["BODY_SIZE_XIAOSI"],
                )
            )
    if "BODY_LINE_SPACING_1_5" in rules:
        expected = rules["BODY_LINE_SPACING_1_5"].expected
        expected_line = 1.5
        if isinstance(expected, dict):
            expected_line = float(expected.get("line_spacing", 1.5))
        mismatches = [
            sample
            for sample in body_samples
            if sample.effective_line_spacing is not None and abs(sample.effective_line_spacing - expected_line) > 0.1
        ]
        if _sample_majority(mismatches, body_samples):
            issues.append(
                _sample_issue(
                    "BODY_EFFECTIVE_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE",
                    "Body paragraph effective line spacing samples may not match the reference format.",
                    _sample_evidence(mismatches),
                    rules["BODY_LINE_SPACING_1_5"],
                )
            )
    return issues


def _check_heading_effective_style_samples(
    thesis_style: DocxStyleProfile,
    rules: dict[str, FormatRule],
) -> list[Issue]:
    issues: list[Issue] = []
    samples_by_role = _heading_samples_by_role(thesis_style)
    spacing_rule = rules.get("HEADING_SPACING_RULE")
    text_rule = rules.get("HEADING_TEXT_RULE")

    for role, rule_codes in DAY33_HEADING_ROLE_RULE_CANDIDATES.items():
        role_samples = samples_by_role.get(role, [])
        rule = _first_rule(rules, rule_codes)
        if not role_samples or rule is None:
            continue
        style_code, alignment_code = HEADING_STYLE_ISSUE_CODES[role]
        style_mismatches = [
            sample
            for sample in role_samples
            if _heading_font_mismatch(sample, rule) or _heading_size_mismatch(sample, rule)
        ]
        if style_mismatches:
            issues.append(
                _heading_issue(
                    style_code,
                    role,
                    f"{role} effective font or size samples may not match the reference format.",
                    _sample_evidence(style_mismatches),
                    rule,
                )
            )
        alignment_mismatches = [sample for sample in role_samples if _heading_alignment_mismatch(sample, rule)]
        if alignment_mismatches:
            issues.append(
                _heading_issue(
                    alignment_code,
                    role,
                    f"{role} alignment samples may not match the reference format.",
                    _sample_evidence(alignment_mismatches),
                    rule,
                )
            )
        if spacing_rule is not None:
            spacing_mismatches = [sample for sample in role_samples if _heading_spacing_mismatch(sample, spacing_rule)]
            if spacing_mismatches and role == "chapter_heading":
                issues.append(
                    _heading_issue(
                        "CHAPTER_HEADING_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE_SAMPLE",
                        role,
                        "Chapter heading paragraph spacing samples may not match the reference format.",
                        _sample_evidence(spacing_mismatches),
                        spacing_rule,
                    )
                )

    issues.extend(_check_heading_number_patterns(samples_by_role, rules))
    if text_rule is not None:
        issues.extend(_check_heading_text_rules(samples_by_role, text_rule))
    return issues


def _heading_samples_by_role(thesis_style: DocxStyleProfile) -> dict[str, list[ParagraphStyleSample]]:
    grouped: dict[str, list[ParagraphStyleSample]] = {}
    for sample in thesis_style.paragraph_style_samples:
        role = _day33_heading_role_from_text(sample)
        if role not in HEADING_ROLE_RULE_CODES:
            continue
        if role != sample.role:
            sample = replace(sample, role=role)
        grouped.setdefault(role, []).append(sample)
    return grouped


def _day33_heading_role_from_text(sample: ParagraphStyleSample) -> str:
    text = (sample.text_preview or "").strip()
    if re.match(r"^第\s*[一二三四五六七八九十百千万0-9]+\s*章\b", text):
        return "chapter_heading"
    if re.match(r"^\d+\.\d+\.\d+\b", text):
        return "section_heading_level_3"
    if re.match(r"^\d+\.\d+\b", text):
        return "section_heading_level_1"
    return sample.role


def _heading_style_sample_count(thesis_style: DocxStyleProfile) -> int:
    return sum(1 for sample in thesis_style.paragraph_style_samples if _day33_heading_role_from_text(sample) in HEADING_ROLE_RULE_CODES)


def _heading_role_counts(thesis_style: DocxStyleProfile) -> dict[str, int]:
    counts: dict[str, int] = {}
    for sample in thesis_style.paragraph_style_samples:
        role = _day33_heading_role_from_text(sample)
        if role not in HEADING_ROLE_RULE_CODES:
            continue
        counts[role] = counts.get(role, 0) + 1
    return counts


def _heading_font_mismatch(sample: ParagraphStyleSample, rule: FormatRule) -> bool:
    if not sample.effective_font:
        return False
    return not _font_matches(sample.effective_font, rule)


def _heading_size_mismatch(sample: ParagraphStyleSample, rule: FormatRule) -> bool:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    expected_pt = expected.get("font_size_pt")
    if expected_pt is None or sample.effective_size_pt is None:
        return False
    return abs(sample.effective_size_pt - float(expected_pt)) > 0.25


def _heading_alignment_mismatch(sample: ParagraphStyleSample, rule: FormatRule) -> bool:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    expected_alignment = expected.get("alignment")
    if not expected_alignment or not sample.effective_alignment:
        return False
    return str(sample.effective_alignment).lower() != str(expected_alignment).lower()


def _heading_spacing_mismatch(sample: ParagraphStyleSample, rule: FormatRule) -> bool:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    expected_line = expected.get("line_spacing")
    expected_before = expected.get("spacing_before_pt")
    expected_after = expected.get("spacing_after_pt")
    if expected_line is not None and sample.effective_line_spacing is not None:
        if abs(sample.effective_line_spacing - float(expected_line)) > 0.1:
            return True
    if expected_before is not None and sample.effective_spacing_before_pt is not None:
        if abs(sample.effective_spacing_before_pt - float(expected_before)) > 1.0:
            return True
    if expected_after is not None and sample.effective_spacing_after_pt is not None:
        if abs(sample.effective_spacing_after_pt - float(expected_after)) > 1.0:
            return True
    return False


def _check_heading_number_patterns(
    samples_by_role: dict[str, list[ParagraphStyleSample]],
    rules: dict[str, FormatRule],
) -> list[Issue]:
    issues: list[Issue] = []
    checks = [
        ("section_heading_level_1", "SECTION1_HEADING_NUMBER_PATTERN_MISMATCH_BY_REFERENCE", r"^\d+\.\d+\s+\S+"),
        ("section_heading_level_2", "SECTION2_HEADING_NUMBER_PATTERN_MISMATCH_BY_REFERENCE", r"^\d+\.\d+\.\d+\s+\S+"),
    ]
    fallback_rule = next((rules.get(code) for code in ("SECTION1_HEADING_STYLE_RULE", "SECTION2_HEADING_STYLE_RULE") if rules.get(code)), None)
    if fallback_rule is None:
        return issues
    for role, code, pattern in checks:
        mismatches = [sample for sample in samples_by_role.get(role, []) if not re.match(pattern, sample.text_preview)]
        if mismatches:
            issues.append(
                _heading_issue(
                    code,
                    role,
                    f"{role} numbering pattern may not match the reference format.",
                    _sample_evidence(mismatches),
                    fallback_rule,
                )
            )
    return issues


def _check_heading_text_rules(
    samples_by_role: dict[str, list[ParagraphStyleSample]],
    rule: FormatRule,
) -> list[Issue]:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    max_chars = int(expected.get("max_chars", 15))
    forbid_end_punctuation = bool(expected.get("forbid_end_punctuation", True))
    chapter_samples = samples_by_role.get("chapter_heading", [])
    issues: list[Issue] = []
    long_samples = [sample for sample in chapter_samples if len(sample.text_preview) > max_chars]
    if long_samples:
        issues.append(
            _heading_issue(
                "CHAPTER_HEADING_TOO_LONG_BY_REFERENCE",
                "chapter_heading",
                f"Chapter heading text may exceed the reference limit of {max_chars} characters.",
                _sample_evidence(long_samples),
                rule,
            )
        )
    if forbid_end_punctuation:
        punctuation_samples = [sample for sample in chapter_samples if re.search(r"[,.!?;:，。！？；：]$", sample.text_preview)]
        if punctuation_samples:
            issues.append(
                _heading_issue(
                    "CHAPTER_HEADING_PUNCTUATION_SUSPECT_BY_REFERENCE",
                    "chapter_heading",
                    "Chapter heading text may contain punctuation forbidden by the reference format.",
                    _sample_evidence(punctuation_samples),
                    rule,
                )
            )
    return issues


def _heading_issue(code: str, role: str, message: str, evidence: str, rule: FormatRule) -> Issue:
    return _issue(
        code,
        "info",
        "reference_heading_style",
        f"sampled {role}",
        message,
        "Sampled heading effective styles differ from the reference profile; please review in Word/WPS.",
        rule,
        evidence=make_preview(evidence, max_chars=120),
    )


def _style_sample_counts(thesis_style: DocxStyleProfile) -> dict[str, int]:
    counts: dict[str, int] = {}
    for sample in thesis_style.paragraph_style_samples:
        counts[sample.role] = counts.get(sample.role, 0) + 1
    return counts


def _sample_majority(mismatches: list[ParagraphStyleSample], samples: list[ParagraphStyleSample]) -> bool:
    return bool(mismatches) and len(mismatches) >= max(1, (len(samples) + 1) // 2)


def _sample_evidence(samples: list[ParagraphStyleSample]) -> str:
    parts = []
    for sample in samples[:3]:
        parts.append(
            (
                f"p{sample.index} role={sample.role} font={sample.effective_font} "
                f"size={sample.effective_size_pt} line={sample.effective_line_spacing} preview={sample.text_preview}"
            )
        )
    return " | ".join(parts)


def _sample_issue(code: str, message: str, evidence: str, rule: FormatRule) -> Issue:
    return _issue(
        code,
        "info",
        "reference_format_effective_style",
        "sampled body paragraphs",
        message,
        "Sampled effective paragraph styles differ from the reference profile; please review in Word/WPS.",
        rule,
        evidence=make_preview(evidence, max_chars=120),
    )


def _margins_match_expected(margins_twips: dict[str, int], rule: FormatRule) -> bool:
    return not _margin_mismatches(margins_twips, rule)


def _margin_mismatches(margins_twips: dict[str, int], rule: FormatRule) -> list[str]:
    if not margins_twips:
        return ["top", "right", "bottom", "left"]
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    mismatches: list[str] = []
    for side in ("top", "right", "bottom", "left"):
        expected_mm = float(expected.get(f"{side}_mm", 25))
        value = margins_twips.get(side)
        if value is None or abs(twips_to_mm(value) - expected_mm) > 1.0:
            mismatches.append(side)
    return mismatches


def _format_margin_mismatch_evidence(
    margins_twips: dict[str, int],
    rule: FormatRule,
    mismatches: list[str],
) -> str:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    detected_parts = []
    for side in ("top", "bottom", "left", "right"):
        label = _margin_side_label(side)
        value = margins_twips.get(side)
        if value is None:
            detected_parts.append(f"{label} 未检测到")
        else:
            detected_parts.append(f"{label} {_format_mm(twips_to_mm(value))}")
    mismatch_labels = "、".join(_margin_side_label(side) for side in ("top", "bottom", "left", "right") if side in mismatches)
    return (
        "expected：上/下/左/右 25mm；"
        f"detected：{'、'.join(detected_parts)}；"
        f"明显不符合：{mismatch_labels or '无'}"
    )


def _format_mm(value: float) -> str:
    rounded = round(value, 1)
    if rounded.is_integer():
        return f"{int(rounded)}mm"
    return f"{rounded:.1f}mm"


def _margin_side_label(side: str) -> str:
    return {"top": "上", "bottom": "下", "left": "左", "right": "右"}.get(side, side)


def _unchecked_rule_count(profile: ReferenceProfile) -> int:
    unchecked = {"manual", "unsupported", "manual_only", "not_supported_yet"}
    return sum(1 for rule in profile.rules if rule.checkability in unchecked)


def _checkability_count(profile: ReferenceProfile, checkability: str) -> int:
    return sum(1 for rule in profile.rules if rule.checkability == checkability)


def _font_matches(detected_font: str, rule: FormatRule) -> bool:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    candidates = expected.get("font_family_candidates", ["宋体", "瀹嬩綋"])
    return any(candidate and candidate in detected_font for candidate in candidates)


def _expected_half_points(rule: FormatRule) -> int:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    font_size_pt = expected.get("font_size_pt", 12.0)
    return int(round(float(font_size_pt) * 2))


def _expected_line_spacing_twips(rule: FormatRule) -> int:
    expected = rule.expected if isinstance(rule.expected, dict) else {}
    return int(expected.get("line_spacing_twips", 360))


def _paragraph_spacing_zero(thesis_style: DocxStyleProfile) -> bool:
    before = thesis_style.body_spacing_before_twips
    after = thesis_style.body_spacing_after_twips
    return before in {0, None} and after in {0, None}


def _expected_sections(rule: FormatRule) -> list[tuple[str, str]]:
    expected = rule.expected
    if isinstance(expected, dict):
        sections = expected.get("sections", [])
        result = []
        for item in sections:
            if isinstance(item, dict):
                result.append((str(item.get("name", "")), str(item.get("requirement", "required"))))
            else:
                result.append((str(item), "required"))
        return [(name, req) for name, req in result if name]
    if isinstance(expected, str):
        return [(section, "required") for section in expected.split("|") if section]
    return []


def _caption_space_issue(code: str, paragraph_index: int, evidence: str, rule: FormatRule) -> Issue:
    return _issue(
        code,
        "info",
        "reference_format_caption",
        f"paragraph {paragraph_index}",
        "Reference format expects a space between caption number and caption title.",
        "Detected caption number may be directly adjacent to caption title.",
        rule,
        evidence=evidence,
    )


def _issue(
    code: str,
    severity: str,
    category: str,
    location: str,
    message: str,
    actual: str,
    rule: FormatRule,
    *,
    evidence: str = "",
) -> Issue:
    suggestion = (
        f"{actual} "
        f"source_preview={rule.source_preview}; "
        f"checkability={rule.checkability}; "
        f"confidence={rule.confidence}; "
        f"limitations={'; '.join(rule.limitations) if rule.limitations else 'none'}"
    )
    return Issue(
        id=code,
        severity=severity,  # type: ignore[arg-type]
        category=category,
        location=location,
        message=message,
        suggestion=suggestion,
        evidence=evidence or actual,
    )
