from __future__ import annotations

from collections import defaultdict

from thesis_doctor.checks import (
    CaptionNumber,
    HeadingNumber,
    is_abstract_marker,
    is_keywords_marker,
    parse_figure_caption_number,
    parse_heading_number,
    parse_table_caption_number,
)
from thesis_doctor.cross_reference_utils import analyze_cross_references
from thesis_doctor.models import DocumentSnapshot, Issue
from thesis_doctor.reference_utils import analyze_references


DEFAULT_EMPTY_PARAGRAPH_THRESHOLD = 5
MAX_ISSUES_PER_FAMILY = 20


def run_checks(snapshot: DocumentSnapshot) -> list[Issue]:
    issues: list[Issue] = []
    issues.extend(_check_headings(snapshot))
    issues.extend(_check_abstract_keywords(snapshot))
    issues.extend(_check_caption_numbers(snapshot, family="figure"))
    issues.extend(_check_caption_numbers(snapshot, family="table"))
    issues.extend(_check_reference_section_order(snapshot))
    reference_issues, reference_stats = _check_references_and_citations(snapshot)
    cross_reference_issues, cross_reference_stats = _check_cross_references(snapshot)
    snapshot.analysis_stats.update(reference_stats)
    snapshot.analysis_stats.update(cross_reference_stats)
    issues.extend(reference_issues)
    issues.extend(cross_reference_issues)

    for warning in snapshot.parse_warnings:
        issues.append(
            Issue(
                id="DOCX_PARSE_WARNING",
                severity="info",
                category="docx解析",
                location="文档结构",
                message=f"读取 docx 时出现非致命提示：{warning}",
                suggestion="如报告统计明显异常，请检查文档是否为标准 Word docx。",
            )
        )

    empty_paragraphs = [p for p in snapshot.paragraphs if p.is_empty]
    if len(empty_paragraphs) > DEFAULT_EMPTY_PARAGRAPH_THRESHOLD:
        first_empty = empty_paragraphs[0]
        issues.append(
            Issue(
                id="EMPTY_PARAGRAPH_TOO_MANY",
                severity="warning",
                category="空行空段",
                location=f"第 {first_empty.index} 段附近",
                message=f"检测到空段数量较多：{len(empty_paragraphs)} 个。",
                suggestion="建议人工检查是否存在多余空行，避免影响排版观感。",
            )
        )

    if not snapshot.reference_section_found:
        issues.append(
            Issue(
                id="REFERENCE_SECTION_MISSING",
                severity="warning",
                category="参考文献",
                location="全文",
                message="未检测到参考文献标题。",
                suggestion="如论文需要参考文献，请确认是否使用“参考文献”或 References 标题。",
            )
        )

    if snapshot.figure_caption_candidate_count == 0:
        issues.append(
            Issue(
                id="FIGURE_CAPTION_NOT_FOUND",
                severity="info",
                category="图题",
                location="全文",
                message="未检测到图题候选。",
                suggestion="如果文档包含图片，请确认图题格式是否类似“图1”或 Figure 1。",
            )
        )

    if snapshot.table_count > 0 and snapshot.table_caption_candidate_count == 0:
        issues.append(
            Issue(
                id="TABLE_WITHOUT_CAPTION",
                severity="warning",
                category="表题",
                location="全文",
                message="检测到表格，但未检测到表题候选。",
                suggestion="建议检查表格附近是否有“表1”或 Table 1 形式的表题。",
            )
        )

    return issues[:MAX_ISSUES_PER_FAMILY * 10]


def _check_references_and_citations(snapshot: DocumentSnapshot) -> tuple[list[Issue], dict[str, object]]:
    analysis = analyze_references(snapshot.paragraphs)
    items = analysis.reference_items
    citations = analysis.citation_occurrences
    reference_numbers = analysis.reference_numbers
    citation_numbers = analysis.citation_numbers
    duplicate_numbers = _duplicates([item.number for item in items])
    missing_sequence_numbers = _missing_sequence_numbers(reference_numbers)
    missing_reference_numbers = sorted(citation_numbers - reference_numbers)
    uncited_reference_numbers = sorted(reference_numbers - citation_numbers)
    max_reference_number = max(reference_numbers) if reference_numbers else 0
    max_citation_number = max(citation_numbers) if citation_numbers else 0

    stats: dict[str, object] = {
        "reference_item_count": len(items),
        "body_citation_number_count": len(citation_numbers),
        "body_citation_numbers_max": max_citation_number,
        "uncited_reference_count": len(uncited_reference_numbers),
        "missing_reference_number_count": len(missing_reference_numbers),
    }
    issues: list[Issue] = []

    if analysis.reference_start_index is not None and not items:
        issues.append(
            Issue(
                id="REFERENCE_ITEM_NOT_FOUND",
                severity="warning",
                category="reference_number_check",
                location="reference section",
                message="Reference heading was found, but no numbered reference item was detected.",
                suggestion="Check whether the reference list uses numbered items such as [1] or 1.",
            )
        )

    for number in duplicate_numbers[:MAX_ISSUES_PER_FAMILY]:
        item = next(item for item in items if item.number == number)
        issues.append(
            _issue(
                "REFERENCE_NUMBER_DUPLICATE",
                "warning",
                "reference_number_check",
                item.paragraph_index,
                f"Reference number {number} appears more than once.",
                "Check duplicate reference numbering manually.",
                item.evidence,
            )
        )

    if missing_sequence_numbers:
        first_item = items[0] if items else None
        issues.append(
            _issue(
                "REFERENCE_NUMBER_SEQUENCE_GAP",
                "info",
                "reference_number_check",
                first_item.paragraph_index if first_item else 1,
                f"Reference numbers appear to skip: {', '.join(str(n) for n in missing_sequence_numbers[:10])}.",
                "Check whether the reference list intentionally skips numbers.",
                first_item.evidence if first_item else "",
            )
        )

    previous = None
    for item in items:
        if previous is not None and item.number < previous:
            issues.append(
                _issue(
                    "REFERENCE_NUMBER_ORDER_SUSPECT",
                    "info",
                    "reference_number_check",
                    item.paragraph_index,
                    f"Reference number {item.number} appears after a larger number.",
                    "Check reference list order manually.",
                    item.evidence,
                )
            )
            break
        previous = item.number

    if items and items[0].number != 1:
        issues.append(
            _issue(
                "REFERENCE_NUMBER_START_SUSPECT",
                "info",
                "reference_number_check",
                items[0].paragraph_index,
                f"Reference numbering starts from {items[0].number}, not 1.",
                "Check whether the reference list should start from [1].",
                items[0].evidence,
            )
        )

    if items and not citations:
        issues.append(
            Issue(
                id="CITATION_NOT_FOUND",
                severity="warning",
                category="body_citation_check",
                location="body before reference section",
                message="Reference items exist, but no numbered body citation was detected before the reference section.",
                suggestion="Check whether body citations use a recognizable format such as [1] or [1-3].",
            )
        )

    for number in missing_reference_numbers[:MAX_ISSUES_PER_FAMILY]:
        occurrence = next(item for item in citations if item.number == number)
        issues.append(
            _issue(
                "CITATION_WITHOUT_REFERENCE_ITEM",
                "warning",
                "body_citation_check",
                occurrence.paragraph_index,
                f"Body citation [{number}] has no matching reference item.",
                "Check whether the reference list is missing this number.",
                occurrence.evidence,
            )
        )
        if number > max_reference_number or number < 1:
            issues.append(
                _issue(
                    "CITATION_NUMBER_OUT_OF_RANGE",
                    "warning",
                    "body_citation_check",
                    occurrence.paragraph_index,
                    f"Body citation [{number}] is outside the detected reference range.",
                    "Check citation numbering and reference list numbering.",
                    occurrence.evidence,
                )
            )

    for number in uncited_reference_numbers[:MAX_ISSUES_PER_FAMILY]:
        item = next(item for item in items if item.number == number)
        issues.append(
            _issue(
                "REFERENCE_ITEM_UNCITED",
                "info",
                "body_citation_check",
                item.paragraph_index,
                f"Reference item [{number}] was not cited in the detected body citation numbers.",
                "Check whether this reference should be cited or removed.",
                item.evidence,
            )
        )

    return _limit_issues(issues), stats


def _check_cross_references(snapshot: DocumentSnapshot) -> tuple[list[Issue], dict[str, object]]:
    analysis = analyze_cross_references(snapshot.paragraphs)
    figure_refs = {item.number for item in analysis.figure_references}
    table_refs = {item.number for item in analysis.table_references}
    missing_figure_captions = sorted(figure_refs - analysis.figure_captions)
    missing_table_captions = sorted(table_refs - analysis.table_captions)
    unreferenced_figure_captions = sorted(analysis.figure_captions - figure_refs)
    unreferenced_table_captions = sorted(analysis.table_captions - table_refs)
    stats: dict[str, object] = {
        "figure_reference_count": len(figure_refs),
        "table_reference_count": len(table_refs),
        "missing_figure_caption_reference_count": len(missing_figure_captions),
        "missing_table_caption_reference_count": len(missing_table_captions),
        "unreferenced_figure_caption_count": len(unreferenced_figure_captions),
        "unreferenced_table_caption_count": len(unreferenced_table_captions),
    }
    issues: list[Issue] = []

    for number in missing_figure_captions[:MAX_ISSUES_PER_FAMILY]:
        occurrence = next(item for item in analysis.figure_references if item.number == number)
        issues.append(
            _issue(
                "FIGURE_REFERENCE_WITHOUT_CAPTION",
                "warning",
                "cross_reference_check",
                occurrence.paragraph_index,
                f"Body references figure {number}, but no matching figure caption was detected.",
                "Check whether the figure caption number exists and is formatted consistently.",
                occurrence.evidence,
            )
        )

    for number in missing_table_captions[:MAX_ISSUES_PER_FAMILY]:
        occurrence = next(item for item in analysis.table_references if item.number == number)
        issues.append(
            _issue(
                "TABLE_REFERENCE_WITHOUT_CAPTION",
                "warning",
                "cross_reference_check",
                occurrence.paragraph_index,
                f"Body references table {number}, but no matching table caption was detected.",
                "Check whether the table caption number exists and is formatted consistently.",
                occurrence.evidence,
            )
        )

    for number in unreferenced_figure_captions[:MAX_ISSUES_PER_FAMILY]:
        issues.append(
            Issue(
                id="FIGURE_CAPTION_UNREFERENCED",
                severity="info",
                category="cross_reference_check",
                location="figure captions",
                message=f"Figure caption {number} was detected, but no body reference was detected.",
                suggestion="Check whether the figure should be referenced in the body.",
            )
        )

    for number in unreferenced_table_captions[:MAX_ISSUES_PER_FAMILY]:
        issues.append(
            Issue(
                id="TABLE_CAPTION_UNREFERENCED",
                severity="info",
                category="cross_reference_check",
                location="table captions",
                message=f"Table caption {number} was detected, but no body reference was detected.",
                suggestion="Check whether the table should be referenced in the body.",
            )
        )

    return _limit_issues(issues), stats


def _check_headings(snapshot: DocumentSnapshot) -> list[Issue]:
    issues: list[Issue] = []
    numbered: list[tuple[int, str, HeadingNumber, str, int]] = []

    for paragraph in snapshot.paragraphs:
        if not paragraph.is_heading_candidate:
            continue
        parsed = parse_heading_number(paragraph.text_preview)
        if parsed and parsed.scheme != "known_heading":
            numbered.append((paragraph.index, paragraph.text_preview, parsed, paragraph.style_name or "", paragraph.text_length))
        if paragraph.text_length > 80:
            issues.append(
                _issue(
                    "HEADING_TOO_LONG",
                    "info",
                    "标题层级检查",
                    paragraph.index,
                    "标题候选较长，疑似把正文误设为标题。",
                    "建议人工检查该段是否应为标题样式。",
                    paragraph.text_preview,
                )
            )

    if not numbered:
        issues.append(
            Issue(
                id="HEADING_MISSING",
                severity="warning",
                category="标题层级检查",
                location="全文",
                message="未检测到明确的编号标题候选。",
                suggestion="建议检查文档是否使用标题样式或常见编号标题。",
            )
        )
        return issues

    seen: dict[tuple[int, ...], int] = {}
    previous_parts: tuple[int, ...] | None = None
    for index, preview, heading, _style_name, _text_length in numbered:
        if heading.parts in seen:
            issues.append(
                _issue(
                    "HEADING_NUMBER_DUPLICATE",
                    "warning",
                    "标题层级检查",
                    index,
                    f"检测到重复标题编号：{heading.raw}。",
                    "建议检查标题编号是否重复。",
                    preview,
                )
            )
        seen[heading.parts] = index

        if heading.level > 1:
            parent = heading.parts[:-1]
            if parent and parent not in seen:
                issues.append(
                    _issue(
                        "HEADING_LEVEL_JUMP",
                        "warning",
                        "标题层级检查",
                        index,
                        f"标题编号 {heading.raw} 疑似跳级，未检测到父级标题。",
                        "建议检查标题层级是否从上一级逐步展开。",
                        preview,
                    )
                )

        if previous_parts and heading.parts < previous_parts:
            issues.append(
                _issue(
                    "HEADING_NUMBER_ORDER_SUSPECT",
                    "info",
                    "标题层级检查",
                    index,
                    f"标题编号 {heading.raw} 疑似出现在较早编号之后。",
                    "建议人工确认标题顺序是否正确。",
                    preview,
                )
            )
        previous_parts = heading.parts

    return _limit_issues(issues)


def _check_abstract_keywords(snapshot: DocumentSnapshot) -> list[Issue]:
    issues: list[Issue] = []
    abstract_indices = [p.index for p in snapshot.paragraphs if is_abstract_marker(p.text_preview)]
    keyword_indices = [p.index for p in snapshot.paragraphs if is_keywords_marker(p.text_preview)]

    if not abstract_indices:
        issues.append(
            Issue(
                id="ABSTRACT_MISSING",
                severity="warning",
                category="摘要与关键词检查",
                location="全文",
                message="未检测到中文摘要或英文 Abstract。",
                suggestion="如论文要求摘要，请确认是否有“摘要”或 Abstract 标题。",
            )
        )
        return issues

    if not keyword_indices:
        issues.append(
            Issue(
                id="KEYWORDS_MISSING",
                severity="warning",
                category="摘要与关键词检查",
                location="全文",
                message="检测到摘要，但未检测到关键词或 Keywords。",
                suggestion="建议检查摘要附近是否包含关键词。",
            )
        )
        return issues

    first_abstract = min(abstract_indices)
    first_keyword = min(keyword_indices)
    if first_keyword < first_abstract:
        issues.append(
            Issue(
                id="KEYWORDS_BEFORE_ABSTRACT",
                severity="info",
                category="摘要与关键词检查",
                location=f"第 {first_keyword} 段附近",
                message="关键词疑似出现在摘要之前。",
                suggestion="建议检查摘要与关键词的顺序是否符合模板要求。",
            )
        )

    non_empty_between = [
        p for p in snapshot.paragraphs if first_abstract < p.index < first_keyword and not p.is_empty
    ]
    if first_keyword > first_abstract and len(non_empty_between) > 8:
        issues.append(
            Issue(
                id="ABSTRACT_KEYWORDS_TOO_FAR",
                severity="info",
                category="摘要与关键词检查",
                location=f"第 {first_abstract} 段到第 {first_keyword} 段",
                message="摘要和关键词之间距离较远。",
                suggestion="建议人工检查关键词是否紧跟摘要部分。",
            )
        )
    return issues


def _check_caption_numbers(snapshot: DocumentSnapshot, *, family: str) -> list[Issue]:
    parser = parse_figure_caption_number if family == "figure" else parse_table_caption_number
    category = "图题编号检查" if family == "figure" else "表题编号检查"
    duplicate_code = "FIGURE_CAPTION_DUPLICATE" if family == "figure" else "TABLE_CAPTION_DUPLICATE"
    order_code = "FIGURE_CAPTION_ORDER_SUSPECT" if family == "figure" else "TABLE_CAPTION_ORDER_SUSPECT"
    gap_code = "FIGURE_CAPTION_SEQUENCE_GAP" if family == "figure" else "TABLE_CAPTION_SEQUENCE_GAP"
    style_code = "FIGURE_CAPTION_STYLE_SUSPECT" if family == "figure" else "TABLE_CAPTION_STYLE_SUSPECT"
    candidates = [
        p
        for p in snapshot.paragraphs
        if p.is_figure_caption_candidate if family == "figure"
    ]
    if family == "table":
        candidates = [p for p in snapshot.paragraphs if p.is_table_caption_candidate]

    issues: list[Issue] = []
    seen: dict[tuple[int, ...], int] = {}
    previous_by_prefix: dict[tuple[int, ...], tuple[int, tuple[int, ...]]] = {}
    previous_parts: tuple[int, ...] | None = None

    for paragraph in candidates:
        parsed = parser(paragraph.text_preview)
        if not parsed:
            continue
        if parsed.parts in seen:
            issues.append(
                _issue(
                    duplicate_code,
                    "warning",
                    category,
                    paragraph.index,
                    f"检测到重复编号：{parsed.raw}。",
                    "建议检查题注编号是否重复。",
                    paragraph.text_preview,
                )
            )
        seen[parsed.parts] = paragraph.index

        if previous_parts and parsed.parts < previous_parts:
            issues.append(
                _issue(
                    order_code,
                    "info",
                    category,
                    paragraph.index,
                    f"编号 {parsed.raw} 疑似倒序。",
                    "建议人工确认题注编号顺序。",
                    paragraph.text_preview,
                )
            )
        previous_parts = parsed.parts

        _add_gap_issue(issues, previous_by_prefix, paragraph.index, paragraph.text_preview, parsed, gap_code, category)

        if paragraph.text_length <= len(parsed.raw) + 1 or paragraph.text_length > 80:
            issues.append(
                _issue(
                    style_code,
                    "info",
                    category,
                    paragraph.index,
                    f"编号 {parsed.raw} 的题注长度疑似异常。",
                    "建议检查题注是否只有编号或是否过长。",
                    paragraph.text_preview,
                )
            )

    return _limit_issues(issues)


def _add_gap_issue(
    issues: list[Issue],
    previous_by_prefix: dict[tuple[int, ...], tuple[int, tuple[int, ...]]],
    index: int,
    preview: str,
    parsed: CaptionNumber,
    code: str,
    category: str,
) -> None:
    prefix = parsed.parts[:-1]
    last = parsed.parts[-1]
    if prefix in previous_by_prefix:
        _prev_index, prev_parts = previous_by_prefix[prefix]
        prev_last = prev_parts[-1]
        if last > prev_last + 1:
            issues.append(
                _issue(
                    code,
                    "info",
                    category,
                    index,
                    f"编号 {parsed.raw} 疑似存在跳号。",
                    "不同学校规则可能不同，建议人工确认是否允许非连续编号。",
                    preview,
                )
            )
    previous_by_prefix[prefix] = (index, parsed.parts)


def _duplicates(numbers: list[int]) -> list[int]:
    seen: set[int] = set()
    duplicates: list[int] = []
    for number in numbers:
        if number in seen and number not in duplicates:
            duplicates.append(number)
        seen.add(number)
    return duplicates


def _missing_sequence_numbers(numbers: set[int]) -> list[int]:
    if not numbers:
        return []
    first = min(numbers)
    last = max(numbers)
    return [number for number in range(first, last + 1) if number not in numbers]


def _check_reference_section_order(snapshot: DocumentSnapshot) -> list[Issue]:
    ref_indices = [p.index for p in snapshot.paragraphs if p.is_reference_heading_candidate]
    if not ref_indices:
        return []
    first_ref = min(ref_indices)
    abstract_or_keywords = [
        p.index
        for p in snapshot.paragraphs
        if is_abstract_marker(p.text_preview) or is_keywords_marker(p.text_preview)
    ]
    issues: list[Issue] = []
    if abstract_or_keywords and first_ref < min(abstract_or_keywords):
        issues.append(
            Issue(
                id="REFERENCE_SECTION_ORDER_SUSPECT",
                severity="info",
                category="参考文献区检查",
                location=f"第 {first_ref} 段附近",
                message="参考文献标题疑似出现在摘要或关键词之前。",
                suggestion="建议检查文档结构顺序是否符合模板要求。",
            )
        )

    if snapshot.paragraph_count and first_ref <= max(1, int(snapshot.paragraph_count * 0.3)):
        issues.append(
            Issue(
                id="REFERENCE_SECTION_TOO_EARLY",
                severity="info",
                category="参考文献区检查",
                location=f"第 {first_ref} 段附近",
                message="参考文献标题在全文中出现较早。",
                suggestion="如这不是模板或目录内容，建议检查参考文献区位置。",
            )
        )
    return issues


def _issue(
    code: str,
    severity: str,
    category: str,
    paragraph_index: int,
    message: str,
    suggestion: str,
    evidence: str,
) -> Issue:
    return Issue(
        id=code,
        severity=severity,  # type: ignore[arg-type]
        category=category,
        location=f"第 {paragraph_index} 段附近",
        message=message,
        suggestion=suggestion,
        evidence=evidence,
    )


def _limit_issues(issues: list[Issue]) -> list[Issue]:
    counts: dict[str, int] = defaultdict(int)
    limited: list[Issue] = []
    for issue in issues:
        counts[issue.id] += 1
        if counts[issue.id] <= MAX_ISSUES_PER_FAMILY:
            limited.append(issue)
    return limited
