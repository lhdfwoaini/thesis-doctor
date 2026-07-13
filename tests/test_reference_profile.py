from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_reference_format_docx
from thesis_doctor.reference_rule_extractor import build_reference_profile


class ReferenceProfileTest(unittest.TestCase):
    def test_extracts_basic_reference_format_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "reference_format.docx"
            create_reference_format_docx(reference_docx)

            profile = build_reference_profile(reference_docx, source_type="auto")

        self.assertEqual(profile.source_file, "reference_format.docx")
        self.assertIn(profile.source_type, {"specification", "mixed"})
        rule_codes = {rule.code for rule in profile.rules}
        self.assertIn("PAGE_SIZE_A4", rule_codes)
        self.assertIn("PAGE_MARGIN_25MM", rule_codes)
        self.assertIn("BODY_FONT_SONGTI", rule_codes)
        self.assertIn("BODY_LINE_SPACING_1_5", rule_codes)
        self.assertIn("KEYWORDS_COUNT_3_TO_5", rule_codes)
        self.assertIn("KEYWORDS_SEPARATOR_SEMICOLON", rule_codes)
        self.assertIn("FIGURE_CAPTION_BELOW", rule_codes)
        self.assertIn("TABLE_CAPTION_ABOVE", rule_codes)
        self.assertIn("REFERENCE_STYLE_GB7714", rule_codes)
        self.assertIn("REFERENCE_TYPE_MARK_REQUIRED", rule_codes)
        for rule in profile.rules:
            self.assertLessEqual(len(rule.source_preview), 120)


if __name__ == "__main__":
    unittest.main()
