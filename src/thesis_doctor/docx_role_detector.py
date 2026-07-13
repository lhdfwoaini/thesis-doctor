from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

ROLE_THESIS = "thesis"
ROLE_REFERENCE = "reference_format"
ROLE_UNKNOWN = "unknown"


class DocxRolePrecheckError(ValueError):
    def __init__(self, message: str, result: dict[str, Any]):
        super().__init__(message)
        self.result = result


def detect_docx_role(path: Path) -> dict[str, Any]:
    texts = _read_docx_paragraph_texts(path)
    text_joined = "\n".join(texts)
    compact = re.sub(r"\s+", "", text_joined)
    lowered = text_joined.lower()

    paragraph_count = len([text for text in texts if text.strip()])
    natural_paragraph_count = _natural_paragraph_count(texts)
    thesis_score = 0.0
    reference_score = 0.0
    thesis_reasons: list[str] = []
    reference_reasons: list[str] = []

    if _has_any(compact, ("摘要", "摘 要".replace(" ", ""), "中文摘要")) or "abstract" in lowered:
        thesis_score += 2.0
        thesis_reasons.append("检测到摘要或 Abstract。")
    if _has_any(compact, ("关键词", "Keywords")) or "keywords" in lowered:
        thesis_score += 1.5
        thesis_reasons.append("检测到关键词。")
    if re.search(r"第\s*[一二三四五六七八九十百千万0-9]+\s*章", text_joined) or re.search(r"^1(?:\s+|\.0?\s*)绪论", text_joined, re.MULTILINE):
        thesis_score += 2.0
        thesis_reasons.append("检测到章节标题。")
    if re.search(r"\d+\.\d+(?:\.\d+)?\s*\S+", text_joined):
        thesis_score += 0.7
        thesis_reasons.append("检测到章节编号。")
    if _has_any(compact, ("参考文献", "Bibliography")) or "references" in lowered:
        thesis_score += 1.0
        thesis_reasons.append("检测到参考文献章节。")
    if re.search(r"\[\s*\d+\s*(?:[-,，]\s*\d+\s*)?\]", text_joined):
        thesis_score += 1.2
        thesis_reasons.append("检测到正文引用编号。")
    if re.search(r"(图|表)\s*\d+(?:[-.]\d+)*", text_joined):
        thesis_score += 0.8
        thesis_reasons.append("检测到图表编号。")
    if paragraph_count >= 12:
        thesis_score += 1.0
        thesis_reasons.append("段落数量接近完整论文。")
    if natural_paragraph_count >= 2:
        thesis_score += 1.0
        thesis_reasons.append("检测到连续正文自然段。")
    if _has_any(compact, ("原创性声明", "独创性声明", "版权使用授权书", "致谢", "附录", "目录")):
        thesis_score += 0.5
        thesis_reasons.append("检测到论文前后置材料。")

    normative_hits = _keyword_hits(
        text_joined,
        (
            "格式要求",
            "论文格式",
            "撰写规范",
            "排版要求",
            "页面设置",
            "书写规范",
            "格式规范",
            "要求如下",
        ),
    )
    if normative_hits:
        reference_score += min(3.0, 0.8 * len(normative_hits))
        reference_reasons.append("检测到格式规范说明词。")
    font_hits = _keyword_hits(
        text_joined,
        ("小二", "小三", "四号", "小四", "五号", "宋体", "黑体", "Times New Roman"),
    )
    if len(font_hits) >= 2:
        reference_score += 2.0
        reference_reasons.append("检测到字体字号要求。")
    layout_hits = _keyword_hits(
        text_joined,
        ("页边距", "行距", "段前", "段后", "页眉", "页脚", "页码", "首行缩进", "两端对齐", "居中", "左对齐"),
    )
    if len(layout_hits) >= 2:
        reference_score += 2.0
        reference_reasons.append("检测到页面或段落设置要求。")
    caption_hits = _keyword_hits(text_joined, ("图题", "表题", "图号", "表序", "图下", "表上"))
    if len(caption_hits) >= 2:
        reference_score += 1.5
        reference_reasons.append("检测到图题或表题规则。")
    if "GB/T 7714" in text_joined or "GB7714" in text_joined or "参考文献格式" in text_joined:
        reference_score += 1.0
        reference_reasons.append("检测到参考文献格式要求。")
    rule_language_hits = _keyword_hits(text_joined, ("应", "要求", "采用", "不得", "置于", "设置为", "统一"))
    if len(rule_language_hits) >= 3:
        reference_score += 1.0
        reference_reasons.append("检测到规则性表述。")
    if reference_score >= 3.0 and natural_paragraph_count <= 2:
        reference_score += 0.5
        reference_reasons.append("文档更像规范条目而非完整论文正文。")

    role_guess, confidence = _resolve_role(thesis_score, reference_score)
    reasons = thesis_reasons if role_guess == ROLE_THESIS else reference_reasons if role_guess == ROLE_REFERENCE else []
    if role_guess == ROLE_UNKNOWN:
        reasons = ["未检测到足够明确的论文或参考格式特征。"]

    return {
        "role_guess": role_guess,
        "confidence": confidence,
        "reasons": reasons,
        "signals": {
            "paragraph_count": paragraph_count,
            "natural_paragraph_count": natural_paragraph_count,
            "thesis_score": round(thesis_score, 2),
            "reference_score": round(reference_score, 2),
            "normative_term_count": len(normative_hits),
            "font_term_count": len(font_hits),
            "layout_term_count": len(layout_hits),
            "caption_term_count": len(caption_hits),
            "citation_count": len(re.findall(r"\[\s*\d+\s*(?:[-,，]\s*\d+\s*)?\]", text_joined)),
        },
    }


def precheck_docx_roles(thesis_path: Path, reference_format_path: Path) -> dict[str, Any]:
    thesis_result = detect_docx_role(thesis_path)
    reference_result = detect_docx_role(reference_format_path)
    result = _base_precheck_result(thesis_result, reference_result)

    thesis_guess = thesis_result["role_guess"]
    reference_guess = reference_result["role_guess"]
    thesis_confidence = float(thesis_result["confidence"])
    reference_confidence = float(reference_result["confidence"])

    if thesis_guess == ROLE_REFERENCE and reference_guess == ROLE_THESIS and thesis_confidence >= 0.55 and reference_confidence >= 0.55:
        return _fail(
            result,
            "疑似上传顺序弄反：第一个文件更像参考格式，第二个文件更像论文。请将论文上传到“上传论文 docx”，将学校/学院格式要求上传到“上传参考格式 docx”。",
        )
    if thesis_guess == ROLE_UNKNOWN and reference_guess == ROLE_UNKNOWN:
        return _fail(
            result,
            "系统无法确认上传文件类型。请确认第一个文件是论文正文，第二个文件是学校/学院参考格式要求。",
        )
    if thesis_guess != ROLE_THESIS or thesis_confidence < 0.5:
        return _fail(result, "论文文件不明确：请确认第一个文件是需要检查的论文正文 docx。")
    if reference_guess != ROLE_REFERENCE or reference_confidence < 0.5:
        return _fail(result, "参考格式文件不明确：请确认第二个文件是学校/学院格式要求或参考模板 docx。")

    result["precheck_status"] = "passed"
    result["precheck_reasons"] = ["论文文件和参考格式文件角色预检通过。"]
    return result


def ensure_docx_roles(thesis_path: Path, reference_format_path: Path) -> dict[str, Any]:
    result = precheck_docx_roles(thesis_path, reference_format_path)
    if result["precheck_status"] != "passed":
        raise DocxRolePrecheckError(result["precheck_reasons"][0], result)
    return result


def _base_precheck_result(thesis_result: dict[str, Any], reference_result: dict[str, Any]) -> dict[str, Any]:
    return {
        "precheck_status": "failed",
        "thesis_role_guess": thesis_result["role_guess"],
        "thesis_role_confidence": thesis_result["confidence"],
        "reference_role_guess": reference_result["role_guess"],
        "reference_role_confidence": reference_result["confidence"],
        "precheck_reasons": [],
        "role_signals": {
            "thesis": thesis_result["signals"],
            "reference_format": reference_result["signals"],
        },
    }


def _fail(result: dict[str, Any], message: str) -> dict[str, Any]:
    result["precheck_status"] = "failed"
    result["precheck_reasons"] = [message]
    return result


def _read_docx_paragraph_texts(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        return []
    texts: list[str] = []
    for paragraph in root.findall(".//w:p", WORD_NS):
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", WORD_NS)).strip()
        if text:
            texts.append(text[:160])
    return texts[:240]


def _resolve_role(thesis_score: float, reference_score: float) -> tuple[str, float]:
    margin = abs(thesis_score - reference_score)
    top = max(thesis_score, reference_score)
    if reference_score >= 6.0 and thesis_score <= reference_score + 2.0:
        confidence = min(0.9, 0.55 + reference_score / 15)
        return ROLE_REFERENCE, round(confidence, 2)
    if top < 2.5 or margin < 1.0:
        return ROLE_UNKNOWN, round(min(0.49, 0.25 + top / 20), 2)
    confidence = min(0.95, 0.45 + top / 12 + margin / 10)
    if thesis_score > reference_score:
        return ROLE_THESIS, round(confidence, 2)
    return ROLE_REFERENCE, round(confidence, 2)


def _natural_paragraph_count(texts: list[str]) -> int:
    count = 0
    for text in texts:
        compact = re.sub(r"\s+", "", text)
        if len(re.findall(r"[\u4e00-\u9fff]", compact)) < 30:
            continue
        if _has_any(compact, ("格式要求", "排版要求", "页边距", "字体", "字号", "图题", "表题")):
            continue
        if re.match(r"^(第[一二三四五六七八九十百千万0-9]+章|\d+(?:\.\d+){1,4})", compact):
            continue
        count += 1
    return count


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _keyword_hits(text: str, keywords: tuple[str, ...]) -> list[str]:
    return [keyword for keyword in keywords if keyword in text]
