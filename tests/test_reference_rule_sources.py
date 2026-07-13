from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx
from thesis_doctor.reference_rule_extractor import build_reference_profile


class ReferenceRuleSourcesTest(unittest.TestCase):
    def test_reference_profile_does_not_store_full_reference_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference_docx = Path(tmp) / "normative_reference.docx"
            create_day10_normative_reference_docx(reference_docx)

            payload = build_reference_profile(reference_docx).to_dict()

        serialized = str(payload)
        self.assertNotIn("DAY10_FULL_REFERENCE_PARAGRAPH_SHOULD_NOT_BE_SAVED", serialized)
        for rule in payload["rules"]:
            self.assertIn("source_preview", rule)
            self.assertLessEqual(len(rule["source_preview"]), 120)


if __name__ == "__main__":
    unittest.main()
