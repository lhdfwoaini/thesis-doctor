from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from thesis_doctor.customer_display import customer_display_row, prepare_customer_rows
from thesis_doctor.models import Issue


CUSTOMER_ISSUE_HEADERS = [
    "优先级",
    "问题位置",
    "问题说明",
    "证据片段",
    "修改建议",
]

ISSUE_HEADERS = [
    "action_priority",
    "customer_visible_group",
    "severity",
    "code",
    "location",
    "message",
    "evidence_preview",
    "reference_basis",
    "recommended_action",
    "manual_review_hint",
    "checkability",
    "source_rule_id",
    "source_preview",
    "suggestion",
    "category",
]

CUSTOMER_COLUMN_WIDTHS = {
    "优先级": 16,
    "问题位置": 20,
    "问题说明": 52,
    "证据片段": 48,
    "修改建议": 56,
}

TECHNICAL_COLUMN_WIDTHS = {
    "severity": 12,
    "category": 24,
    "code": 42,
    "location": 18,
    "message": 46,
    "evidence_preview": 34,
    "suggestion": 42,
    "action_priority": 14,
    "recommended_action": 42,
    "reference_basis": 42,
    "manual_review_hint": 40,
    "customer_visible_group": 24,
    "checkability": 14,
    "source_rule_id": 34,
    "source_preview": 42,
}


def write_issues_xlsx(path: Path, rows: list[dict[str, str]] | list[Issue]) -> None:
    dict_rows = _normalize_dict_rows(rows)
    customer_sheet_xml = _build_worksheet_xml(
        [CUSTOMER_ISSUE_HEADERS, *_customer_rows(dict_rows)],
        CUSTOMER_ISSUE_HEADERS,
        CUSTOMER_COLUMN_WIDTHS,
    )
    technical_sheet_xml = _build_worksheet_xml(
        [ISSUE_HEADERS, *_technical_rows(dict_rows)],
        ISSUE_HEADERS,
        TECHNICAL_COLUMN_WIDTHS,
    )
    created = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", _content_types_xml())
        workbook.writestr("_rels/.rels", _root_rels_xml())
        workbook.writestr("xl/workbook.xml", _workbook_xml())
        workbook.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml())
        workbook.writestr("xl/styles.xml", _styles_xml())
        workbook.writestr("xl/worksheets/sheet1.xml", customer_sheet_xml)
        workbook.writestr("xl/worksheets/sheet2.xml", technical_sheet_xml)
        workbook.writestr("docProps/core.xml", _core_props_xml(created))
        workbook.writestr("docProps/app.xml", _app_props_xml())


def _normalize_rows(rows: list[dict[str, str]] | list[Issue]) -> list[list[str]]:
    return _technical_rows(_normalize_dict_rows(rows))


def _normalize_dict_rows(rows: list[dict[str, str]] | list[Issue]) -> list[dict[str, str]]:
    if not rows:
        return [
            {
                "action_priority": "P3",
                "customer_visible_group": "低优先级提示",
                "severity": "info",
                "code": "NO_ISSUE",
                "location": "全文",
                "message": "未发现结构类问题。",
                "evidence_preview": "",
                "reference_basis": "",
                "recommended_action": "建议人工复核后交付。",
                "manual_review_hint": "交付前建议人工快速浏览报告。",
                "checkability": "",
                "source_rule_id": "",
                "source_preview": "",
                "suggestion": "建议人工复核后交付。",
                "category": "general",
            }
        ]

    normalized: list[dict[str, str]] = []
    for row in rows:
        if isinstance(row, Issue):
            normalized.append(
                {
                    "action_priority": _priority_from_severity(row.severity),
                    "customer_visible_group": row.category,
                    "severity": row.severity,
                    "code": row.id,
                    "location": row.location,
                    "message": row.message,
                    "evidence_preview": row.evidence or row.snippet,
                    "reference_basis": "",
                    "recommended_action": row.suggestion,
                    "manual_review_hint": "",
                    "checkability": "",
                    "source_rule_id": "",
                    "source_preview": "",
                    "suggestion": row.suggestion,
                    "category": row.category,
                }
            )
            continue
        normalized_row = {header: str(row.get(header, "")) for header in ISSUE_HEADERS}
        if "customer_location" in row:
            normalized_row["customer_location"] = str(row.get("customer_location", ""))
        normalized.append(normalized_row)
    return normalized


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    return [
        [
            _priority_label(row.get("action_priority", "")),
            _clean_customer_text(row.get("customer_location") or row.get("location", "")),
            _clean_customer_text(row.get("message", "")),
            _customer_evidence(row.get("evidence_preview", "")),
            _customer_action(row),
        ]
        for row in rows
    ]


def _technical_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    return [[str(row.get(header, "")) for header in ISSUE_HEADERS] for row in rows]


def _build_worksheet_xml(
    rows: list[list[str]],
    headers: list[str],
    column_widths: dict[str, int],
) -> str:
    sheet_rows: list[str] = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for column_index, value in enumerate(row, start=1):
            cell_ref = f"{_column_name(column_index)}{row_index}"
            cells.append(
                f'<c r="{cell_ref}" t="inlineStr"><is><t>{_escape_xml(value)}</t></is></c>'
            )
        sheet_rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    column_count = max((len(row) for row in rows), default=len(headers))
    row_count = max(len(rows), 1)
    last_cell = f"{_column_name(column_count)}{row_count}"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{last_cell}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
        '</sheetView></sheetViews>'
        + _column_widths_xml(column_count, headers, column_widths)
        + '<sheetData>'
        + "".join(sheet_rows)
        + "</sheetData>"
        + f'<autoFilter ref="A1:{last_cell}"/>'
        + "</worksheet>"
    )


def _column_widths_xml(
    column_count: int,
    headers: list[str],
    column_widths: dict[str, int],
) -> str:
    columns: list[str] = []
    for index in range(1, column_count + 1):
        header = headers[index - 1] if index <= len(headers) else ""
        width = column_widths.get(header, 18)
        columns.append(f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>')
    return "<cols>" + "".join(columns) + "</cols>"


def _priority_from_severity(severity: str) -> str:
    if severity == "error":
        return "P0"
    if severity == "warning":
        return "P1"
    return "P3"


def _priority_label(value: str) -> str:
    labels = {
        "P0": "P0 优先处理",
        "P1": "P1 优先处理",
        "P2": "P2 建议复核",
        "P3": "P3 低优先级",
    }
    return labels.get(value, value or "P3 低优先级")


def _customer_action(row: dict[str, str]) -> str:
    action = row.get("recommended_action") or row.get("suggestion") or "请在 Word/WPS 中核对该处格式。"
    action = _clean_customer_text(action)
    if not action:
        return "请在 Word/WPS 中核对该处格式。"
    if "建议" in action or "请" in action:
        return action
    return f"请在 Word/WPS 中核对：{action}"


def _customer_evidence(value: str) -> str:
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


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _column_name(index: int) -> str:
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _escape_xml(value: object) -> str:
    text = str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _content_types_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>
"""


def _root_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""


def _workbook_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="客户问题清单" sheetId="1" r:id="rId1"/>
    <sheet name="technical_details" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>
"""


def _clean_customer_text(value: object) -> str:
    text = str(value or "").replace("\n", " ").strip()
    replacements = {
        "Figure caption position may differ from the reference format.": "图题位置可能与参考格式不一致。",
        "Table caption position may differ from the reference format.": "表题位置可能与参考格式不一致。",
        "Review figure/table caption placement in Word/WPS.": "请在 Word/WPS 中核对图题、表题与图表的位置关系。",
        "figure captions should be below figures": "图题应放在图片下方",
        "Partially checkable; review rendered Word/WPS result.": "需要结合 Word/WPS 显示效果复核。",
        "Suggested Review": "建议复核",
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
        "footer PAGE field": "页脚页码域",
        "source_rule_id": "规则编号",
        "source_preview": "参考格式依据",
        "reference_basis": "参考依据",
        "checkability": "可复核性",
        "evidence_preview": "证据片段",
        "recommended_action": "修改建议",
        "technical_details": "技术明细",
        "customer_visible_group": "客户可读分组",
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
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = text.replace("footer PAGE 域", "页脚页码域")
    import re

    text = re.sub(r"\bparagraph\s+(\d+)\b", r"第 \1 段附近", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(source_rule_id|source_preview|reference_basis|checkability|confidence|limitations?|evidence_preview|recommended_action|technical_details|customer_visible_group)\s*=\s*[^;|]+[;|]?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" ;|")
    return _shorten(text, 220)


# Day27 customer-facing sheet polish.
# The technical sheet still uses ISSUE_HEADERS and keeps original diagnostic fields.


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    table_rows: list[list[str]] = []
    for index, display in enumerate(prepare_customer_rows(_day25_dedupe_customer_rows(rows)), start=1):
        table_rows.append(
            [
                str(index),
                _priority_label(display.get("action_priority", "")),
                display.get("customer_location", ""),
                display.get("customer_message", ""),
                display.get("customer_evidence", ""),
                display.get("customer_action", ""),
            ]
        )
    return table_rows


# Day25 final override: the first worksheet is customer-facing and de-duplicated;
# the second worksheet continues to use the untouched technical row list.
def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    return [
        [
            str(index),
            _priority_label(row.get("action_priority", "")),
            _clean_customer_text(row.get("customer_location") or row.get("location", "")),
            _clean_customer_text(row.get("message", "")),
            _customer_evidence(row.get("evidence_preview", "")),
            _customer_action(row),
        ]
        for index, row in enumerate(_day25_dedupe_customer_rows(rows), start=1)
    ]


_DAY25_REFERENCE_FAMILY_CODES = {
    "CITATION_NUMBER_OUT_OF_RANGE",
    "CITATION_WITHOUT_REFERENCE_ITEM",
    "REFERENCE_ITEM_WITHOUT_BODY_CITATION",
    "REFERENCE_ITEM_UNCITED",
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
    import re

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


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    return [
        [
            str(index),
            _priority_label(row.get("action_priority", "")),
            _clean_customer_text(row.get("customer_location") or row.get("location", "")),
            _clean_customer_text(row.get("message", "")),
            _customer_evidence(row.get("evidence_preview", "")),
            _customer_action(row),
        ]
        for index, row in enumerate(_day25_dedupe_customer_rows(rows), start=1)
    ]


def _workbook_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>
"""


def _styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="1"><fill><patternFill patternType="none"/></fill></fills>
  <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>
"""


def _core_props_xml(created: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:creator>thesis-doctor</dc:creator>
  <cp:lastModifiedBy>thesis-doctor</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{created}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{created}</dcterms:modified>
</cp:coreProperties>
"""


def _app_props_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>thesis-doctor</Application>
</Properties>
"""


# Day24 customer-facing worksheet overrides.
# Sheet 1 is deliberately Chinese and non-programmatic; sheet 2 keeps raw technical fields.

CUSTOMER_ISSUE_HEADERS = [
    "序号",
    "修改优先级",
    "问题位置",
    "问题说明",
    "证据片段",
    "修改建议",
]

CUSTOMER_COLUMN_WIDTHS = {
    "序号": 8,
    "修改优先级": 16,
    "问题位置": 22,
    "问题说明": 52,
    "证据片段": 48,
    "修改建议": 56,
}


def _priority_label(value: str) -> str:
    return {
        "P0": "P1 优先处理",
        "P1": "P1 优先处理",
        "P2": "P2 建议复核",
        "P3": "P3 低优先级",
    }.get(value, value or "P3 低优先级")


def _clean_customer_text(value: object) -> str:
    text = str(value or "").replace("\n", " ").strip()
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
        "footer PAGE field": "页脚页码域",
        "source_rule_id": "规则编号",
        "source_preview": "参考格式依据",
        "reference_basis": "参考依据",
        "checkability": "可复核性",
        "evidence_preview": "证据片段",
        "recommended_action": "修改建议",
        "technical_details": "技术明细",
        "customer_visible_group": "客户可读分组",
        "body before reference section": "参考文献前正文区域",
        "sampled body paragraphs": "抽样正文段落",
        "page margins": "页面边距",
        "page setup": "页面设置",
        "document structure": "文档结构",
        "body style": "正文样式",
        "figure captions": "图题",
        "table captions": "表题",
        "keywords": "关键词",
        "Body references figure": "正文提到了图",
        "but no matching figure caption was 检测结果": "但未识别到匹配的图题",
        "Body references table": "正文提到了表",
        "but no matching table caption was 检测结果": "但未识别到匹配的表题",
        "Section was not 检测结果 in thesis preview text.": "论文预览文本中未识别到该结构章节。",
        "half-points": "半磅单位",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = text.replace("footer PAGE 域", "页脚页码域")
    import re

    text = re.sub(r"\bparagraph\s+(\d+)\b", r"第 \1 段附近", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(source_rule_id|source_preview|reference_basis|checkability|confidence|limitations?|evidence_preview|recommended_action|technical_details|customer_visible_group)\s*=\s*[^;|]+[;|]?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" ;|")
    return _shorten(text, 220)


def _customer_evidence(value: str) -> str:
    text = _clean_customer_text(value)
    if not text:
        return "未保留原文，仅保留自动检查定位。"
    if any(token in text for token in ("role=", "align=", "cn_font=", "latin_font=", "firstLine")):
        return "该项来自自动抽样识别，建议在 Word/WPS 中最终核对。"
    return _shorten(text, 180)


def _customer_action(row: dict[str, str]) -> str:
    action = _clean_customer_text(row.get("recommended_action") or row.get("suggestion") or "")
    return action or "请对照学校或学院参考格式，在 Word/WPS 中人工核对。"


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    return [
        [
            str(index),
            _priority_label(row.get("action_priority", "")),
            _clean_customer_text(row.get("customer_location") or row.get("location", "")),
            _clean_customer_text(row.get("message", "")),
            _customer_evidence(row.get("evidence_preview", "")),
            _customer_action(row),
        ]
        for index, row in enumerate(_day25_dedupe_customer_rows(rows), start=1)
    ]


def _workbook_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="客户问题清单" sheetId="1" r:id="rId1"/>
    <sheet name="技术明细" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>
"""


def _clean_customer_text(value: object) -> str:
    text = str(value or "").replace("\n", " ").strip()
    replacements = {
        "Figure caption position may differ from the reference format.": "图题位置可能与参考格式不一致。",
        "Table caption position may differ from the reference format.": "表题位置可能与参考格式不一致。",
        "Review figure/table caption placement in Word/WPS.": "请在 Word/WPS 中核对图题、表题与图表的位置关系。",
        "figure captions should be below figures": "图题应放在图片下方",
        "Partially checkable; review rendered Word/WPS result.": "需要结合 Word/WPS 显示效果复核。",
        "Suggested Review": "建议复核",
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
        "footer PAGE field": "页脚页码域",
        "source_rule_id": "规则编号",
        "source_preview": "参考格式依据",
        "reference_basis": "参考依据",
        "checkability": "可复核性",
        "evidence_preview": "证据片段",
        "recommended_action": "修改建议",
        "technical_details": "技术明细",
        "customer_visible_group": "客户可读分组",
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
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = text.replace("footer PAGE 域", "页脚页码域")
    import re

    text = re.sub(r"\bparagraph\s+(\d+)\b", r"第 \1 段附近", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(source_rule_id|source_preview|reference_basis|checkability|confidence|limitations?|evidence_preview|recommended_action|technical_details|customer_visible_group)\s*=\s*[^;|]+[;|]?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" ;|")
    return _shorten(text, 220)


# Final Day27 customer-facing sheet polish.
# Keep this at the end so the first sheet is clean while the technical sheet stays raw.


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    table_rows: list[list[str]] = []
    for index, display in enumerate(prepare_customer_rows(_day25_dedupe_customer_rows(rows)), start=1):
        table_rows.append(
            [
                str(index),
                _priority_label(display.get("action_priority", "")),
                display.get("customer_location", ""),
                display.get("customer_message", ""),
                display.get("customer_evidence", ""),
                display.get("customer_action", ""),
            ]
        )
    return table_rows
 
# Day31 physical EOF customer worksheet overrides. Sheet 1 is grouped by report
# section, so it no longer repeats the priority column; sheet 2 keeps raw fields.
CUSTOMER_ISSUE_HEADERS = [
    "序号",
    "问题位置",
    "问题说明",
    "证据片段",
    "修改建议",
]

CUSTOMER_COLUMN_WIDTHS = {
    "序号": 8,
    "问题位置": 24,
    "问题说明": 54,
    "证据片段": 50,
    "修改建议": 58,
}


def _customer_rows(rows: list[dict[str, str]]) -> list[list[str]]:
    table_rows: list[list[str]] = []
    for index, display in enumerate(prepare_customer_rows(rows), start=1):
        action = _day34_xlsx_customer_action(display)
        table_rows.append(
            [
                str(index),
                display.get("customer_location", ""),
                display.get("customer_message", ""),
                display.get("customer_evidence", ""),
                action,
            ]
        )
    return table_rows


def _day34_xlsx_customer_action(display: dict[str, str]) -> str:
    action = display.get("customer_action", "")
    bad_phrases = (
        "参考文件未提供可靠自动读取的明确图题要求",
        "参考文件未提供可可靠自动读取的明确图题要求",
        "参考文件未提供可靠自动读取的明确表题要求",
        "参考文件未提供可可靠自动读取的明确表题要求",
    )
    if not any(phrase in action for phrase in bad_phrases):
        return action
    evidence = display.get("customer_evidence") or display.get("evidence_preview") or ""
    figure = _day34_xlsx_caption_number(evidence, "图")
    if figure:
        return f"请核对正文提到的图{figure}是否有对应图题，并检查正文引用编号与图题编号是否一致。"
    table = _day34_xlsx_caption_number(evidence, "表")
    if table:
        return f"请核对正文提到的表{table}是否有对应表题，并检查正文引用编号与表题编号是否一致。"
    return "请在 Word/WPS 中结合对应位置复核该项，不要仅依据自动提示作最终判断。"


def _day34_xlsx_caption_number(text: str, marker: str) -> str:
    import re

    match = re.search(marker + r"\s*([0-9]+(?:[-.．][0-9]+){0,4})", text or "")
    return match.group(1).replace("．", ".") if match else ""
