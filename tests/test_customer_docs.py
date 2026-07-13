from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CustomerDocsTest(unittest.TestCase):
    def test_day7_customer_docs_exist_and_state_red_lines(self) -> None:
        required_docs = [
            "customer_report_readme.md",
            "issue_code_dictionary.md",
            "pricing_and_trial_offer.md",
            "customer_intake_template.md",
            "delivery_acceptance_template.md",
            "first_20_users_outreach.md",
            "order_review_template.md",
        ]

        for name in required_docs:
            with self.subTest(name=name):
                path = ROOT / "docs" / name
                self.assertTrue(path.exists(), name)
                text = path.read_text(encoding="utf-8")
                self.assertIn("不代写", text)
                self.assertIn("不降重", text)

    def test_issue_code_dictionary_covers_required_code_examples(self) -> None:
        text = (ROOT / "docs" / "issue_code_dictionary.md").read_text(encoding="utf-8")

        for code in [
            "DOCX_PARSE_WARNING",
            "HEADING_LEVEL_JUMP",
            "ABSTRACT_MISSING",
            "FIGURE_CAPTION_DUPLICATE",
            "TABLE_WITHOUT_CAPTION",
            "REFERENCE_NUMBER_DUPLICATE",
            "CITATION_WITHOUT_REFERENCE_ITEM",
            "FIGURE_REFERENCE_WITHOUT_CAPTION",
            "TABLE_CAPTION_UNREFERENCED",
        ]:
            with self.subTest(code=code):
                self.assertIn(code, text)


if __name__ == "__main__":
    unittest.main()
