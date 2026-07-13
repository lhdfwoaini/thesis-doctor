from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.customer_display import prepare_customer_rows
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.models import DocumentSnapshot
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.style_extractor import DocxStyleProfile, ParagraphStyleSample
from thesis_doctor.xlsx_writer import write_issues_xlsx


def _rule(code: str, target: str, preview: str, *, size: float, align: str = "left") -> FormatRule:
    return FormatRule(
        code=code,
        category="heading_style",
        target=target,
        expected={
            "font_family_cn": "黑体",
            "font_family_candidates": ["黑体"],
            "font_size_pt": size,
            "alignment": align,
        },
        confidence=0.9,
        source="reference_docx",
        source_preview=preview,
        checkability="auto",
    )


def _snapshot() -> DocumentSnapshot:
    return DocumentSnapshot(
        file_name="论文.docx",
        file_size_bytes=1,
        paragraph_count=0,
        table_count=0,
        heading_candidate_count=0,
        figure_caption_candidate_count=0,
        table_caption_candidate_count=0,
        reference_section_found=False,
        parse_warnings=[],
        paragraphs=[],
    )


def _sample(role: str, text: str, *, size: float = 18.0, align: str = "left") -> ParagraphStyleSample:
    return ParagraphStyleSample(
        index=1,
        role=role,
        role_confidence=0.95,
        role_reasons=("test",),
        text_preview=text,
        effective_font="Times New Roman",
        effective_cn_font="Times New Roman",
        effective_latin_font="Times New Roman",
        effective_size_pt=size,
        effective_alignment=align,
    )


def _customer_row(
    code: str,
    evidence: str,
    *,
    location: str = "sampled section_heading_level_1",
    source_rule_id: str = "SECTION2_HEADING_STYLE_RULE",
    source_preview: str = "各节二级标题：四号黑体，居左",
    priority: str = "P2",
    expected: str = "",
    detected: str = "",
    difference: str = "",
) -> dict[str, str]:
    return {
        "severity": "info",
        "category": "reference_heading_style",
        "code": code,
        "location": location,
        "customer_location": location,
        "message": "标题层级或标题样式可能与参考格式不一致。",
        "customer_message": "标题层级或标题样式可能与参考格式不一致。",
        "evidence_preview": evidence,
        "customer_evidence": evidence,
        "suggestion": f"source_preview={source_preview}; checkability=partial; confidence=0.9",
        "action_priority": priority,
        "customer_visible_group": "建议人工复核",
        "recommended_action": "请在 Word/WPS 中核对对应标题。",
        "customer_action": "请在 Word/WPS 中核对对应标题。",
        "reference_basis": f"参考格式依据：{source_preview}",
        "manual_review_hint": "",
        "checkability": "partial",
        "source_rule_id": source_rule_id,
        "source_preview": source_preview,
        "expected_display": expected,
        "detected_display": detected,
        "difference_display": difference,
    }


class Day33HeadingMappingAndAggregationTest(unittest.TestCase):
    def test_chapter_heading_falls_back_to_section1_rule_when_chapter_rule_missing(self) -> None:
        profile = ReferenceProfile(
            source_file="reference.docx",
            source_type="docx",
            rules=[
                _rule(
                    "SECTION1_HEADING_STYLE_RULE",
                    "section_heading_level_1",
                    "各节一级标题：小三号黑体，居中",
                    size=15.0,
                    align="center",
                )
            ],
        )
        thesis_style = DocxStyleProfile(paragraph_style_samples=(_sample("chapter_heading", "第六章 结论"),))

        issues, _summary = compare_to_reference_profile(_snapshot(), thesis_style, profile)
        rows = prepare_customer_rows([issue.to_dict() for issue in issues])
        customer_text = "\n".join(
            " ".join(row.get(key, "") for key in ("customer_location", "customer_evidence", "customer_action"))
            for row in rows
        )

        self.assertIn("章标题", customer_text)
        self.assertIn("第六章 结论", customer_text)
        self.assertIn("一级标题", customer_text)
        self.assertIn("参考文件未单独给出章标题规则", customer_text)
        self.assertNotIn("参考文件未提供可靠、可自动读取的明确章标题要求", customer_text)

    def test_section_heading_levels_use_customer_expected_default_rule_mapping(self) -> None:
        profile = ReferenceProfile(
            source_file="reference.docx",
            source_type="docx",
            rules=[
                _rule("SECTION1_HEADING_STYLE_RULE", "section_heading_level_1", "各节一级标题：小三号黑体，居左", size=15.0),
                _rule("SECTION2_HEADING_STYLE_RULE", "section_heading_level_2", "各节二级标题：四号黑体，居左", size=14.0),
                _rule("SECTION3_HEADING_STYLE_RULE", "section_heading_level_3", "各节三级标题：小四号黑体，居左", size=12.0),
            ],
        )
        thesis_style = DocxStyleProfile(
            paragraph_style_samples=(
                _sample("section_heading_level_1", "1.1 研究背景及意义", size=18.0),
                _sample("section_heading_level_1", "1.1.1 研究背景", size=18.0),
            )
        )

        issues, _summary = compare_to_reference_profile(_snapshot(), thesis_style, profile)
        rows = prepare_customer_rows([issue.to_dict() for issue in issues])
        text_by_location = {
            row.get("customer_location", ""): row.get("customer_action", "")
            for row in rows
            if "标题" in row.get("customer_location", "")
        }
        joined = "\n".join(f"{key}: {value}" for key, value in text_by_location.items())

        self.assertIn("节标题", joined)
        self.assertIn("1.1 研究背景及意义", joined)
        self.assertIn("二级标题", joined)
        self.assertIn("小节标题", joined)
        self.assertIn("1.1.1 研究背景", joined)
        self.assertIn("三级标题", joined)
        self.assertNotIn("节标题“1.1 研究背景及意义”: 参考要求：一级标题", joined)

    def test_heading_manual_review_group_cleans_nested_wrappers_and_dedupes_examples(self) -> None:
        repeated = "小节标题“（2）引入CHM_PRE和MSWEP两种降水产品…… 三级标题“（2）引入CHM_PRE和MSWEP两种降水产品……””"
        rows = prepare_customer_rows(
            [
                _customer_row("SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", repeated),
                _customer_row("SECTION2_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE", repeated),
                _customer_row(
                    "SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    "preview=1.2 国内外研究现状",
                ),
                _customer_row(
                    "SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    "preview=2.1 研究区域概况",
                ),
                _customer_row(
                    "SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                    "p74 role=section_heading_level_2 font=Times New Roman size=18 preview=1.1.1 研究背景",
                    source_rule_id="SECTION3_HEADING_STYLE_RULE",
                    source_preview="各节三级标题：小四号黑体，居左",
                    priority="P1",
                    expected="三级标题小四号黑体，居左",
                    detected="字体 Times New Roman，字号 18 磅",
                    difference="字体不一致；字号不一致",
                ),
            ]
        )

        aggregate = [row for row in rows if row.get("code") == "HEADING_STYLE_MANUAL_REVIEW_GROUP"]
        self.assertEqual(1, len(aggregate))
        evidence = aggregate[0]["customer_evidence"]
        self.assertIn("请优先抽查以下标题：", evidence)
        self.assertIn("1. （2）引入CHM_PRE和MSWEP两种降水产品", evidence)
        self.assertIn("2. 1.2 国内外研究现状", evidence)
        self.assertIn("3. 2.1 研究区域概况", evidence)
        self.assertEqual(1, evidence.count("（2）引入CHM_PRE和MSWEP两种降水产品"))
        self.assertNotIn("三级标题“", evidence)
        self.assertNotIn("小节标题“", evidence)
        self.assertNotIn("1.1.1 研究背景", evidence)

    def test_xlsx_customer_sheet_uses_clean_heading_manual_review_group(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    _customer_row(
                        "SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE",
                        "小节标题“（2）引入CHM_PRE和MSWEP两种降水产品…… 三级标题“（2）引入CHM_PRE和MSWEP两种降水产品……””",
                    ),
                    _customer_row(
                        "SECTION2_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE",
                        "preview=1.2 国内外研究现状",
                    ),
                ],
            )
            with zipfile.ZipFile(path) as workbook:
                sheet1 = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                sheet2 = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        self.assertIn("请优先抽查以下标题", sheet1)
        self.assertNotIn("三级标题“", sheet1)
        self.assertNotIn("小节标题“", sheet1)
        self.assertIn("三级标题", sheet2)


if __name__ == "__main__":
    unittest.main()
