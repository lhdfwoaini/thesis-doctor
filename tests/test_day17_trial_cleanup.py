from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tests.helpers import create_docx_from_paragraphs
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.models import DocumentSnapshot, Issue
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.reference_rule_extractor import build_reference_profile
from thesis_doctor.report_writer import build_issue_rows, write_report
from thesis_doctor.style_extractor import DocxStyleProfile


def _snapshot() -> DocumentSnapshot:
    return DocumentSnapshot(
        file_name="thesis.docx",
        file_size_bytes=100,
        paragraph_count=0,
        table_count=0,
        heading_candidate_count=0,
        figure_caption_candidate_count=0,
        table_caption_candidate_count=0,
        reference_section_found=False,
        parse_warnings=[],
        paragraphs=[],
    )


class Day17TrialCleanupTest(unittest.TestCase):
    def test_page_number_rule_source_ignores_title_centering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "reference.docx"
            create_docx_from_paragraphs(
                reference_docx,
                [
                    "论文题目：二号黑体，居中",
                    "论文页码从主体部分开始，页码位于页脚居中。",
                ],
            )

            rules = {rule.code: rule for rule in build_reference_profile(reference_docx).rules}

        page_rule = rules["PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE"]
        self.assertIn("页码", page_rule.source_preview)
        self.assertNotIn("论文题目", page_rule.source_preview)

    def test_page_margin_issue_is_customer_readable_mm_per_side(self) -> None:
        profile = ReferenceProfile(
            source_file="reference.docx",
            source_type="docx",
            rules=[
                FormatRule(
                    code="PAGE_MARGIN_25MM",
                    category="page",
                    target="margins",
                    expected={"top_mm": 25, "right_mm": 25, "bottom_mm": 25, "left_mm": 25},
                    source_preview="页边距上、下、左、右均为 25mm。",
                    checkability="auto",
                )
            ],
        )
        style = DocxStyleProfile(margins_twips={"top": 1440, "bottom": 1440, "left": 1800, "right": 1800})

        issues, _stats = compare_to_reference_profile(_snapshot(), style, profile)
        margin_issue = next(issue for issue in issues if issue.id == "PAGE_MARGIN_MISMATCH_BY_REFERENCE")

        self.assertIn("expected：上/下/左/右 25mm", margin_issue.evidence)
        self.assertIn("detected：上 25.4mm", margin_issue.evidence)
        self.assertIn("明显不符合：左、右", margin_issue.evidence)
        self.assertNotIn("{", margin_issue.evidence)

    def test_repeated_table_adjacency_is_grouped_in_report_but_kept_in_summary(self) -> None:
        issues = [
            Issue(
                id="TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                severity="info",
                category="reference_table_caption_position",
                location=f"table {index}",
                message="Table caption adjacency needs manual review.",
                suggestion="Manual review. source_preview=表题置于表上; checkability=partial",
                evidence=f"sample {index}",
            )
            for index in range(1, 8)
        ]

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "report"
            write_report(out_dir, _snapshot(), issues)
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

        self.assertEqual(summary["issue_code_counts"]["TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE"], 7)
        self.assertEqual(summary["grouped_issue_counts"]["TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE"], 7)
        self.assertIn("共有 7 个表格需要人工复核表题位置", report_md)
        self.assertIn("issues.xlsx", report_md)
        self.assertNotIn("Table caption adjacency needs manual review.", report_md)

    def test_customer_visible_issue_rows_are_chinese_and_conservative(self) -> None:
        rows = build_issue_rows(
            [
                Issue(
                    id="CITATION_WITHOUT_REFERENCE_ITEM",
                    severity="warning",
                    category="body_citation_check",
                    location="paragraph 9",
                    message="Citation [9] does not have a matching reference item.",
                    suggestion="Check reference list numbering.",
                    evidence="[9]",
                ),
                Issue(
                    id="TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE",
                    severity="info",
                    category="reference_table_caption_position",
                    location="table 1",
                    message="Table caption adjacency needs manual review.",
                    suggestion="Manual review. source_preview=表题置于表上; checkability=partial",
                    evidence="table 1",
                ),
            ]
        )

        citation_row, table_row = rows
        self.assertIn("正文引用编号", citation_row["message"])
        self.assertIn("参考文献列表", citation_row["recommended_action"])
        self.assertIn("疑似需要复核", table_row["message"])
        self.assertIn("Word/WPS", table_row["recommended_action"])
        self.assertEqual(table_row["customer_visible_group"], "人工复核")


if __name__ == "__main__":
    unittest.main()
