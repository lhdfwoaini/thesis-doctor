from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from thesis_doctor.reference_rule_extractor import build_reference_profile


class ReferenceLayoutProfileTest(unittest.TestCase):
    def test_extracts_day13_layout_rules_with_source_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference = Path(tmp) / "layout_reference.docx"
            _write_reference_docx(reference)

            profile = build_reference_profile(reference, source_type="auto")

        rules = {rule.code: rule for rule in profile.rules}
        for code in {
            "HEADER_FOOTER_RULE_MANUAL_REVIEW_BY_REFERENCE",
            "PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE",
            "FIGURE_CAPTION_BELOW",
            "TABLE_CAPTION_ABOVE",
            "TABLE_LEFT_RIGHT_BORDER_FORBIDDEN",
            "TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE",
        }:
            self.assertIn(code, rules)
            self.assertIsNotNone(rules[code].source_paragraph_index)
            self.assertLessEqual(len(rules[code].source_preview), 120)
            self.assertIn(rules[code].checkability, {"partial", "manual"})


def _write_reference_docx(path: Path) -> None:
    paragraphs = [
        "Header starts from the body; odd and even page headers are different; header top margin is 15mm and footer bottom margin is 15mm.",
        "Page numbers are centered in the footer; front matter uses Roman numerals and body starts with Arabic page numbers.",
        "Every figure has a caption below the figure object, for example Figure 1-1 Fictional figure.",
        "Table captions are above tables; tables should not use left or right borders.",
        "Continued tables across pages should repeat table numbering and mark continued.",
    ]
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')


if __name__ == "__main__":
    unittest.main()
