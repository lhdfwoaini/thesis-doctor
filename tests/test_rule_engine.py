from __future__ import annotations

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thesis_doctor.models import DocumentSnapshot, ParagraphInfo
from thesis_doctor.rule_engine import run_checks


class RuleEngineTest(unittest.TestCase):
    def test_generates_basic_low_risk_issues_from_snapshot(self) -> None:
        snapshot = DocumentSnapshot(
            file_name="sample.docx",
            file_size_bytes=12,
            paragraph_count=8,
            table_count=1,
            heading_candidate_count=0,
            figure_caption_candidate_count=0,
            table_caption_candidate_count=0,
            reference_section_found=False,
            parse_warnings=["styles.xml not found"],
            paragraphs=[
                ParagraphInfo(index=i, text_preview="", text_length=0, is_empty=True)
                for i in range(1, 8)
            ],
        )

        issues = run_checks(snapshot)
        codes = {issue.id for issue in issues}

        self.assertIn("DOCX_PARSE_WARNING", codes)
        self.assertIn("EMPTY_PARAGRAPH_TOO_MANY", codes)
        self.assertIn("REFERENCE_SECTION_MISSING", codes)
        self.assertIn("FIGURE_CAPTION_NOT_FOUND", codes)
        self.assertIn("TABLE_WITHOUT_CAPTION", codes)


if __name__ == "__main__":
    unittest.main()
