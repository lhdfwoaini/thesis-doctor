from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from thesis_doctor.docx_reader import read_docx_snapshot
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.layout_inspector import inspect_layout
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.style_extractor import extract_docx_style_profile


class LayoutTableRulesTest(unittest.TestCase):
    def test_table_caption_below_and_left_right_borders_trigger_reference_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            thesis = Path(tmp) / "bad_table.docx"
            _write_table_docx(thesis)

            layout = inspect_layout(thesis)
            issues, stats = compare_to_reference_profile(
                read_docx_snapshot(thesis),
                extract_docx_style_profile(thesis),
                _reference_profile(),
            )

        self.assertEqual(layout.blocks[0].block_type, "table")
        codes = {issue.id for issue in issues}
        self.assertIn("TABLE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("TABLE_LEFT_RIGHT_BORDER_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertGreaterEqual(stats["table_border_issue_count"], 1)


def _reference_profile() -> ReferenceProfile:
    return ReferenceProfile(
        source_file="reference.docx",
        source_type="specification",
        rules=[
            FormatRule(
                code="TABLE_CAPTION_ABOVE",
                category="table_caption",
                target="table_caption_position",
                expected={"position": "above"},
                checkability="partial",
                source_preview="table caption above",
            ),
            FormatRule(
                code="TABLE_LEFT_RIGHT_BORDER_FORBIDDEN",
                category="table_border",
                target="left_right_border",
                expected={"allow_left_right_border": False},
                checkability="partial",
                source_preview="no left or right table borders",
            ),
        ],
    )


def _write_table_docx(path: Path) -> None:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tblPr><w:tblBorders>
        <w:left w:val="single" w:sz="8" w:color="000000"/>
        <w:right w:val="single" w:sz="8" w:color="000000"/>
      </w:tblBorders></w:tblPr>
      <w:tr><w:tc><w:p><w:r><w:t>fictional cell</w:t></w:r></w:p></w:tc></w:tr>
    </w:tbl>
    <w:p><w:r><w:t>Table 1-1 Fictional caption below table</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')


if __name__ == "__main__":
    unittest.main()
