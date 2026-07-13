from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_reference_format_docx
from thesis_doctor.reference_rule_extractor import build_reference_profile


class ReferenceRuleExtractorPrecisionTest(unittest.TestCase):
    def test_profile_has_kind_confidence_reasons_and_rule_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "reference.docx"
            create_reference_format_docx(reference_docx)

            profile = build_reference_profile(reference_docx)
            payload = profile.to_dict()

        self.assertIn(payload["reference_kind"], {"normative_spec", "mixed"})
        self.assertGreaterEqual(payload["reference_kind_confidence"], 0.5)
        self.assertTrue(payload["reference_kind_reasons"])

        margin_rule = next(rule for rule in payload["rules"] if rule["code"] == "PAGE_MARGIN_25MM")
        self.assertEqual(margin_rule["checkability"], "auto")
        self.assertEqual(margin_rule["source_type"], "normative_text")
        self.assertIsInstance(margin_rule["confidence"], float)
        self.assertLessEqual(len(margin_rule["source_preview"]), 120)
        self.assertEqual(margin_rule["expected"]["top_mm"], 25)
        self.assertIsNotNone(margin_rule["source_paragraph_index"])

        json.dumps(payload, ensure_ascii=False)

    def test_extracts_normative_text_rules_with_normalized_expected_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "reference.docx"
            create_reference_format_docx(reference_docx)

            profile = build_reference_profile(reference_docx)

        rules = {rule.code: rule for rule in profile.rules}
        self.assertEqual(rules["PAGE_SIZE_A4"].expected["page_size"], "A4")
        self.assertEqual(rules["BODY_SIZE_XIAOSI"].expected["font_size_pt"], 12.0)
        self.assertEqual(rules["BODY_LINE_SPACING_1_5"].expected["line_spacing"], 1.5)
        self.assertEqual(rules["KEYWORDS_COUNT_3_TO_5"].expected["min"], 3)
        self.assertEqual(rules["KEYWORDS_COUNT_3_TO_5"].expected["max"], 5)


if __name__ == "__main__":
    unittest.main()
