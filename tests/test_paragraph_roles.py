from __future__ import annotations

import unittest

from thesis_doctor.paragraph_roles import classify_paragraph_role


class ParagraphRolesTest(unittest.TestCase):
    def test_classifies_common_heading_patterns(self) -> None:
        self.assertEqual(classify_paragraph_role("\u7b2c\u4e00\u7ae0 \u7eea\u8bba").role, "chapter_heading")
        self.assertEqual(classify_paragraph_role("1.1 Research background").role, "section_heading_level_1")
        self.assertEqual(classify_paragraph_role("1.1.1 Research method").role, "section_heading_level_2")
        self.assertEqual(classify_paragraph_role("(1) Research detail").role, "section_heading_level_3")

    def test_uses_style_id_for_title_and_headings(self) -> None:
        self.assertEqual(classify_paragraph_role("Fictional Thesis Title", style_id="Title", position_index=1).role, "thesis_title")
        self.assertEqual(classify_paragraph_role("Chapter heading", style_id="Heading1").role, "chapter_heading")
        self.assertEqual(classify_paragraph_role("First section", style_id="Heading2").role, "section_heading_level_1")
        self.assertEqual(classify_paragraph_role("Second section", style_id="Heading3").role, "section_heading_level_2")
        self.assertEqual(classify_paragraph_role("Third section", style_id="Heading4").role, "section_heading_level_3")

    def test_excludes_captions_references_and_long_body(self) -> None:
        self.assertEqual(classify_paragraph_role("Figure 1-1 Fictional workflow").role, "caption")
        self.assertEqual(classify_paragraph_role("Table 1-1 Fictional parameters").role, "caption")
        self.assertEqual(classify_paragraph_role("[1] Fictional reference item.").role, "reference_item")
        long_text = "This is a long body paragraph used for privacy-safe role classification. " * 3
        self.assertEqual(classify_paragraph_role(long_text).role, "body")


if __name__ == "__main__":
    unittest.main()
