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


class FigureCaptionPositionTest(unittest.TestCase):
    def test_figure_caption_before_drawing_triggers_position_issue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            thesis = Path(tmp) / "bad_figure.docx"
            _write_figure_docx(thesis, caption=True)

            layout = inspect_layout(thesis)
            issues, _stats = compare_to_reference_profile(
                read_docx_snapshot(thesis),
                extract_docx_style_profile(thesis),
                _reference_profile(),
            )

        self.assertTrue(any(block.has_drawing_or_picture for block in layout.blocks))
        self.assertIn("FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE", {issue.id for issue in issues})

    def test_figure_without_nearby_caption_triggers_missing_caption_issue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            thesis = Path(tmp) / "missing_caption.docx"
            _write_figure_docx(thesis, caption=False)

            issues, _stats = compare_to_reference_profile(
                read_docx_snapshot(thesis),
                extract_docx_style_profile(thesis),
                _reference_profile(),
            )

        self.assertIn("FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE", {issue.id for issue in issues})


def _reference_profile() -> ReferenceProfile:
    return ReferenceProfile(
        source_file="reference.docx",
        source_type="specification",
        rules=[
            FormatRule(
                code="FIGURE_CAPTION_BELOW",
                category="figure_caption",
                target="figure_caption_position",
                expected={"position": "below"},
                checkability="partial",
                source_preview="figure caption below",
            )
        ],
    )


def _write_figure_docx(path: Path, *, caption: bool) -> None:
    caption_xml = '<w:p><w:r><w:t>Figure 1-1 Fictional caption above figure</w:t></w:r></w:p>' if caption else ""
    document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    {caption_xml}
    <w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"/></w:drawing></w:r></w:p>
    <w:p><w:r><w:t>Fictional body paragraph.</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')


if __name__ == "__main__":
    unittest.main()
