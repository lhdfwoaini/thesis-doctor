from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx
from thesis_doctor.reference_rule_extractor import build_reference_profile


ALLOWED_CHECKABILITY = {"auto", "partial", "manual", "unsupported"}


class RealReferenceProfileContractTest(unittest.TestCase):
    def test_synthetic_normative_reference_profile_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "normative_reference.docx"
            create_day10_normative_reference_docx(reference_docx)

            profile = build_reference_profile(reference_docx)
            payload = profile.to_dict()

        self.assertIn(payload["reference_kind"], {"normative_spec", "mixed"})
        self.assertGreaterEqual(payload["reference_kind_confidence"], 0.7)

        rules = {rule["code"]: rule for rule in payload["rules"]}
        for code in [
            "PAGE_SIZE_A4",
            "PAGE_MARGIN_25MM",
            "BODY_FONT_SONGTI",
            "BODY_SIZE_XIAOSI",
            "BODY_LINE_SPACING_1_5",
            "KEYWORDS_COUNT_3_TO_5",
            "KEYWORDS_SEPARATOR_SEMICOLON",
            "FIGURE_CAPTION_PATTERN_CHAPTER",
            "TABLE_CAPTION_PATTERN_CHAPTER",
            "REFERENCE_STYLE_GB7714",
        ]:
            self.assertIn(code, rules)

        for rule in payload["rules"]:
            self.assertIn(rule["checkability"], ALLOWED_CHECKABILITY)
            self.assertIsInstance(rule["confidence"], float)
            self.assertGreaterEqual(rule["confidence"], 0.0)
            self.assertLessEqual(rule["confidence"], 1.0)
            self.assertLessEqual(len(rule["source_preview"]), 120)
            self.assertNotEqual(rule["source_preview"], "")

        self.assertEqual(rules["PAGE_SIZE_A4"]["checkability"], "auto")
        self.assertEqual(rules["FIGURE_CAPTION_BELOW"]["checkability"], "partial")
        self.assertEqual(rules["REFERENCE_STYLE_GB7714"]["checkability"], "manual")
        json.dumps(payload, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
