from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from thesis_doctor.customer_display import (
    customer_display_row,
    is_typography_detail,
    polish_customer_rows,
    prepare_customer_rows,
)
from thesis_doctor.customer_location import enrich_customer_locations
from thesis_doctor.models import DocumentSnapshot, Issue
from thesis_doctor.reference_manual_review import build_manual_review_items, checkability_counts
from thesis_doctor.reference_profile import ReferenceProfile
from thesis_doctor.xlsx_writer import write_issues_xlsx


SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
CATEGORY_ORDER = {
    "parse": 0,
    "heading": 1,
    "reference_heading_style": 2,
    "abstract_keywords": 3,
    "figure_caption": 4,
    "table_caption": 5,
    "reference_header_footer": 6,
    "reference_caption_position": 7,
    "reference_table_border": 8,
    "reference_typography_layout": 9,
    "manual_review": 10,
    "references": 11,
    "citations": 12,
    "cross_references": 13,
    "general": 14,
}
CATEGORY_LABELS = {
    "parse": "解析与文件结构",
    "heading": "标题层级",
    "reference_heading_style": "标题样式对照",
    "abstract_keywords": "摘要与关键词",
    "figure_caption": "图题编号",
    "table_caption": "表题编号",
    "references": "参考文献",
    "citations": "正文引用",
    "cross_references": "图表交叉引用",
    "general": "通用格式风险",
}
CATEGORY_LABELS.update(
    {
        "reference_header_footer": "页眉页脚与页码",
        "reference_caption_position": "图题/表题位置",
        "reference_table_border": "表格边框",
        "reference_typography_layout": "字体字号与段落格式",
        "manual_review": "人工复核项",
    }
)

OUTPUTS = {
    "report_md": "report.md",
    "report_html": "report.html",
    "issues_xlsx": "issues.xlsx",
    "summary_json": "summary.json",
}

REPORT_GROUPED_CODES = {
    "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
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


def write_report(
    out_dir: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    sorted_issues = sort_issues(issues)
    issue_rows = build_issue_rows(sorted_issues)
    issue_rows = enrich_customer_locations(issue_rows, snapshot)
    summary = build_summary(snapshot, sorted_issues, issue_rows)
    _write_summary_json(out_dir / "summary.json", summary)
    _write_report_md(out_dir / "report.md", snapshot, sorted_issues, summary)
    _write_report_html(out_dir / "report.html", snapshot, sorted_issues, summary)
    write_issues_xlsx(out_dir / "issues.xlsx", issue_rows)


def write_placeholder_report(
    out_dir: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
) -> None:
    write_report(out_dir, snapshot, issues)


def write_reference_compare_report(
    out_dir: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    reference_profile: ReferenceProfile,
    reference_stats: dict[str, object],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    sorted_issues = sort_issues(issues)
    issue_rows = build_issue_rows(sorted_issues)
    issue_rows = enrich_customer_locations(issue_rows, snapshot)
    summary = build_summary(snapshot, sorted_issues, issue_rows)
    low_confidence_count = sum(1 for rule in reference_profile.rules if _confidence_value(rule.confidence) < 0.6)
    counts = checkability_counts(reference_profile)
    manual_review_items = build_manual_review_items(reference_profile)
    reference_profile_summary = {
        "reference_kind": reference_profile.reference_kind or reference_profile.source_type,
        "reference_kind_confidence": reference_profile.reference_kind_confidence,
        "reference_kind_reasons": list(reference_profile.reference_kind_reasons),
        "rule_count": len(reference_profile.rules),
        "auto_count": counts["auto"],
        "partial_count": counts["partial"],
        "manual_count": counts["manual"],
        "unsupported_count": counts["unsupported"],
        "machine_checkable_count": counts["auto"],
        "partially_checkable_count": counts["partial"],
        "manual_only_count": counts["manual"],
        "not_supported_yet_count": counts["unsupported"],
    }
    customer_readiness = _build_customer_readiness(sorted_issues, counts, len(manual_review_items))
    summary.update(
        {
            "report_version": "v0.2-reference-compare",
            "mode": "reference_compare",
            "legacy_mode": "compare",
            "reference_mode": True,
            "reference_source_file": reference_profile.source_file,
            "reference_source_type": reference_profile.source_type,
            "reference_kind": reference_profile.reference_kind or reference_profile.source_type,
            "reference_kind_confidence": reference_profile.reference_kind_confidence,
            "reference_rule_count": len(reference_profile.rules),
            "reference_low_confidence_rule_count": low_confidence_count,
            "template_issue_count": reference_stats.get("template_issue_count", 0),
            "unchecked_rule_count": reference_stats.get("unchecked_rule_count", 0),
            "reference_content_saved": False,
            "original_docx_packaged": False,
            "reference_docx_packaged": False,
            "preview_only": True,
            "customer_readiness": customer_readiness,
            "reference_rule_checkability_counts": counts,
            "style_sample_counts": reference_stats.get("style_sample_counts", {}),
            "heading_style_sample_count": reference_stats.get("heading_style_sample_count", 0),
            "heading_style_mismatch_count": reference_stats.get("heading_style_mismatch_count", 0),
            "heading_role_counts": reference_stats.get("heading_role_counts", {}),
            "heading_style_issue_count": reference_stats.get("heading_style_issue_count", 0),
            "header_footer_issue_count": reference_stats.get("header_footer_issue_count", 0),
            "figure_caption_position_issue_count": reference_stats.get("figure_caption_position_issue_count", 0),
            "table_caption_position_issue_count": reference_stats.get("table_caption_position_issue_count", 0),
            "table_border_issue_count": reference_stats.get("table_border_issue_count", 0),
            "typography_layout_issue_count": reference_stats.get("typography_layout_issue_count", 0),
            "body_alignment_issue_count": reference_stats.get("body_alignment_issue_count", 0),
            "body_indent_issue_count": reference_stats.get("body_indent_issue_count", 0),
            "body_font_issue_count": reference_stats.get("body_font_issue_count", 0),
            "body_size_issue_count": reference_stats.get("body_size_issue_count", 0),
            "figure_caption_typography_issue_count": reference_stats.get("figure_caption_typography_issue_count", 0),
            "table_caption_typography_issue_count": reference_stats.get("table_caption_typography_issue_count", 0),
            "manual_review_item_count": len(manual_review_items),
            "manual_review_items": manual_review_items,
            "reference_profile": reference_profile_summary,
        }
    )
    outputs = dict(summary["outputs"])  # type: ignore[arg-type]
    outputs["reference_profile_json"] = "reference_profile.json"
    outputs["reference_profile.json"] = "reference_profile.json"
    outputs["reference_profile_audit_md"] = "reference_profile_audit.md"
    summary["outputs"] = outputs

    _write_summary_json(out_dir / "summary.json", summary)
    _write_report_md(out_dir / "report.md", snapshot, sorted_issues, summary)
    _write_report_html(out_dir / "report.html", snapshot, sorted_issues, summary)
    write_issues_xlsx(out_dir / "issues.xlsx", issue_rows)
    _write_summary_json(out_dir / "reference_profile.json", reference_profile.to_dict())
    _write_reference_profile_audit(out_dir / "reference_profile_audit.md", reference_profile, summary, manual_review_items)


def sort_issues(issues: list[Issue]) -> list[Issue]:
    return sorted(
        issues,
        key=lambda issue: (
            SEVERITY_ORDER.get(issue.severity, 99),
            CATEGORY_ORDER.get(normalize_issue_category(issue), 99),
            _location_number(issue.location),
            issue.id,
        ),
    )


def build_issue_rows(issues: list[Issue]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for issue in issues:
        action_priority = _issue_action_priority(issue)
        rows.append(
            {
                "severity": issue.severity,
                "category": normalize_issue_category(issue),
                "code": issue.id,
                "location": issue.location,
                "message": _customer_message(issue),
                "evidence_preview": issue.evidence or issue.snippet,
                "suggestion": _customer_suggestion(issue) + _metadata_suffix(issue),
                "action_priority": _issue_action_code(issue),
                "recommended_action": _recommended_action(action_priority, issue),
                "reference_basis": _reference_basis(issue),
                "manual_review_hint": _manual_review_hint_for_issue(issue),
                "customer_visible_group": _customer_group_label(action_priority),
                "checkability": _suggestion_marker(issue, "checkability"),
                "source_rule_id": _source_rule_id(issue),
                "source_preview": _suggestion_marker(issue, "source_preview"),
            }
        )
    return rows


def build_summary(
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    issue_rows: list[dict[str, str]],
) -> dict[str, object]:
    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for issue in issues:
        severity_counts[issue.severity] += 1

    issue_code_counts = Counter(issue.id for issue in issues)
    grouped_issue_counts = {
        code: count
        for code, count in issue_code_counts.items()
        if code in REPORT_GROUPED_CODES
    }
    category_counts = Counter(row["category"] for row in issue_rows)
    action_priority_counts = Counter(row.get("action_priority", "") for row in issue_rows)
    manual_review_action_count = sum(1 for row in issue_rows if row.get("action_priority") == "P2")
    payload = {
        **snapshot.to_dict(),
        "issue_count": len(issues),
        "severity_counts": severity_counts,
        "issue_code_counts": dict(issue_code_counts),
        "grouped_issue_counts": grouped_issue_counts,
        "category_counts": dict(category_counts),
        "action_priority_counts": dict(action_priority_counts),
        "customer_action_count": sum(1 for row in issue_rows if row.get("action_priority") in {"P0", "P1", "P2"}),
        "manual_review_action_count": manual_review_action_count,
        "xlsx_columns_version": "v0.2-action-columns",
        "privacy_mode": "preview_only",
        "content_saved": False,
        "issues": issue_rows,
        "outputs": OUTPUTS,
    }
    return payload


def _count_rules_by_checkability(reference_profile: ReferenceProfile, checkability: str) -> int:
    return sum(1 for rule in reference_profile.rules if rule.checkability == checkability)


def _split_grouped_for_report(issues: list[Issue]) -> tuple[list[tuple[str, list[Issue]]], list[Issue]]:
    grouped: list[tuple[str, list[Issue]]] = []
    detail_issues: list[Issue] = []
    by_code: dict[str, list[Issue]] = {}
    for issue in issues:
        by_code.setdefault(issue.id, []).append(issue)
    for issue in issues:
        if issue.id in REPORT_GROUPED_CODES and len(by_code[issue.id]) > 1:
            continue
        detail_issues.append(issue)
    for code in REPORT_GROUPED_CODES:
        items = by_code.get(code, [])
        if len(items) > 1:
            grouped.append((code, items))
    return grouped, detail_issues


def _format_grouped_issue_md(code: str, items: list[Issue]) -> list[str]:
    if code == "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE":
        lines = [
            f"- `{code}`：共有 {len(items)} 个表格需要人工复核表题位置。",
            "  - 工具仅基于 docx XML 顺序判断，不等同于 Word/WPS 视觉版式。",
            "  - report.md/report.html 仅展示前 5 个样例；完整逐条明细请查看 `issues.xlsx`。",
        ]
        for sample in items[:5]:
            evidence = _shorten(sample.evidence or sample.snippet or "", 120)
            lines.append(f"  - 样例：{sample.location}；{evidence or '无短片段'}")
        lines.append("")
        return lines
    if code in REPORT_GROUPED_CODES:
        lines = [
            f"- `{code}`：共有 {len(items)} 个{_grouped_issue_label(code)}。",
            "  - 报告仅展示前 5 个样例，完整逐条明细请查看 `issues.xlsx`。",
            "  - 该类检查基于 docx XML 与样式继承结果，最终以 Word/WPS 实际显示为准。",
        ]
        for sample in items[:5]:
            evidence = _shorten(sample.evidence or sample.snippet or "", 120)
            lines.append(f"  - 样例：{sample.location}；{evidence or '无短片段'}")
        lines.append("")
        return lines
    return [f"- `{code}`：共有 {len(items)} 个同类问题，完整明细请查看 `issues.xlsx`。", ""]


def _confidence_value(value: object) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if value == "high":
        return 0.9
    if value == "medium":
        return 0.7
    if value == "low":
        return 0.4
    return 0.0


def normalize_issue_category(issue: Issue) -> str:
    code = issue.id
    category = issue.category
    if code.startswith("DOCX_PARSE"):
        return "parse"
    if code.startswith("HEADING"):
        return "heading"
    if (
        category == "reference_heading_style"
        or code.startswith("THESIS_TITLE")
        or code.startswith("CHAPTER_HEADING")
        or code.startswith("SECTION1_HEADING")
        or code.startswith("SECTION2_HEADING")
        or code.startswith("SECTION3_HEADING")
    ):
        return "reference_heading_style"
    if code.startswith("ABSTRACT") or code.startswith("KEYWORDS"):
        return "abstract_keywords"
    if code.startswith("FIGURE_REFERENCE") or code.startswith("TABLE_REFERENCE") or code.endswith("_UNREFERENCED"):
        return "cross_references"
    if code.startswith("HEADER_") or code.startswith("ODD_EVEN_") or code.startswith("PAGE_NUMBER") or code.startswith("FRONT_MATTER") or code.startswith("BODY_PAGE_NUMBER"):
        return "reference_header_footer"
    if code.startswith("BODY_") and (
        "FONT" in code or "SIZE" in code or "ALIGNMENT" in code or "INDENT" in code
    ):
        return "reference_typography_layout"
    if code.startswith("FIGURE_OBJECT_WITHOUT") or "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code:
        return "reference_caption_position"
    if code.startswith("TABLE_LEFT_RIGHT_BORDER") or code.startswith("TABLE_BORDER"):
        return "reference_table_border"
    if code.endswith("MANUAL_REVIEW_BY_REFERENCE") or "_MANUAL_REVIEW_" in code:
        return "manual_review"
    if code.startswith("FIGURE_CAPTION"):
        return "figure_caption"
    if code.startswith("TABLE_CAPTION") or code.startswith("TABLE_WITHOUT"):
        return "table_caption"
    if code.startswith("REFERENCE_SECTION") or code.startswith("REFERENCE_ITEM") or code.startswith("REFERENCE_NUMBER"):
        return "references"
    if code.startswith("CITATION"):
        return "citations"
    if category in {"reference_number_check"}:
        return "references"
    if category in {"body_citation_check"}:
        return "citations"
    if category in {"cross_reference_check"}:
        return "cross_references"
    return "general"


def _write_summary_json(path: Path, summary: dict[str, object]) -> None:
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    if summary.get("reference_mode"):
        _write_reference_report_md(path, snapshot, issues, summary)
        return

    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 基础统计",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 文件大小：{snapshot.file_size_bytes} bytes",
        f"- 段落数：{snapshot.paragraph_count}",
        f"- 表格数：{snapshot.table_count}",
        f"- 标题候选数：{snapshot.heading_candidate_count}",
        f"- 图题候选数：{snapshot.figure_caption_candidate_count}",
        f"- 表题候选数：{snapshot.table_caption_candidate_count}",
        f"- 是否发现参考文献区：{'是' if snapshot.reference_section_found else '否'}",
        f"- 问题数量：{len(issues)}",
        f"- 是否修改原文件：{'是' if snapshot.source_modified else '否'}",
        "",
        "## 短片段预览",
        "",
        "以下仅为截断后的定位片段，不保存客户论文全文。",
        "",
        *_format_previews(snapshot),
        "",
        "## 2. 严重程度汇总",
        "",
        *_format_counts(summary["severity_counts"]),  # type: ignore[arg-type]
        "",
        "## 3. 类别汇总",
        "",
        *_format_category_counts(summary["category_counts"]),  # type: ignore[arg-type]
        "",
        "## 4. 问题明细",
        "",
    ]

    if summary.get("reference_mode"):
        lines[4:4] = _format_customer_summary_md(summary, snapshot)

    if issues:
        if summary.get("reference_mode"):
            lines.extend(_format_action_priority_md(issues))
        for category in CATEGORY_ORDER:
            grouped = [issue for issue in issues if normalize_issue_category(issue) == category]
            if not grouped:
                continue
            lines.extend([f"### {CATEGORY_LABELS[category]}", ""])
            grouped_summaries, detail_issues = _split_grouped_for_report(grouped)
            for code, items in grouped_summaries:
                lines.extend(_format_grouped_issue_md(code, items))
            for index, issue in enumerate(detail_issues, start=1):
                evidence = issue.evidence or issue.snippet or "无"
                lines.extend(
                    [
                        f"{index}. `{issue.id}` / {issue.severity} / {issue.location}",
                        f"   - 问题：{_customer_message(issue)}",
                        f"   - 证据短片段：{evidence}",
                        f"   - 建议：{_customer_suggestion(issue)}",
                    ]
                )
            lines.append("")
    else:
        lines.extend(["未发现结构类问题。建议人工复核后交付。", ""])

    lines.extend(
        [
            "## 5. 隐私与合规声明",
            "",
            "本报告只保存短定位片段、问题类型和统计信息，不保存客户论文全文，不上传客户文档，不覆盖原始 `.docx`。本工具只做格式体检、结构检查和一致性风险提示，不做论文代写、降重、润色、洗稿、伪原创、数据编造、参考文献伪造、查重规避或发表承诺。",
            "",
            "## 6. 当前限制",
            "",
            "- 检查结果是启发式风险提示，不代表学校、导师或期刊的官方审查结论。",
            "- 图表和参考文献检查主要基于文本编号，不联网核验文献真假。",
            "- HTML 和 XLSX 为本地静态导出，不包含脚本，不依赖外部服务。",
            "",
            "## 7. 输出文件",
            "",
            "- `report.md`：Markdown 体检报告",
            "- `report.html`：静态 HTML 体检报告",
            "- `issues.xlsx`：问题清单表格",
            "- `summary.json`：结构化统计摘要",
            "",
        ]
    )
    if summary.get("reference_mode"):
        lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    if summary.get("reference_mode"):
        _write_reference_report_html(path, snapshot, issues, summary)
        return

    rows = build_issue_rows(issues)
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; background: #e6f6ff; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>
  <h2>基础统计</h2>
  <div class="grid">
    {_html_card("被检查文件", snapshot.file_name)}
    {_html_card("段落数", snapshot.paragraph_count)}
    {_html_card("表格数", snapshot.table_count)}
    {_html_card("问题数量", len(issues))}
    {_html_card("标题候选", snapshot.heading_candidate_count)}
    {_html_card("图题候选", snapshot.figure_caption_candidate_count)}
    {_html_card("表题候选", snapshot.table_caption_candidate_count)}
    {_html_card("参考文献区", "是" if snapshot.reference_section_found else "否")}
  </div>
  <h2>隐私与合规声明</h2>
  <div class="notice">本报告只保存短定位片段、问题类型和统计信息，不保存客户论文全文，不上传客户文档，不覆盖原始 docx。本工具只做格式体检、结构检查和一致性风险提示，不做论文代写、降重、润色、洗稿、伪原创、数据编造、参考文献伪造、查重规避或发表承诺。</div>
  <h2>短片段预览</h2>
  {_html_preview_table(snapshot)}
  <h2>问题严重程度汇总</h2>
  {_html_counts_table(summary["severity_counts"])}
  <h2>问题类别汇总</h2>
  {_html_counts_table(summary["category_counts"])}
  <h2>问题明细</h2>
  {_html_issue_table(rows)}
  <h2>当前限制说明</h2>
  <div class="notice">检查结果是启发式风险提示，不代表学校、导师或期刊的官方审查结论。图表和参考文献检查主要基于文本编号，不联网核验文献真假。HTML 和 XLSX 为本地静态导出，不包含脚本，不依赖外部服务。</div>
</main>
</body>
</html>
"""
    if summary.get("reference_mode"):
        html_text = html_text.replace(
            "</main>",
            _html_customer_summary(summary, snapshot)
            + _html_action_priority(issues)
            + _html_reference_mode(summary)
            + "\n</main>",
        )
    path.write_text(html_text, encoding="utf-8")


# Final Day27 customer-facing polish overrides.
# Keep these at the end of the module so they win over older Day-specific overrides above.


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    display_rows = prepare_customer_rows(_day25_dedupe_customer_rows(_display_rows_for_report(rows)))
    if limit is not None:
        return display_rows[:limit]
    return display_rows


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    if not rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


# Day31 final customer table and report overrides: customer-facing tables are
# grouped by section, so individual rows no longer repeat P1/P2/P3 labels.
def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(display_rows, start=1):
        body.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{_h(row.get('customer_location', ''))}</td>"
            f"<td>{_h(row.get('customer_message', row.get('message', '')))}</td>"
            f"<td>{_h(row.get('customer_evidence', ''))}</td>"
            f"<td>{_h(row.get('customer_action', ''))}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>序号</th><th>问题位置</th><th>问题说明</th>"
        "<th>证据片段</th><th>修改建议</th></tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">人工复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- 优先处理：{len(priority_rows)}",
        f"- 人工复核：{len(manual_rows)}",
        f"- 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


# Day33 true EOF override. Keep this after all historical report-writer layers.
def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    from thesis_doctor.customer_display import prepare_customer_rows as _prepare_customer_rows

    return _prepare_customer_rows(rows)


# Day33 final customer-row hook. The customer display module has several
# historical override layers; resolve the latest public function at call time so
# HTML and Markdown always use the same final list as the Excel customer sheet.
def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    from thesis_doctor.customer_display import prepare_customer_rows as _prepare_customer_rows

    return _prepare_customer_rows(rows)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    if not rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        body.append(_day27_customer_row_html(index, row))
    return _day27_customer_table_html("".join(body))


# Day30 absolute EOF overrides. These definitions intentionally come after all
# earlier Day-specific overrides.


def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return prepare_customer_rows(rows)


def _day30_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    if not rows:
        return []
    prepared = rows if any("customer_message" in row or "customer_action" in row for row in rows) else _day30_customer_rows(rows)
    return _day30_table_rows(prepared, limit)


def _day30_rows_by_priority(rows: list[dict[str, str]], priorities: set[str]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("action_priority") in priorities]


def _day30_table_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    return rows[:limit] if limit is not None else rows


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    return _day30_table_rows(_day30_customer_rows(rows), limit)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _day27_typography_details_html(rows: list[dict[str, str]], limit: int = 10) -> str:
    return '<div class="notice">字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。</div>'


def _day27_typography_details_md(rows: list[dict[str, str]], limit: int = 10) -> list[str]:
    return ["", "字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。", ""]


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">P1 优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">P2 建议复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">P3 低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>修改优先级说明</h2>
  <div class="notice">P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。P3：完成主要问题后再统一检查。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- P1 优先处理：{len(priority_rows)}",
        f"- P2 建议复核：{len(manual_rows)}",
        f"- P3 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 修改优先级说明",
        "",
        "- P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。",
        "- P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。",
        "- P3：完成主要问题后再统一检查。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


# Day30 final table-render overrides. Keep these at physical EOF so helper calls
# from tests and report generation share the same prepared customer issue list.
def _day30_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    if not rows:
        return []
    prepared = rows if any("customer_message" in row or "customer_action" in row for row in rows) else _day30_customer_rows(rows)
    return _day30_table_rows(prepared, limit)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


# Day30 EOF override: this block must stay last. It makes the customer-visible
# report consume one global de-duplicated customer issue list.


def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return prepare_customer_rows(rows)


def _day30_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    if not rows:
        return []
    prepared = rows if any("customer_message" in row or "customer_action" in row for row in rows) else _day30_customer_rows(rows)
    return _day30_table_rows(prepared, limit)


def _day30_rows_by_priority(rows: list[dict[str, str]], priorities: set[str]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("action_priority") in priorities]


def _day30_table_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    return rows[:limit] if limit is not None else rows


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    display_rows = _day30_customer_rows(rows)
    return _day30_table_rows(display_rows, limit)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _day27_typography_details_html(rows: list[dict[str, str]], limit: int = 10) -> str:
    return '<div class="notice">字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。</div>'


def _day27_typography_details_md(rows: list[dict[str, str]], limit: int = 10) -> list[str]:
    return ["", "字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。", ""]


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">P1 优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">P2 建议复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">P3 低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>修改优先级说明</h2>
  <div class="notice">P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。P3：完成主要问题后再统一检查。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- P1 优先处理：{len(priority_rows)}",
        f"- P2 建议复核：{len(manual_rows)}",
        f"- P3 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 修改优先级说明",
        "",
        "- P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。",
        "- P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。",
        "- P3：完成主要问题后再统一检查。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


# Day30 final report consistency overrides. Customer-visible report sections
# all consume one prepared customer issue list; technical issue rows stay raw.


def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return prepare_customer_rows(rows)


def _day30_rows_by_priority(rows: list[dict[str, str]], priorities: set[str]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("action_priority") in priorities]


def _day30_count(rows: list[dict[str, str]], priorities: set[str]) -> int:
    return len(_day30_rows_by_priority(rows, priorities))


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    display_rows = _day30_customer_rows(rows)
    return display_rows[:limit] if limit is not None else display_rows


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = rows[:limit] if limit is not None else rows
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = rows[:limit] if limit is not None else rows
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _day27_typography_details_html(rows: list[dict[str, str]], limit: int = 10) -> str:
    return '<div class="notice">字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。</div>'


def _day27_typography_details_md(rows: list[dict[str, str]], limit: int = 10) -> list[str]:
    return ["", "字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。", ""]


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">P1 优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">P2 建议复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">P3 低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>修改优先级说明</h2>
  <div class="notice">P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。P3：完成主要问题后再统一检查。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- P1 优先处理：{len(priority_rows)}",
        f"- P2 建议复核：{len(manual_rows)}",
        f"- P3 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 修改优先级说明",
        "",
        "- P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。",
        "- P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。",
        "- P3：完成主要问题后再统一检查。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    rows = build_issue_rows(issues)
    rows = enrich_customer_locations(rows, snapshot)
    priority_rows = _rows_by_action(rows, {"P0", "P1"})
    manual_rows = _rows_by_action(rows, {"P2"})
    low_rows = _rows_by_action(rows, {"P3"})
    lines = [
        "# 论文格式对照体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 报告结论摘要",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 自动发现 issue：{summary.get('issue_count', 0)}",
        f"- 建议优先处理：{len(priority_rows)}",
        f"- 建议人工复核：{len(manual_rows)}",
        f"- 低优先级提示：{len(low_rows)}",
        "- 报告定位只保留短片段和规则依据，不保存论文全文或参考格式全文。",
        "",
        "## 建议优先处理的问题",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂无需要优先处理的问题。", limit=12))
    lines.extend(["", "## 字体字号与段落格式概览", ""])
    lines.extend(_format_typography_overview_md(summary))
    lines.extend(["", "## 建议人工复核的问题", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂无集中人工复核项。", limit=12))
    lines.extend(["", "## 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂无低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 详细分类清单",
            "",
            "以下清单按类别保留主要定位信息；完整逐条明细请查看 `issues.xlsx`。",
            "",
        ]
    )
    if issues:
        for category in CATEGORY_ORDER:
            grouped = [issue for issue in issues if normalize_issue_category(issue) == category]
            if not grouped:
                continue
            lines.extend([f"### {CATEGORY_LABELS[category]}", ""])
            grouped_summaries, detail_issues = _split_grouped_for_report(grouped)
            for code, items in grouped_summaries:
                lines.extend(_format_grouped_issue_md(code, items))
            for issue in detail_issues:
                evidence = _shorten(issue.evidence or issue.snippet or "无", 160)
                lines.extend(
                    [
                        f"- `{issue.id}` / {issue.severity} / {issue.location}",
                        f"  - 问题：{_customer_message(issue)}",
                        f"  - 证据短片段：{evidence}",
                        f"  - 参考依据：{_reference_basis(issue)}",
                        f"  - 建议：{_recommended_action(_issue_action_priority(issue), issue)}",
                    ]
                )
            lines.append("")
    else:
        lines.extend(["未发现结构类问题。建议人工复核后交付。", ""])
    lines.extend(
        [
            "## 隐私与免责声明",
            "",
            "- 本报告只保存短定位片段、问题类型、规则编号和统计信息，不保存客户论文全文，不上传客户文档，不覆盖原始 `.docx`。",
            "- 本工具只做格式体检、结构检查和一致性风险提示，不做论文代写、降重、润色、洗稿、伪原创、数据编造、参考文献伪造、查重规避或发表承诺。",
            "- 图题/表题位置类提示基于 docx XML 顺序，不等同于 Word/WPS 视觉版式，最终应在 Word/WPS 中人工复核。",
            "",
            "## 输出文件",
            "",
            "- `report.md`：客户阅读版 Markdown 报告",
            "- `report.html`：客户阅读版 HTML 报告",
            "- `issues.xlsx`：完整 issue 明细表，保留逐条表格复核项",
            "- `summary.json`：结构化统计摘要",
            "- `reference_profile_audit.md`：参考格式规则抽取复核清单",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    rows = build_issue_rows(issues)
    rows = enrich_customer_locations(rows, snapshot)
    priority_rows = _rows_by_action(rows, {"P0", "P1"})
    manual_rows = _rows_by_action(rows, {"P2"})
    low_rows = _rows_by_action(rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检结果清单</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; background: #e6f6ff; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检结果清单</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>
  <h2>报告结论摘要</h2>
  <div class="grid">
    {_html_card("被检查文件", snapshot.file_name)}
    {_html_card("参考格式文件", summary.get("reference_source_file", ""))}
    {_html_card("共发现格式风险", summary.get("issue_count", 0))}
    {_html_card("建议优先处理", len(priority_rows))}
    {_html_card("建议人工复核", len(manual_rows))}
    {_html_card("低优先级提示", len(low_rows))}
  </div>
  <div class="notice">本报告不修改论文正文，仅提供格式风险提示。报告只保留短证据片段，不保存论文全文或参考格式全文。</div>
  <h2>建议优先处理的问题</h2>
  {_html_customer_issue_table(priority_rows)}
  <h2>字体字号与段落格式概览</h2>
  {_html_typography_overview(summary)}
  <h2>建议人工复核的问题</h2>
  {_html_customer_issue_table(manual_rows)}
  <h2>低优先级提示</h2>
  {_html_customer_issue_table(low_rows)}
  <h2>详细分类清单</h2>
  <div class="notice">以下为客户阅读版清单，高频人工复核项会聚合展示；完整逐条明细请查看 issues.xlsx。</div>
  {_html_customer_issue_table(rows)}
  <h2>隐私与免责声明</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示，不做论文代写、降重、润色、洗稿、伪原创、数据编造、参考文献伪造、查重规避或发表承诺。图题/表题位置类提示来自文档结构顺序判断，不等同于 Word/WPS 视觉版式，最终应在 Word/WPS 中人工复核。</div>
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


# Final Day27 customer-facing polish overrides.
# Keep these at the end of the module so they win over older Day-specific overrides above.


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    display_rows = prepare_customer_rows(_day25_dedupe_customer_rows(_display_rows_for_report(rows)))
    if limit is not None:
        return display_rows[:limit]
    return display_rows


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    if not rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    if not rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        body.append(_day27_customer_row_html(index, row))
    return _day27_customer_table_html("".join(body))


# Day27 customer-facing polish overrides.
# These functions only affect report.html/report.md rendering; raw issue rows remain intact.


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    clean_rows = _day25_dedupe_customer_rows(_display_rows_for_report(rows))
    display_rows = polish_customer_rows(clean_rows)
    if limit is not None:
        return display_rows[:limit]
    return display_rows


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    if not rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    if not rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        body.append(_day27_customer_row_html(index, row))
    return _day27_customer_table_html("".join(body))


def _day27_customer_row_html(index: int, row: dict[str, str]) -> str:
    display = customer_display_row(row)
    return (
        "<tr>"
        f"<td>{index}</td>"
        f"<td>{_h(_customer_priority_label(display.get('action_priority', '')))}</td>"
        f"<td>{_h(display.get('customer_location', ''))}</td>"
        f"<td>{_h(display.get('customer_message', ''))}</td>"
        f"<td>{_h(display.get('customer_evidence', ''))}</td>"
        f"<td>{_h(display.get('customer_action', ''))}</td>"
        "</tr>"
    )


def _day27_customer_table_html(body: str) -> str:
    return (
        "<table><thead><tr><th>序号</th><th>修改优先级</th><th>问题位置</th>"
        "<th>问题说明</th><th>证据片段</th><th>修改建议</th></tr></thead><tbody>"
        + body
        + "</tbody></table>"
    )


def _day27_typography_details_md(rows: list[dict[str, str]], limit: int = 10) -> list[str]:
    typography_rows = [row for row in rows if is_typography_detail(row)]
    if not typography_rows:
        return []
    display_rows = prepare_customer_rows(_day25_dedupe_customer_rows(typography_rows))
    lines = ["", "### 字体字号与段落格式问题明细", ""]
    lines.extend(_format_customer_display_rows_md(display_rows[:limit]))
    if len(display_rows) > limit:
        lines.extend(["", f"本报告仅展示前 {limit} 条字体字号与段落格式问题，完整明细请查看 `issues.xlsx` 第一张表。"])
    lines.append("")
    return lines


def _format_customer_display_rows_md(rows: list[dict[str, str]]) -> list[str]:
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", ""),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _day27_typography_details_html(rows: list[dict[str, str]], limit: int = 10) -> str:
    typography_rows = [row for row in rows if is_typography_detail(row)]
    if not typography_rows:
        return ""
    display_rows = prepare_customer_rows(_day25_dedupe_customer_rows(typography_rows))
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows[:limit], start=1))
    notice = ""
    if len(display_rows) > limit:
        notice = f'<div class="notice">本报告仅展示前 {limit} 条字体字号与段落格式问题，完整明细请查看 issues.xlsx 第一张表。</div>'
    return "<h3>字体字号与段落格式问题明细</h3>" + _day27_customer_table_html(body) + notice


# Day25 EOF override: customer display rows are de-duplicated here, while
# technical issue rows remain complete in JSON and the Excel technical sheet.
def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    clean_rows = _day25_dedupe_customer_rows(_display_rows_for_report(rows))
    if limit is not None:
        return clean_rows[:limit]
    return clean_rows


# Day25 final override: keep customer-visible de-duplication as the last
# display-row definition in this module. Technical rows and JSON remain untouched.
def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    clean_rows = _day25_dedupe_customer_rows(_display_rows_for_report(rows))
    if limit is not None:
        return clean_rows[:limit]
    return clean_rows


_DAY25_REFERENCE_FAMILY_CODES = {
    "CITATION_NUMBER_OUT_OF_RANGE",
    "CITATION_WITHOUT_REFERENCE_ITEM",
    "REFERENCE_ITEM_WITHOUT_BODY_CITATION",
    "REFERENCE_TYPE_MARK_MISSING",
    "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE",
    "REFERENCE_FORMAT_MISMATCH_BY_REFERENCE",
}


def _day25_issue_family(row: dict[str, str]) -> str:
    code = row.get("code", "")
    category = row.get("category", "")
    if code in _DAY25_REFERENCE_FAMILY_CODES:
        return "citation_reference"
    if code.startswith("REFERENCE_FORMAT_MISMATCH"):
        return "citation_reference"
    if category in {"citations", "references", "body_citation_check"}:
        return "citation_reference"
    if category == "reference_header_footer" or any(token in code for token in ("HEADER", "FOOTER", "PAGE_NUMBER")):
        return "header_footer_page"
    return code or category or "general"


def _day25_normalize_key_text(value: object, *, limit: int = 80) -> str:
    text = str(value or "").lower()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[，。；：、,.!:;|`'\"（）()【】\[\]{}<>]", "", text)
    return text[:limit]


def _day25_customer_group_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    family = _day25_issue_family(row)
    location = _day25_normalize_key_text(_clean_customer_text(row.get("location", "")), limit=60)
    if family == "citation_reference":
        evidence = _day25_normalize_key_text(_customer_evidence(row.get("evidence_preview", "")), limit=60)
    else:
        evidence = _day25_normalize_key_text(row.get("code", ""), limit=80)
    return (row.get("customer_visible_group", ""), family, location, evidence)


def _day25_merge_customer_row(row: dict[str, str]) -> dict[str, str]:
    if _day25_issue_family(row) != "citation_reference":
        return row
    merged = dict(row)
    merged["message"] = "该处正文引用与文末参考文献列表疑似不一致。"
    merged["recommended_action"] = "请核对该处引用编号是否能在参考文献列表中找到，并检查编号、顺序、缺漏和格式。"
    merged["suggestion"] = merged["recommended_action"]
    return merged


def _day25_dedupe_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for row in rows:
        candidate = _day25_merge_customer_row(row)
        key = _day25_customer_group_key(candidate)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)
    return deduped


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    clean_rows = _day25_dedupe_customer_rows(_display_rows_for_report(rows))
    if limit is not None:
        return clean_rows[:limit]
    return clean_rows


def _rows_by_action(rows: list[dict[str, str]], action_codes: set[str]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("action_priority") in action_codes]


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int,
) -> list[str]:
    if not rows:
        return [empty_text]

    lines: list[str] = []
    display_rows = _display_rows_for_report(rows)
    shown_rows = display_rows[:limit]
    for row in shown_rows:
        lead = f"- `{row['code']}` / {row['severity']} / {row['location']}"
        if row["code"] in REPORT_GROUPED_CODES and row.get("location") != "grouped":
            lead = f"- 样例 / {row['severity']} / {row['location']}"
        lines.extend(
            [
                lead,
                f"  - 问题：{row['message']}",
                f"  - 证据短片段：{_shorten(row.get('evidence_preview', ''), 160) or '无'}",
                f"  - 参考依据：{row.get('reference_basis') or '通用格式体检规则'}",
                f"  - 建议：{row.get('recommended_action') or row.get('suggestion', '')}",
            ]
        )
    if len(display_rows) > limit:
        lines.append(f"- 其余 {len(display_rows) - limit} 条请查看 `issues.xlsx`。")
    return lines


def _format_typography_overview_md(summary: dict[str, object]) -> list[str]:
    counts = summary.get("issue_code_counts", {})
    code_counts = counts if isinstance(counts, dict) else {}
    items = _typography_overview_items(code_counts)
    lines = [
        "本节只展示字体字号、正文对齐和段落缩进的聚合数量；完整逐条定位请查看 `issues.xlsx`。",
        "",
    ]
    for label, count in items:
        lines.append(f"- {label}：{count}")
    return lines


def _html_typography_overview(summary: dict[str, object]) -> str:
    counts = summary.get("issue_code_counts", {})
    code_counts = counts if isinstance(counts, dict) else {}
    rows = {label: count for label, count in _typography_overview_items(code_counts)}
    return (
        '<div class="notice">本节为客户阅读版聚合概览；完整逐条定位请查看 issues.xlsx。</div>'
        + _html_counts_table(rows)
    )


def _typography_overview_items(code_counts: dict[object, object]) -> list[tuple[str, int]]:
    def count(*codes: str) -> int:
        return sum(int(code_counts.get(code, 0) or 0) for code in codes)

    return [
        ("正文字号问题", count("BODY_SIZE_MISMATCH_BY_REFERENCE", "BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE")),
        ("正文中文字体问题", count("BODY_CN_FONT_MISMATCH_BY_REFERENCE", "BODY_FONT_MISMATCH_BY_REFERENCE", "BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE")),
        ("正文英文/数字字体问题", count("BODY_LATIN_FONT_MISMATCH_BY_REFERENCE")),
        ("正文两端对齐问题", count("BODY_ALIGNMENT_MISMATCH_BY_REFERENCE")),
        ("正文首行缩进问题", count("BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE")),
        ("正文左右缩进问题", count("BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE")),
        ("图题字体字号问题", count("FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE", "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE")),
        ("表题字体字号问题", count("TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE", "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE")),
        ("参考文献字体字号问题", count("REFERENCE_FONT_MISMATCH_BY_REFERENCE", "REFERENCE_SIZE_MISMATCH_BY_REFERENCE")),
        ("页眉页码字体字号人工复核提示", count("HEADER_FOOTER_FONT_MANUAL_REVIEW_BY_REFERENCE", "PAGE_NUMBER_FONT_MANUAL_REVIEW_BY_REFERENCE")),
    ]


def _write_reference_profile_audit(
    path: Path,
    reference_profile: ReferenceProfile,
    summary: dict[str, object],
    manual_review_items: list[dict[str, object]],
) -> None:
    counts = summary.get("reference_rule_checkability_counts", {})
    count_map = counts if isinstance(counts, dict) else {}
    lines = [
        "# reference_profile_audit",
        "",
        f"- source_file: `{reference_profile.source_file}`",
        f"- reference_kind: `{reference_profile.reference_kind or reference_profile.source_type}`",
        f"- confidence: `{reference_profile.reference_kind_confidence}`",
        f"- rule_count: `{len(reference_profile.rules)}`",
        f"- auto: `{count_map.get('auto', 0)}`",
        f"- partial: `{count_map.get('partial', 0)}`",
        f"- manual: `{count_map.get('manual', 0)}`",
        f"- unsupported: `{count_map.get('unsupported', 0)}`",
        "",
    ]
    lines.extend(_format_audit_checklist(reference_profile))
    lines.extend(["## Extracted Rules", ""])
    for rule in reference_profile.rules:
        limitations = "; ".join(rule.limitations) if rule.limitations else "none"
        lines.extend(
            [
                f"### `{rule.code}`",
                "",
                f"- category: `{rule.category}`",
                f"- target: `{rule.target}`",
                f"- checkability: `{rule.checkability}`",
                f"- confidence: `{rule.confidence}`",
                f"- source_preview: {rule.source_preview}",
                f"- limitations: {limitations}",
                "",
            ]
        )
    lines.extend(["## Manual Review Items", ""])
    if manual_review_items:
        for item in manual_review_items:
            lines.extend(
                [
                    f"- `{item['code']}` / `{item['checkability']}`: {item['manual_review_reason']}",
                    f"  - review_method: {item['suggested_review_method']}",
                    f"  - source_preview: {item.get('source_preview', '')}",
                ]
            )
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "## Heading Style Compare Capability",
            "",
            f"- heading_style_sample_count: `{summary.get('heading_style_sample_count', 0)}`",
            f"- heading_style_mismatch_count: `{summary.get('heading_style_mismatch_count', 0)}`",
            f"- heading_role_counts: `{summary.get('heading_role_counts', {})}`",
            "",
            "## Layout, Header/Footer, and Table Border Capability",
            "",
            f"- header_footer_issue_count: `{summary.get('header_footer_issue_count', 0)}`",
            f"- figure_caption_position_issue_count: `{summary.get('figure_caption_position_issue_count', 0)}`",
            f"- table_caption_position_issue_count: `{summary.get('table_caption_position_issue_count', 0)}`",
            f"- table_border_issue_count: `{summary.get('table_border_issue_count', 0)}`",
            "- Header/footer and PAGE-field checks use docx XML relationships and short header/footer previews only.",
            "- Figure/table caption position checks use top-level document XML block order, not visual rendering.",
            "- Table border checks only flag explicit left/right table border declarations; style inheritance stays manual review.",
            "",
            "## Heading Rule Automatic Check Scope",
            "",
            "- Thesis title, chapter headings, first-level, second-level, third-level headings, and clause headings can be sampled by role.",
            "- The checker compares sampled effective font, size, alignment, line spacing, and paragraph spacing when the reference profile contains structured rules.",
            "- Numbering checks for section headings are heuristic and use short previews only.",
            "",
            "## Heading Rule Manual Review Scope",
            "",
            "- Cover-page title layout, chapter page breaks, header/footer behavior, PDF archive consistency, and school-specific visual exceptions still require human review in Word/WPS.",
            "- These heading findings are format-risk hints, not official school approval or rejection.",
            "",
            "",
            "## Privacy Note",
            "",
            "This audit file stores only structured rule metadata and short source previews. It does not store the full thesis text or the full reference-format text.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


ACTION_PRIORITY_ORDER = (
    "High Risk Format Issues",
    "Suggested Review",
    "Manual Review Items",
    "Info Hints",
)

ACTION_PRIORITY_LABELS = {
    "High Risk Format Issues": "建议优先处理",
    "Suggested Review": "建议复核",
    "Manual Review Items": "人工复核",
    "Info Hints": "低优先级提示",
}


def _customer_group_label(action_priority: str) -> str:
    return ACTION_PRIORITY_LABELS.get(action_priority, action_priority)


def _build_customer_readiness(
    issues: list[Issue],
    checkability_count_map: dict[str, int],
    manual_review_item_count: int,
) -> dict[str, object]:
    action_counts = Counter(_issue_action_priority(issue) for issue in issues)
    unsupported_count = checkability_count_map.get("unsupported", 0)
    return {
        "ready_for_trial_delivery": True,
        "requires_manual_review": bool(manual_review_item_count or unsupported_count),
        "manual_review_count": manual_review_item_count,
        "unsupported_count": unsupported_count,
        "high_priority_count": action_counts.get("High Risk Format Issues", 0),
        "medium_priority_count": action_counts.get("Suggested Review", 0),
        "info_count": sum(1 for issue in issues if issue.severity == "info"),
    }


def _customer_message(issue: Issue) -> str:
    code = issue.id
    mapping = {
        "CITATION_NUMBER_OUT_OF_RANGE": "正文引用编号超出当前识别到的参考文献编号范围。",
        "CITATION_WITHOUT_REFERENCE_ITEM": "正文引用编号未在参考文献列表中找到对应条目。",
        "CITATION_NOT_FOUND": "参考文献列表存在条目，但正文中未检测到编号引用。",
        "REFERENCE_ITEM_UNCITED": "该参考文献条目未在正文编号引用中检测到。",
        "FIGURE_CAPTION_UNREFERENCED": "检测到图题，但正文中未检测到对应图号引用。",
        "TABLE_CAPTION_UNREFERENCED": "检测到表题，但正文中未检测到对应表号引用。",
        "REQUIRED_SECTION_MISSING_BY_REFERENCE": "参考格式要求的结构章节未在论文预览中检测到。",
        "KEYWORDS_COUNT_MISMATCH_BY_REFERENCE": "关键词数量疑似不符合参考格式要求。",
        "KEYWORDS_SEPARATOR_MISMATCH_BY_REFERENCE": "关键词分隔符疑似不符合参考格式要求。",
        "KEYWORDS_END_PUNCTUATION_BY_REFERENCE": "关键词末尾标点疑似不符合参考格式要求。",
        "FIGURE_CAPTION_PATTERN_MISMATCH_BY_REFERENCE": "图题编号格式疑似不符合参考格式要求。",
        "TABLE_CAPTION_PATTERN_MISMATCH_BY_REFERENCE": "表题编号格式疑似不符合参考格式要求。",
        "FIGURE_CAPTION_SPACE_MISMATCH_BY_REFERENCE": "图题编号与题名之间的空格疑似不符合参考格式要求。",
        "TABLE_CAPTION_SPACE_MISMATCH_BY_REFERENCE": "表题编号与题名之间的空格疑似不符合参考格式要求。",
        "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE": "参考文献条目疑似缺少 [J]/[M]/[D] 等类型标识。",
        "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE": "图对象附近未检测到明确图题，疑似需要复核。",
        "FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE": "图题位置疑似需要复核：参考格式通常要求图题置于图下。",
        "FIGURE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE": "图题与图对象的相邻关系疑似需要复核。",
        "TABLE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE": "表题位置疑似需要复核：参考格式通常要求表题置于表上。",
        "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE": "表题与表格的相邻关系疑似需要复核。",
        "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE": "正文行距疑似不符合参考格式要求。",
        "BODY_SIZE_MISMATCH_BY_REFERENCE": "正文字号疑似不符合参考格式要求。",
        "BODY_FONT_MISMATCH_BY_REFERENCE": "正文字体疑似不符合参考格式要求。",
        "BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE": "抽样正文段落的有效字体疑似不符合参考格式。",
        "BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE": "抽样正文段落的有效字号疑似不符合参考格式。",
        "BODY_EFFECTIVE_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE": "抽样正文段落的有效行距疑似不符合参考格式。",
        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE": "正文段落疑似未按参考格式设置为两端对齐。",
        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE": "正文段落首行缩进疑似不符合参考格式要求。",
        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE": "正文段落左右缩进疑似不符合参考格式要求。",
        "BODY_CN_FONT_MISMATCH_BY_REFERENCE": "正文中文字体疑似不符合参考格式要求。",
        "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE": "正文英文、数字或符号字体疑似不符合参考格式要求。",
        "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE": "图题字体疑似不符合参考格式要求。",
        "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE": "图题字号疑似不符合参考格式要求。",
        "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE": "表题字体疑似不符合参考格式要求。",
        "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE": "表题字号疑似不符合参考格式要求。",
        "PAGE_MARGIN_MISMATCH_BY_REFERENCE": "页边距疑似不符合参考格式要求。",
        "PAGE_NUMBER_FIELD_MISSING_BY_REFERENCE": "参考格式包含页码要求，但未在页眉/页脚 XML 中检测到 PAGE 域。",
    }
    if code in mapping:
        return mapping[code]
    if "HEADING" in code and "STYLE_MISMATCH" in code:
        return "抽样标题样式疑似不符合参考格式。"
    if "Reference format expects" in issue.message:
        return "参考格式要求与当前检测结果疑似不一致。"
    if "Sampled" in issue.message and "reference format" in issue.message:
        return "抽样样式疑似不符合参考格式，请在 Word/WPS 中复核。"
    if "caption" in issue.message.lower() and "manual review" in issue.message.lower():
        return "图题/表题位置疑似需要人工复核。"
    if "MANUAL_REVIEW" in code:
        return "该项需要人工复核，当前工具只能提供结构化提示。"
    return issue.message


def _customer_suggestion(issue: Issue) -> str:
    code = issue.id
    if "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE":
        return "请在 Word/WPS 中核对图题是否置于图下、表题是否置于表上；本提示仅基于 docx XML 顺序。"
    if code.startswith("CITATION"):
        return "请核对正文引用编号是否能在参考文献列表中找到，并检查是否有漏列或编号越界。"
    if code.endswith("_UNREFERENCED") or code == "REFERENCE_ITEM_UNCITED":
        return "请核对正文中是否需要引用该图表/文献，或该条目是否应保留。"
    if code == "REQUIRED_SECTION_MISSING_BY_REFERENCE":
        return "请确认该章节是否适用于本次提交范围；如适用，请在 Word/WPS 中核对结构顺序。"
    if code.startswith("KEYWORDS_"):
        return "请核对关键词数量、分隔符和末尾标点是否符合参考格式。"
    if "CAPTION_PATTERN" in code or "CAPTION_SPACE" in code:
        return "请核对图题/表题编号是否按参考格式编排，并确认编号与题名之间的空格。"
    if code == "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE":
        return "请核对参考文献条目是否需要 [J]/[M]/[D] 等类型标识。"
    if "EFFECTIVE" in code or ("HEADING" in code and "STYLE_MISMATCH" in code):
        return "请抽查对应段落样式；该项为抽样提示，不代表全文确定错误。"
    if code in {
        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
    }:
        return "请在 Word/WPS 中核对正文段落对齐方式、首行缩进、左右缩进和段前段后设置。"
    if code in {
        "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
        "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
        "BODY_SIZE_MISMATCH_BY_REFERENCE",
        "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
        "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
        "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
        "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
    }:
        return "请在 Word/WPS 中核对对应段落的中文字体、英文/数字字体和字号；样式继承导致的不确定项建议人工复核。"
    if code in {"BODY_LINE_SPACING_MISMATCH_BY_REFERENCE", "BODY_SIZE_MISMATCH_BY_REFERENCE", "BODY_FONT_MISMATCH_BY_REFERENCE"}:
        return "请对照参考格式，在 Word/WPS 中核对正文样式设置。"
    if code == "PAGE_MARGIN_MISMATCH_BY_REFERENCE":
        return "请在 Word/WPS 页面设置中核对上、下、左、右页边距。"
    if "PAGE_NUMBER" in code or "HEADER" in code or "FOOTER" in code:
        return "请在 Word/WPS 中核对页眉、页脚和页码位置、格式及起始页。"
    if "MANUAL_REVIEW" in code:
        return "请人工复核该项，当前版本不自动判定最终排版结论。"
    return issue.suggestion


def _metadata_suffix(issue: Issue) -> str:
    markers = []
    for marker in ("source_preview", "checkability", "confidence", "limitations"):
        value = _suggestion_marker(issue, marker)
        if value:
            markers.append(f"{marker}={value}")
    return (" " + "; ".join(markers)) if markers else ""


def _issue_action_priority(issue: Issue) -> str:
    code = issue.id
    suggestion = issue.suggestion.lower()
    category = normalize_issue_category(issue)
    if code == "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE":
        return "Manual Review Items"
    if "CAPTION_POSITION" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE":
        return "Suggested Review"
    if category == "manual_review" or "checkability=manual" in suggestion or "unsupported" in suggestion:
        return "Manual Review Items"
    if issue.severity in {"error", "warning"}:
        return "High Risk Format Issues"
    if code.endswith("_BY_REFERENCE") or "checkability=partial" in suggestion or "source_preview=" in suggestion:
        return "Suggested Review"
    return "Info Hints"


def _issue_action_code(issue: Issue) -> str:
    code = issue.id
    category = normalize_issue_category(issue)
    checkability = _suggestion_marker(issue, "checkability")
    if issue.severity == "error" or code.startswith("DOCX_PARSE"):
        return "P0"
    if "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE":
        return "P2"
    if issue.severity == "warning" or code in {"PAGE_MARGIN_MISMATCH_BY_REFERENCE", "PAGE_SIZE_MISMATCH_BY_REFERENCE"}:
        return "P1"
    if (
        checkability in {"manual", "partial", "unsupported"}
        or category in {"reference_heading_style", "reference_header_footer", "reference_caption_position", "reference_table_border", "manual_review"}
        or code.endswith("_BY_REFERENCE")
    ):
        return "P2"
    return "P3"


def _recommended_action(action_priority: str, issue: Issue | None = None) -> str:
    if issue is not None:
        code = issue.id
        if "CAPTION_POSITION" in code or "CAPTION_ADJACENCY" in code or code == "FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE":
            return "请在 Word/WPS 中核对图题是否置于图下、表题是否置于表上；该项为自动识别结果，建议最终核对。"
        if code.startswith("CITATION"):
            return "请核对正文引用编号是否能在参考文献列表中找到，并检查是否存在漏列、越界或编号不一致。"
        if code.endswith("_UNREFERENCED") or code == "REFERENCE_ITEM_UNCITED":
            return "请核对正文中是否需要引用该图表/文献，或该条目是否应保留。"
        if code == "REQUIRED_SECTION_MISSING_BY_REFERENCE":
            return "请先判断该章节是否适用于当前论文，再按参考格式核对章节结构。"
        if code.startswith("KEYWORDS_"):
            return "请核对关键词数量、分隔符和末尾标点是否符合参考格式。"
        if "CAPTION_PATTERN" in code or "CAPTION_SPACE" in code:
            return "请核对图题/表题编号格式以及编号与题名之间的空格。"
        if code == "REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE":
            return "请核对参考文献条目是否需要 [J]/[M]/[D] 等类型标识。"
        if "EFFECTIVE" in code or ("HEADING" in code and "STYLE_MISMATCH" in code):
            return "请在 Word/WPS 中抽查对应样式；该项为自动识别结果，建议最终核对。"
        if code in {
            "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE",
            "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE",
            "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE",
        }:
            return "建议在 Word/WPS 中核对正文段落对齐方式、首行缩进和左右缩进。"
        if code in {
            "BODY_CN_FONT_MISMATCH_BY_REFERENCE",
            "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE",
            "BODY_SIZE_MISMATCH_BY_REFERENCE",
            "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
            "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
            "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE",
            "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE",
        }:
            return "请将该段文字调整为参考格式要求的字体和字号；该项为自动识别结果，建议在 Word/WPS 中最终核对。"
        if code == "PAGE_MARGIN_MISMATCH_BY_REFERENCE":
            return "建议优先核对 Word 页面边距是否符合参考格式。"
        if code in {"BODY_FONT_MISMATCH_BY_REFERENCE", "BODY_SIZE_MISMATCH_BY_REFERENCE", "BODY_LINE_SPACING_MISMATCH_BY_REFERENCE"}:
            return "建议抽查正文字体、字号和行距是否符合参考格式。"
        if "CAPTION_POSITION" in code:
            return "建议在 Word/WPS 中人工核对图题或表题位置。"
        if code.startswith("TABLE_LEFT_RIGHT_BORDER"):
            return "建议在 Word/WPS 中检查表格左右边框设置。"
        if "PAGE_NUMBER" in code or "HEADER" in code or "FOOTER" in code:
            return "建议人工核对页眉、页脚和页码位置。"
    if action_priority == "High Risk Format Issues":
        return "建议优先人工核对，该问题较可能影响提交格式。"
    if action_priority == "Suggested Review":
        return "建议对照学校参考格式复核后再交付。"
    if action_priority == "Manual Review Items":
        return "需要人工复核，当前版本不能完全自动判断。"
    return "低优先级提示，可按本校格式要求决定是否处理。"


def _reference_basis(issue: Issue) -> str:
    source_preview = _suggestion_marker(issue, "source_preview")
    if source_preview:
        return f"参考格式依据：{_shorten(source_preview, 120)}"
    return "通用格式体检规则"


def _manual_review_hint_for_issue(issue: Issue) -> str:
    checkability = _suggestion_marker(issue, "checkability")
    if checkability == "auto":
        return "自动检查结果，重要问题建议交付前复核。"
    if checkability == "partial":
        return "只能部分自动判断，请在 Word/WPS 中查看实际排版。"
    if checkability == "manual":
        return "需要人工复核，当前版本不自动判定最终结论。"
    if checkability == "unsupported":
        return "当前解析器暂不支持自动判断，请作为人工清单项处理。"
    if issue.severity == "warning":
        return "建议交付给客户前复核。"
    return "如本校格式要求涉及该项，建议人工确认。"


def _source_rule_id(issue: Issue) -> str:
    if "source_preview=" not in issue.suggestion:
        return ""
    if issue.id.endswith("_BY_REFERENCE") or "_BY_REFERENCE_" in issue.id:
        return issue.id.rsplit("_BY_REFERENCE", 1)[0]
    return issue.id


def _suggestion_marker(issue: Issue, marker: str) -> str:
    token = f"{marker}="
    if token not in issue.suggestion:
        return ""
    return _shorten(issue.suggestion.split(token, 1)[1].split(";", 1)[0].strip(), 160)


def _format_customer_summary_md(summary: dict[str, object], snapshot: DocumentSnapshot) -> list[str]:
    readiness = summary.get("customer_readiness", {})
    ready = readiness if isinstance(readiness, dict) else {}
    severity_counts = summary.get("severity_counts", {})
    severities = severity_counts if isinstance(severity_counts, dict) else {}
    return [
        "## Customer Summary",
        "",
        "- mode: `reference_compare`",
        f"- thesis_file: `{snapshot.file_name}`",
        f"- reference_file: `{summary.get('reference_source_file', '')}`",
        f"- check_time: `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`",
        f"- automatic_issue_count: `{summary.get('issue_count', 0)}`",
        f"- manual_review_count: `{ready.get('manual_review_count', 0)}`",
        f"- unsupported_count: `{ready.get('unsupported_count', 0)}`",
        f"- high_priority_count: `{ready.get('high_priority_count', 0)}`",
        f"- medium_priority_count: `{ready.get('medium_priority_count', 0)}`",
        f"- info_count: `{ready.get('info_count', severities.get('info', 0))}`",
        "",
        "### Privacy Status",
        "",
        "- content_saved=false",
        "- reference_content_saved=false",
        "- preview_only=true",
        "- original_docx_packaged=false",
        "- reference_docx_packaged=false",
        "- absolute_paths_saved=false",
        "",
    ]


def _format_action_priority_md(issues: list[Issue]) -> list[str]:
    lines = [
        "### Action Priority",
        "",
        "Issues below are grouped for customer reading. The detailed category view remains after this section.",
        "",
    ]
    grouped = {name: [] for name in ACTION_PRIORITY_ORDER}
    for issue in issues:
        grouped[_issue_action_priority(issue)].append(issue)
    for group_name in ACTION_PRIORITY_ORDER:
        group = grouped[group_name]
        lines.extend([f"#### {group_name}", ""])
        if not group:
            lines.extend(["- none", ""])
            continue
        grouped_summaries, detail_issues = _split_grouped_for_report(group)
        for code, items in grouped_summaries:
            lines.extend(_format_grouped_issue_md(code, items))
        for issue in detail_issues:
            evidence = _shorten(issue.evidence or issue.snippet or "", 180)
            basis = _reference_basis(issue) or "local/default rule or general structure check"
            lines.extend(
                [
                    f"- `{issue.id}` / {issue.severity} / {issue.location}",
                    f"  - why: {_customer_message(issue)}",
                    f"  - evidence_preview: {evidence or 'none'}",
                    f"  - reference_basis: {basis}",
                    f"  - action: {_recommended_action(group_name, issue)}",
                ]
            )
        lines.append("")
    return lines


def _html_customer_summary(summary: dict[str, object], snapshot: DocumentSnapshot) -> str:
    readiness = summary.get("customer_readiness", {})
    ready = readiness if isinstance(readiness, dict) else {}
    rows = {
        "mode": "reference_compare",
        "thesis_file": snapshot.file_name,
        "reference_file": summary.get("reference_source_file", ""),
        "automatic_issue_count": summary.get("issue_count", 0),
        "manual_review_count": ready.get("manual_review_count", 0),
        "unsupported_count": ready.get("unsupported_count", 0),
        "high_priority_count": ready.get("high_priority_count", 0),
        "medium_priority_count": ready.get("medium_priority_count", 0),
        "info_count": ready.get("info_count", 0),
    }
    privacy = (
        "Privacy Status: content_saved=false; reference_content_saved=false; "
        "preview_only=true; original_docx_packaged=false; reference_docx_packaged=false."
    )
    return "<h2>Customer Summary</h2>" + _html_counts_table(rows) + f'<div class="notice">{_h(privacy)}</div>'


def _html_action_priority(issues: list[Issue]) -> str:
    grouped = {name: [] for name in ACTION_PRIORITY_ORDER}
    for issue in issues:
        grouped[_issue_action_priority(issue)].append(issue)
    blocks = ["<h2>Action Priority</h2>"]
    for group_name in ACTION_PRIORITY_ORDER:
        rows = build_issue_rows(grouped[group_name])
        blocks.append(f"<h3>{_h(group_name)}</h3>")
        blocks.append(_html_issue_table(rows))
    return "".join(blocks)


def _shorten(text: object, limit: int) -> str:
    value = str(text).replace("\n", " ").strip()
    if len(value) <= limit:
        return value
    return value[: limit - 3].rstrip() + "..."


def _format_audit_checklist(reference_profile: ReferenceProfile) -> list[str]:
    groups = (
        ("auto", "Auto-checkable Rules"),
        ("partial", "Partially Checkable Rules"),
        ("manual", "Manual Review Rules"),
        ("unsupported", "Unsupported Rules"),
    )
    lines = [
        "## Reference Recognition",
        "",
        f"- source_file: `{reference_profile.source_file}`",
        f"- reference_kind: `{reference_profile.reference_kind or reference_profile.source_type}`",
        f"- confidence: `{reference_profile.reference_kind_confidence}`",
        "- privacy_note: short previews only; full reference-format text is not saved.",
        "",
    ]
    for checkability, title in groups:
        rules = [rule for rule in reference_profile.rules if rule.checkability == checkability]
        lines.extend([f"## {title}", ""])
        if not rules:
            lines.extend(["- none", ""])
            continue
        for rule in rules:
            limitations = "; ".join(rule.limitations) if rule.limitations else "none"
            lines.extend(
                [
                    f"- id/name: `{rule.code}`",
                    f"  - expected: `{_shorten(rule.expected, 140)}`",
                    f"  - source_preview: {_shorten(rule.source_preview, 140)}",
                    f"  - confidence: `{rule.confidence}`",
                    f"  - checkability: `{rule.checkability}`",
                    f"  - limitations: {limitations}",
                    f"  - manual_review_tip: {_manual_review_tip(rule.checkability)}",
                    "  - privacy_note: preview only; no full thesis or reference text stored.",
                ]
            )
        lines.append("")
    return lines


def _manual_review_tip(checkability: str) -> str:
    if checkability == "auto":
        return "Automatic issue is still a formatting risk hint; confirm important items in Word/WPS."
    if checkability == "partial":
        return "Use the automatic finding as a pointer, then verify visual layout or school-specific exceptions manually."
    if checkability == "manual":
        return "Open the thesis and reference format side by side and record the final human judgment."
    return "Current parser cannot check this rule reliably; treat it as an explicit manual checklist item."


def _format_counts(counts: dict[str, int]) -> list[str]:
    return [f"- `{key}`：{counts.get(key, 0)}" for key in ["error", "warning", "info"]]


def _format_previews(snapshot: DocumentSnapshot) -> list[str]:
    previews = [p for p in snapshot.paragraphs if p.text_preview]
    if not previews:
        return ["- 无可展示短片段"]
    return [f"- 第 {paragraph.index} 段：{paragraph.text_preview}" for paragraph in previews]


def _format_category_counts(counts: dict[str, int]) -> list[str]:
    lines: list[str] = []
    for category in CATEGORY_ORDER:
        count = counts.get(category, 0)
        if count:
            lines.append(f"- {CATEGORY_LABELS[category]}：{count}")
    return lines or ["- 暂无分类问题"]


def _html_card(label: str, value: object) -> str:
    return f'<div class="card"><div class="label">{_h(label)}</div><div class="value">{_h(value)}</div></div>'


def _html_counts_table(counts: object) -> str:
    if not isinstance(counts, dict):
        return "<p>暂无统计</p>"
    rows = "".join(f"<tr><td>{_h(key)}</td><td>{_h(value)}</td></tr>" for key, value in counts.items())
    return f"<table><thead><tr><th>名称</th><th>数量</th></tr></thead><tbody>{rows}</tbody></table>"


def _html_preview_table(snapshot: DocumentSnapshot) -> str:
    rows = []
    for paragraph in snapshot.paragraphs:
        if paragraph.text_preview:
            rows.append(f"<tr><td>{paragraph.index}</td><td>{_h(paragraph.text_preview)}</td></tr>")
    if not rows:
        return "<p>无可展示短片段</p>"
    return "<table><thead><tr><th>段落</th><th>短片段</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def _html_customer_issue_table(rows: list[dict[str, str]]) -> str:
    if not rows:
        return "<p>未发现需要列出的格式风险。建议人工复核后交付。</p>"
    rows = _display_rows_for_report(rows)
    table_rows = []
    for index, row in enumerate(rows, start=1):
        table_rows.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{_h(_customer_priority_label(row.get('action_priority', '')))}</td>"
            f"<td>{_h(_clean_customer_text(row.get('location', '')))}</td>"
            f"<td>{_h(_clean_customer_text(row.get('message', '')))}</td>"
            f"<td>{_h(_customer_evidence(row.get('evidence_preview', '')))}</td>"
            f"<td>{_h(_customer_action_text(row))}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>序号</th><th>优先级</th><th>问题位置</th>"
        "<th>问题说明</th><th>证据片段</th><th>修改建议</th></tr></thead><tbody>"
        + "".join(table_rows)
        + "</tbody></table>"
    )


def _html_issue_table(rows: list[dict[str, str]]) -> str:
    if not rows:
        return "<p>未发现结构类问题。建议人工复核后交付。</p>"
    rows = _display_rows_for_report(rows)
    table_rows = []
    for index, row in enumerate(rows, start=1):
        table_rows.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td><span class=\"badge\">{_h(row['severity'])}</span></td>"
            f"<td>{_h(row['category'])}</td>"
            f"<td>{_h(row['code'])}</td>"
            f"<td>{_h(row['location'])}</td>"
            f"<td>{_h(row['message'])}</td>"
            f"<td>{_h(row['evidence_preview'])}</td>"
            f"<td>{_h(row.get('recommended_action') or row['suggestion'])}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>序号</th><th>严重程度</th><th>类别</th><th>Issue Code</th>"
        "<th>位置</th><th>问题说明</th><th>证据短片段</th><th>建议</th></tr></thead><tbody>"
        + "".join(table_rows)
        + "</tbody></table>"
    )


def _display_rows_for_report(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    by_code: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_code.setdefault(row["code"], []).append(row)

    display_rows: list[dict[str, str]] = []
    summarized: set[str] = set()
    for row in rows:
        code = row["code"]
        grouped = by_code.get(code, [])
        if code in REPORT_GROUPED_CODES and len(grouped) > 1:
            if code not in summarized:
                display_rows.append(_grouped_issue_row(code, grouped))
                display_rows.extend(grouped[:5])
                summarized.add(code)
            continue
        display_rows.append(row)
    return display_rows


def _grouped_issue_row(code: str, rows: list[dict[str, str]]) -> dict[str, str]:
    if code == "TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE":
        message = f"共有 {len(rows)} 个表格需要人工复核表题位置。"
        evidence = "下方保留具体表题样例；完整逐条明细保留在技术明细表。"
    elif code in REPORT_GROUPED_CODES:
        message = f"共有 {len(rows)} 个{_grouped_issue_label(code)}。"
        evidence = "下方保留部分具体样例；完整逐条明细保留在技术明细表。"
    else:
        message = f"共有 {len(rows)} 个同类问题。"
        evidence = "完整逐条明细保留在技术明细表。"
    return {
        "severity": "info",
        "category": rows[0].get("category", ""),
        "code": code,
        "location": "grouped",
        "message": message,
        "evidence_preview": evidence,
        "suggestion": "请结合技术明细表逐条复核。",
        "action_priority": "P2",
        "recommended_action": "请先核对下方具体样例，再结合技术明细表逐条复核。",
    }


def _customer_priority_label(value: str) -> str:
    return {
        "P0": "P0 优先处理",
        "P1": "P1 优先处理",
        "P2": "P2 建议复核",
        "P3": "P3 低优先级",
    }.get(value, value or "P3 低优先级")


def _customer_action_text(row: dict[str, str]) -> str:
    action = row.get("recommended_action") or row.get("suggestion") or "请在 Word/WPS 中核对该处格式。"
    action = _clean_customer_text(action)
    if not action:
        return "请在 Word/WPS 中核对该处格式。"
    if "建议" in action or "请" in action:
        return action
    return f"请在 Word/WPS 中核对：{action}"


def _customer_evidence(value: object) -> str:
    text = _clean_customer_text(value)
    if not text:
        return ""
    if "preview=" in text:
        preview = text.split("preview=", 1)[1].split("|", 1)[0].strip()
        return _shorten(f"自动识别样例：{preview}", 160)
    if any(token in text for token in ("role=", "align=", "cn_font=", "latin_font=", "firstLine")):
        return "该项为自动识别结果，建议在 Word/WPS 中最终核对。"
    return _shorten(text, 180)


def _clean_customer_text(value: object) -> str:
    text = str(value).replace("\n", " ").strip()
    replacements = {
        "docx XML": "文档结构",
        "XML": "文档结构",
        "run-level": "局部文字",
        "checkability": "可复核性",
        "source_rule_id": "规则编号",
        "source_preview": "参考格式依据",
        "heuristic": "自动识别",
        "parser": "解析器",
        "twips": "Word 内部单位",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return _shorten(text, 220)


def _grouped_issue_label(code: str) -> str:
    return {
        "BODY_ALIGNMENT_MISMATCH_BY_REFERENCE": "正文段落疑似未设置为两端对齐",
        "BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE": "正文段落首行缩进疑似不符合要求",
        "BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE": "正文段落左右缩进疑似不符合要求",
        "BODY_CN_FONT_MISMATCH_BY_REFERENCE": "正文中文字体疑似不符合要求",
        "BODY_LATIN_FONT_MISMATCH_BY_REFERENCE": "正文英文/数字字体疑似不符合要求",
        "BODY_SIZE_MISMATCH_BY_REFERENCE": "正文字号疑似不符合要求",
        "FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE": "图题字体疑似不符合要求",
        "FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE": "图题字号疑似不符合要求",
        "TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE": "表题字体疑似不符合要求",
        "TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE": "表题字号疑似不符合要求",
    }.get(code, "同类格式问题")


def _format_reference_mode_md(summary: dict[str, object]) -> list[str]:
    profile = summary.get("reference_profile", {})
    profile_counts = profile if isinstance(profile, dict) else {}
    return [
        "",
        "## 8. 参考格式对照审查",
        "",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- reference_kind：`{summary.get('reference_kind', '')}`",
        f"- reference_kind_confidence：{summary.get('reference_kind_confidence', 0)}",
        f"- 判断类型：`{summary.get('reference_source_type', '')}`",
        f"- 提取规则数：{summary.get('reference_rule_count', 0)}",
        f"- auto：{profile_counts.get('auto_count', 0)}",
        f"- partial：{profile_counts.get('partial_count', 0)}",
        f"- manual：{profile_counts.get('manual_count', 0)}",
        f"- unsupported：{profile_counts.get('unsupported_count', 0)}",
        f"- 低置信度规则数：{summary.get('reference_low_confidence_rule_count', 0)}",
        f"- 参考格式相关 issue 数：{summary.get('template_issue_count', 0)}",
        f"- 暂不可自动判断项：{summary.get('unchecked_rule_count', 0)}",
        f"- 标题样式抽样数：{summary.get('heading_style_sample_count', 0)}",
        f"- 标题样式疑似不匹配数：{summary.get('heading_style_mismatch_count', 0)}",
        f"- 标题角色统计：`{summary.get('heading_role_counts', {})}`",
        "",
        "### 标题样式对照",
        "",
        "本组检查依据参考格式中抽取出的字体、字号、对齐、行距和段前段后规则，对论文题目、章标题、一级/二级/三级标题进行抽样式风险提示。结果只表示建议人工复核，不替代学校、学院或导师的最终判断；证据只保留短 preview。",
        "",
        "参考格式规则提取为启发式结果，只用于格式、结构、样式和编号对照，不代表学校或期刊最终审查结论。",
        "",
    ]


def _html_reference_mode(summary: dict[str, object]) -> str:
    profile = summary.get("reference_profile", {})
    profile_counts = profile if isinstance(profile, dict) else {}
    rows = {
        "参考格式文件": summary.get("reference_source_file", ""),
        "reference_kind": summary.get("reference_kind", ""),
        "reference_kind_confidence": summary.get("reference_kind_confidence", 0),
        "判断类型": summary.get("reference_source_type", ""),
        "提取规则数": summary.get("reference_rule_count", 0),
        "auto": profile_counts.get("auto_count", 0),
        "partial": profile_counts.get("partial_count", 0),
        "manual": profile_counts.get("manual_count", 0),
        "unsupported": profile_counts.get("unsupported_count", 0),
        "低置信度规则数": summary.get("reference_low_confidence_rule_count", 0),
        "参考格式相关 issue 数": summary.get("template_issue_count", 0),
        "暂不可自动判断项": summary.get("unchecked_rule_count", 0),
        "标题样式抽样数": summary.get("heading_style_sample_count", 0),
        "标题样式疑似不匹配数": summary.get("heading_style_mismatch_count", 0),
        "标题角色统计": summary.get("heading_role_counts", {}),
    }
    return (
        "<h2>参考格式对照审查</h2>"
        + _html_counts_table(rows)
        + '<div class="notice">参考格式规则提取为启发式结果，只用于格式、结构、样式和编号对照，不代表学校或期刊最终审查结论。</div>'
    )


def _h(value: object) -> str:
    return html.escape(str(value), quote=True)


def _location_number(location: str) -> int:
    match = re.search(r"(\d+)", location)
    return int(match.group(1)) if match else 999_999


# Day24 customer-facing Chinese rendering overrides.
# The raw issue rows and JSON reports intentionally keep technical fields for auditability.

_DAY24_LOCATION_REPLACEMENTS = {
    "body before reference section": "参考文献前正文区域",
    "sampled body paragraphs": "抽样正文段落",
    "page margins": "页面边距",
    "page setup": "页面设置",
    "document structure": "文档结构",
    "body style": "正文样式",
    "figure captions": "图题",
    "table captions": "表题",
    "keywords": "关键词",
    "grouped": "同类问题汇总",
    "reference list": "参考文献列表",
    "references": "参考文献",
    "header": "页眉",
    "footer": "页脚",
    "footer PAGE field": "页脚页码域",
    "field": "域",
}


def _day24_clean_location(value: object) -> str:
    text = str(value or "").strip()
    for source, target in _DAY24_LOCATION_REPLACEMENTS.items():
        text = re.sub(re.escape(source), target, text, flags=re.IGNORECASE)
    text = re.sub(r"\bparagraph\s+(\d+)\b", r"第 \1 段附近", text, flags=re.IGNORECASE)
    text = re.sub(r"\bheading\s+(\d+)\b", r"第 \1 个标题附近", text, flags=re.IGNORECASE)
    return text or "文档相应位置"


def _day24_issue_text(issue: Issue) -> tuple[str, str]:
    code = issue.id
    category = normalize_issue_category(issue)
    if "ABSTRACT" in code:
        return "摘要部分可能不完整或格式不符合参考要求。", "请按学校模板补齐摘要，并核对摘要标题、字体、字号和段落格式。"
    if "KEYWORD" in code:
        return "关键词部分可能不完整或格式不符合参考要求。", "请按学校模板补齐关键词，并核对分隔符、字体、字号和段落格式。"
    if "HEADING" in code:
        return "标题层级或标题样式可能与参考格式不一致。", "请在 Word/WPS 中核对对应标题的级别、字体、字号、对齐方式和段前段后。"
    if "PAGE_SIZE" in code:
        return "页面纸张大小可能与参考格式不一致。", "请在页面设置中核对纸张大小，通常应按参考格式设为 A4。"
    if "MARGIN" in code:
        return "页面边距可能与参考格式不一致。", "请在页面设置中核对上、下、左、右边距。"
    if "HEADER" in code or "FOOTER" in code or "PAGE_NUMBER" in code:
        return "页眉、页脚或页码设置可能与参考格式不一致。", "请在 Word/WPS 中核对页眉文字、页脚页码和页码位置。"
    if "CAPTION_ADJACENCY_MANUAL_REVIEW" in code:
        return "图题或表题位置疑似需要复核。", "请在 Word/WPS 中核对图题、表题与对应图表的位置关系。"
    if "FIGURE" in code and "CAPTION" in code:
        return "图题编号、位置或文字格式需要复核。", "请逐个核对图题是否紧邻对应图片，并检查编号、字体和字号。"
    if "TABLE" in code and "CAPTION" in code:
        return "表题编号、位置或文字格式需要复核。", "请逐个核对表题是否紧邻对应表格，并检查编号、字体和字号。"
    if "TABLE" in code and "BORDER" in code:
        return "表格线条或边框样式可能与参考格式不一致。", "请按学校模板核对表格边框，必要时手动调整三线表或外框线。"
    if "BODY" in code and "FONT" in code:
        return "正文文字字体可能与参考格式不一致。", "请抽查正文段落的中文字体、英文字体和数字字体。"
    if "BODY" in code and "SIZE" in code:
        return "正文字号可能与参考格式不一致。", "请抽查正文段落字号，并按参考格式统一。"
    if "BODY" in code and ("INDENT" in code or "ALIGNMENT" in code):
        return "正文段落缩进或对齐方式可能与参考格式不一致。", "请核对正文首行缩进、左右缩进和两端对齐设置。"
    if "LINE_SPACING" in code or "PARAGRAPH_SPACING" in code:
        return "段落行距或段前段后可能与参考格式不一致。", "请按参考格式统一设置行距、段前和段后。"
    if "CITATION_WITHOUT_REFERENCE" in code:
        return "正文引用编号在参考文献列表中未找到对应条目。", "请核对正文引用编号，并在参考文献列表中补齐或修正对应条目。"
    if "REFERENCE_ITEM_UNCITED" in code or "WITHOUT_BODY_CITATION" in code:
        return "参考文献列表中有条目未在正文中识别到对应引用。", "请核对参考文献列表与正文引用是否一一对应，必要时补引、删减或调整编号。"
    if "REFERENCE" in code or "CITATION" in code:
        return "参考文献或正文引用存在需要人工核对的项目。", "请对照正文引用和文末参考文献，核对编号、顺序、缺漏和格式。"
    if "REQUIRED_SECTION" in code:
        return "论文结构中有参考格式要求的章节未被自动识别。", "请核对论文是否包含学校模板要求的章节标题，并确认标题写法一致。"
    if category == "manual_review":
        return "该项目需要人工复核，自动检查只能给出提示。", "请在 Word/WPS 中结合学校模板逐项确认。"
    return "该处格式存在需要复核的风险。", "请对照学校或学院参考格式，在 Word/WPS 中人工核对。"


def _customer_message(issue: Issue) -> str:
    return _day24_issue_text(issue)[0]


def _customer_suggestion(issue: Issue) -> str:
    return _day24_issue_text(issue)[1]


def _recommended_action(action_priority: str, issue: Issue | None = None) -> str:
    if issue is not None:
        return _customer_suggestion(issue)
    return {
        "high": "建议优先处理，避免影响提交前格式检查。",
        "medium": "建议人工复核后处理。",
        "low": "可在完成主要问题后再统一检查。",
    }.get(action_priority, "请对照参考格式人工复核。")


def _customer_priority_label(value: str) -> str:
    return {
        "P0": "P1 优先处理",
        "P1": "P1 优先处理",
        "P2": "P2 建议复核",
        "P3": "P3 低优先级",
    }.get(value, value or "P3 低优先级")


def _clean_customer_text(value: object) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if not text:
        return ""
    replacements = {
        "expected": "参考要求",
        "detected": "检测结果",
        "missing": "未识别到",
        "mismatch": "不一致",
        "manual review": "人工复核",
        "warning": "提醒",
        "error": "需处理",
        "info": "提示",
        "message": "说明",
        "action": "建议",
        "confidence": "可信度",
        "limitation": "限制说明",
        "heuristic": "自动识别",
        "parser": "解析程序",
        "XML": "文档结构",
        "run-level": "局部文字",
        "docx XML": "文档结构",
        "twips": "Word 内部单位",
        "field": "域",
        "footer PAGE 域": "页脚页码域",
        "footer PAGE field": "页脚页码域",
        "source_rule_id": "规则编号",
        "source_preview": "参考格式依据",
        "reference_basis": "参考依据",
        "checkability": "可复核性",
        "evidence_preview": "证据片段",
        "recommended_action": "修改建议",
        "technical_details": "技术明细",
        "customer_visible_group": "客户可读分组",
        "Body references figure": "正文提到了图",
        "Figure caption position may differ from the reference format.": "图题位置可能与参考格式不一致。",
        "Review figure/table caption placement in Word/WPS.": "请在 Word/WPS 中核对图题、表题与图表的位置关系。",
        "but no matching figure caption was 检测结果": "但未识别到匹配的图题",
        "Body references table": "正文提到了表",
        "Table caption position may differ from the reference format.": "表题位置可能与参考格式不一致。",
        "but no matching table caption was 检测结果": "但未识别到匹配的表题",
        "Section was not 检测结果 in thesis preview text.": "论文预览文本中未识别到该结构章节。",
        "half-points": "半磅单位",
    }
    for source, target in replacements.items():
        text = re.sub(re.escape(source), target, text, flags=re.IGNORECASE)
    text = _day24_clean_location(text)
    text = re.sub(
        r"\b(source_rule_id|source_preview|reference_basis|checkability|confidence|limitations?|evidence_preview|recommended_action|technical_details|customer_visible_group)\s*=\s*[^;|]+[;|]?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" ;|")
    return _shorten(text, 220)


def _customer_evidence(value: object) -> str:
    text = _clean_customer_text(value)
    if not text:
        return "未保留原文，仅保留自动检查定位。"
    if any(token in text for token in ("role=", "align=", "cn_font=", "latin_font=", "firstLine")):
        return "该项来自自动抽样识别，建议在 Word/WPS 中最终核对。"
    return _shorten(text, 180)


def _customer_action_text(row: dict[str, str]) -> str:
    text = _clean_customer_text(row.get("recommended_action") or row.get("suggestion") or "")
    return text or "请对照学校或学院参考格式，在 Word/WPS 中人工核对。"


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    clean_rows = _day25_dedupe_customer_rows(_display_rows_for_report(rows))
    if limit is not None:
        return clean_rows[:limit]
    return clean_rows


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    if not rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    _clean_customer_text(row.get("customer_location") or row.get("location", "")),
                    _clean_customer_text(row.get("message", "")),
                    _customer_evidence(row.get("evidence_preview", "")),
                    _customer_action_text(row),
                ]
            )
            + " |"
        )
    return lines


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    if not rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        body.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{_h(_customer_priority_label(row.get('action_priority', '')))}</td>"
            f"<td>{_h(_clean_customer_text(row.get('customer_location') or row.get('location', '')))}</td>"
            f"<td>{_h(_clean_customer_text(row.get('message', '')))}</td>"
            f"<td>{_h(_customer_evidence(row.get('evidence_preview', '')))}</td>"
            f"<td>{_h(_customer_action_text(row))}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>序号</th><th>修改优先级</th><th>问题位置</th>"
        "<th>问题说明</th><th>证据片段</th><th>修改建议</th></tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def _html_issue_table(rows: list[dict[str, str]]) -> str:
    return _html_customer_table(rows, empty_text="未发现需要列出的格式问题。")


def _format_reference_mode_md(summary: dict[str, object]) -> list[str]:
    return [
        "",
        "## 技术明细说明",
        "",
        "本报告正文只展示客户容易理解的检查结论。更细的规则来源、抽样依据和程序字段，已保留在技术明细文件中，供复核时使用。",
        "",
    ]


def _html_reference_mode(summary: dict[str, object]) -> str:
    return (
        "<h2>技术明细说明</h2>"
        '<div class="notice">本报告正文只展示客户容易理解的检查结论。更细的规则来源、抽样依据和程序字段，已保留在技术明细文件中，供复核时使用。</div>'
    )


def _day24_typography_overview_md(summary: dict[str, object]) -> list[str]:
    items = [
        ("正文两端对齐问题", summary.get("body_alignment_issue_count", 0)),
        ("正文首行缩进问题", summary.get("body_indent_issue_count", 0)),
        ("正文字体问题", summary.get("body_font_issue_count", 0)),
        ("正文字号问题", summary.get("body_size_issue_count", 0)),
        ("图题字体字号问题", summary.get("figure_caption_typography_issue_count", 0)),
        ("表题字体字号问题", summary.get("table_caption_typography_issue_count", 0)),
    ]
    lines = ["## 字体字号与段落格式概览", ""]
    lines.extend(f"- {name}：{count}" for name, count in items)
    lines.append("")
    return lines


def _day24_typography_overview_html(summary: dict[str, object]) -> str:
    rows = {
        "正文两端对齐问题": summary.get("body_alignment_issue_count", 0),
        "正文首行缩进问题": summary.get("body_indent_issue_count", 0),
        "正文字体问题": summary.get("body_font_issue_count", 0),
        "正文字号问题": summary.get("body_size_issue_count", 0),
        "图题字体字号问题": summary.get("figure_caption_typography_issue_count", 0),
        "表题字体字号问题": summary.get("table_caption_typography_issue_count", 0),
    }
    return "<h2>字体字号与段落格式概览</h2>" + _html_counts_table(rows)


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    rows = build_issue_rows(issues)
    rows = enrich_customer_locations(rows, snapshot)
    priority_rows = _rows_by_action(rows, {"P0", "P1"})
    manual_rows = _rows_by_action(rows, {"P2"})
    low_rows = _rows_by_action(rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{summary.get('issue_count', 0)}",
        f"- 建议优先处理：{len(priority_rows)}",
        f"- 建议人工复核：{len(manual_rows)}",
        f"- 低优先级提示：{len(low_rows)}",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 修改优先级说明",
        "",
        "- P1 优先处理：建议先改，通常会影响提交前格式观感。",
        "- P2 建议复核：自动检查能定位风险，但需要人工确认。",
        "- P3 低优先级：完成主要问题后再统一检查。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    rows = build_issue_rows(issues)
    rows = enrich_customer_locations(rows, snapshot)
    priority_rows = _rows_by_action(rows, {"P0", "P1"})
    manual_rows = _rows_by_action(rows, {"P2"})
    low_rows = _rows_by_action(rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{_h(summary.get('issue_count', 0))}</div></div>
    <div class="card"><div class="label">建议优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">建议人工复核</div><div class="value">{len(manual_rows)}</div></div>
  </div>
  <div class="notice">报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。检查结果用于提交前格式复核，最终以学校、学院或导师要求为准。</div>

  <h2>修改优先级说明</h2>
  <div class="notice">P1 优先处理：建议先改。P2 建议复核：需要人工确认。P3 低优先级：完成主要问题后再统一检查。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


# Final Day27 customer-facing polish overrides.
# Keep these at the end of the module so they win over older Day-specific overrides above.


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    display_rows = prepare_customer_rows(_day25_dedupe_customer_rows(_display_rows_for_report(rows)))
    if limit is not None:
        return display_rows[:limit]
    return display_rows


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    if not rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    if not rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(_day24_display_rows(rows, limit), start=1):
        body.append(_day27_customer_row_html(index, row))
    return _day27_customer_table_html("".join(body))


# Day30 true EOF override marker.
def _day30_customer_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    from thesis_doctor.customer_display import prepare_customer_rows as _prepare_customer_rows

    return _prepare_customer_rows(rows)


def _day30_rows_by_priority(rows: list[dict[str, str]], priorities: set[str]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("action_priority") in priorities]


def _day30_table_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    return rows[:limit] if limit is not None else rows


def _day24_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    return _day30_table_rows(_day30_customer_rows(rows), limit)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_table_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_table_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _day27_typography_details_html(rows: list[dict[str, str]], limit: int = 10) -> str:
    return '<div class="notice">字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。</div>'


def _day27_typography_details_md(rows: list[dict[str, str]], limit: int = 10) -> list[str]:
    return ["", "字体字号与段落格式问题已纳入上方统一客户问题清单；本处仅保留聚合概览，避免同一问题重复出现。", ""]


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">P1 优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">P2 建议复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">P3 低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>修改优先级说明</h2>
  <div class="notice">P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。P3：完成主要问题后再统一检查。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- P1 优先处理：{len(priority_rows)}",
        f"- P2 建议复核：{len(manual_rows)}",
        f"- P3 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 修改优先级说明",
        "",
        "- P1：检测值和参考要求明确、或引用编号缺失/越界等强证据问题。",
        "- P2：图题表题位置、页眉页脚、规则无法完全自动确认等人工复核问题。",
        "- P3：完成主要问题后再统一检查。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")
 
 
# Day30 physical EOF table-render overrides. These must stay at the very end so
# direct helper calls and full report generation use the same customer issue list.
def _day30_display_rows(rows: list[dict[str, str]], limit: int | None = None) -> list[dict[str, str]]:
    if not rows:
        return []
    prepared = rows if any("customer_message" in row or "customer_action" in row for row in rows) else _day30_customer_rows(rows)
    return _day30_table_rows(prepared, limit)


def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = "".join(_day27_customer_row_html(index, row) for index, row in enumerate(display_rows, start=1))
    return _day27_customer_table_html(body)


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 修改优先级 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _customer_priority_label(row.get("action_priority", "")),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines
 
# Day31 physical EOF report/table overrides.
def _html_customer_table(
    rows: list[dict[str, str]],
    *,
    empty_text: str = "暂未发现需要列出的项目。",
    limit: int | None = None,
) -> str:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return f"<p>{_h(empty_text)}</p>"
    body = []
    for index, row in enumerate(display_rows, start=1):
        body.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{_h(row.get('customer_location', ''))}</td>"
            f"<td>{_h(row.get('customer_message', row.get('message', '')))}</td>"
            f"<td>{_h(row.get('customer_evidence', ''))}</td>"
            f"<td>{_h(row.get('customer_action', ''))}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>序号</th><th>问题位置</th><th>问题说明</th>"
        "<th>证据片段</th><th>修改建议</th></tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def _format_customer_rows_md(
    rows: list[dict[str, str]],
    *,
    empty_text: str,
    limit: int | None = None,
) -> list[str]:
    display_rows = _day30_display_rows(rows, limit)
    if not display_rows:
        return [empty_text]
    lines = ["| 序号 | 问题位置 | 问题说明 | 证据片段 | 修改建议 |", "| --- | --- | --- | --- | --- |"]
    for index, row in enumerate(display_rows, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    row.get("customer_location", ""),
                    row.get("customer_message", row.get("message", "")),
                    row.get("customer_evidence", ""),
                    row.get("customer_action", ""),
                ]
            )
            + " |"
        )
    return lines


def _write_reference_report_html(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>论文格式体检报告</title>
  <style>
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; }}
    h2 {{ margin-top: 30px; font-size: 20px; border-bottom: 1px solid #d9e2ec; padding-bottom: 8px; }}
    h3 {{ margin-top: 22px; font-size: 16px; }}
    .meta {{ color: #52606d; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
    .card {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .label {{ color: #627d98; font-size: 12px; }}
    .value {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e2ec; }}
    th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #edf2f7; padding: 8px; font-size: 13px; }}
    th {{ background: #f0f4f8; }}
    .notice {{ background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; line-height: 1.7; }}
  </style>
</head>
<body>
<main>
  <h1>论文格式体检报告</h1>
  <div class="meta">生成时间：{_h(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>

  <h2>检查结论</h2>
  <div class="grid">
    <div class="card"><div class="label">被检查文件</div><div class="value">{_h(snapshot.file_name)}</div></div>
    <div class="card"><div class="label">发现问题</div><div class="value">{len(customer_rows)}</div></div>
    <div class="card"><div class="label">优先处理</div><div class="value">{len(priority_rows)}</div></div>
    <div class="card"><div class="label">人工复核</div><div class="value">{len(manual_rows)}</div></div>
    <div class="card"><div class="label">低优先级</div><div class="value">{len(low_rows)}</div></div>
    <div class="card"><div class="label">技术检查记录</div><div class="value">{len(raw_rows)}</div></div>
  </div>
  <div class="notice">“发现问题”按客户可见问题去重后统计；技术检查记录保留完整底层 issue，便于开发和复核追溯。</div>

  <h2>问题清单</h2>
  <h3>建议优先处理</h3>
  {_html_customer_table(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12)}
  {_day24_typography_overview_html(summary)}
  {_day27_typography_details_html(customer_rows)}
  <h3>建议人工复核</h3>
  {_html_customer_table(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12)}
  <h3>低优先级提示</h3>
  {_html_customer_table(low_rows, empty_text="暂未发现低优先级提示。", limit=8)}

  <h2>交付边界</h2>
  <div class="notice">本工具只做格式体检、结构检查和一致性风险提示；不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。</div>

  {_html_reference_mode(summary)}
</main>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")


def _write_reference_report_md(
    path: Path,
    snapshot: DocumentSnapshot,
    issues: list[Issue],
    summary: dict[str, object],
) -> None:
    raw_rows = enrich_customer_locations(build_issue_rows(issues), snapshot)
    customer_rows = _day30_customer_rows(raw_rows)
    priority_rows = _day30_rows_by_priority(customer_rows, {"P0", "P1"})
    manual_rows = _day30_rows_by_priority(customer_rows, {"P2"})
    low_rows = _day30_rows_by_priority(customer_rows, {"P3"})
    lines = [
        "# 论文格式体检报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 检查结论",
        "",
        f"- 被检查文件：`{snapshot.file_name}`",
        f"- 参考格式文件：`{summary.get('reference_source_file', '')}`",
        f"- 发现问题数量：{len(customer_rows)}",
        f"- 优先处理：{len(priority_rows)}",
        f"- 人工复核：{len(manual_rows)}",
        f"- 低优先级：{len(low_rows)}",
        f"- 技术检查记录：{len(raw_rows)} 条",
        "- 报告只保留短定位片段和统计信息，不保存论文全文或参考格式全文。",
        "",
        "## 问题清单",
        "",
        "### 建议优先处理",
        "",
    ]
    lines.extend(_format_customer_rows_md(priority_rows, empty_text="暂未发现需要优先处理的问题。", limit=12))
    lines.extend([""])
    lines.extend(_day24_typography_overview_md(summary))
    lines.extend(_day27_typography_details_md(customer_rows))
    lines.extend(["", "### 建议人工复核", ""])
    lines.extend(_format_customer_rows_md(manual_rows, empty_text="暂未发现集中人工复核项。", limit=12))
    lines.extend(["", "### 低优先级提示", ""])
    lines.extend(_format_customer_rows_md(low_rows, empty_text="暂未发现低优先级提示。", limit=8))
    lines.extend(
        [
            "",
            "## 交付边界",
            "",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "- 图题、表题和页眉页脚等项目可能受 Word/WPS 版式影响，建议最终人工复核。",
            "",
            "## 输出文件说明",
            "",
            "- 网页报告：适合直接打开阅读。",
            "- 客户问题清单：第一张表给客户看，第二张表保留完整技术明细。",
            "- 文本版报告：内容与网页报告一致，便于归档。",
            "",
        ]
    )
    lines.extend(_format_reference_mode_md(summary))
    path.write_text("\n".join(lines), encoding="utf-8")
