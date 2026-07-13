from __future__ import annotations

import unittest

from thesis_doctor.reference_manual_review import build_manual_review_items
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile


class ReferenceManualReviewExplainerTest(unittest.TestCase):
    def test_builds_manual_review_items_for_partial_manual_and_unsupported_rules(self) -> None:
        profile = ReferenceProfile(
            source_file="reference.docx",
            source_type="mixed",
            rules=[
                FormatRule("PAGE_SIZE_A4", "page_setup", "page_size", {}, checkability="auto"),
                FormatRule(
                    "FIGURE_CAPTION_BELOW",
                    "figure_caption",
                    "figure_caption_position",
                    {"position": "below"},
                    source_preview="Figure captions should be below figures.",
                    checkability="partial",
                    limitations=["Position is inferred from text order only."],
                ),
                FormatRule(
                    "REFERENCE_STYLE_GB7714",
                    "references",
                    "reference_style",
                    {"style": "GB/T 7714"},
                    source_preview="Use GB/T 7714 references.",
                    checkability="manual",
                ),
                FormatRule(
                    "FORMULA_NUMBER_PATTERN_CHAPTER",
                    "formula",
                    "formula_number_pattern",
                    {"pattern": "(1-1)"},
                    source_preview="Formula numbers use chapter numbering.",
                    checkability="unsupported",
                ),
            ],
        )

        items = build_manual_review_items(profile)

        self.assertEqual([item["code"] for item in items], [
            "FIGURE_CAPTION_BELOW",
            "REFERENCE_STYLE_GB7714",
            "FORMULA_NUMBER_PATTERN_CHAPTER",
        ])
        self.assertTrue(all(item["severity"] == "info" for item in items))
        self.assertTrue(all(item["manual_review_reason"] for item in items))


if __name__ == "__main__":
    unittest.main()
