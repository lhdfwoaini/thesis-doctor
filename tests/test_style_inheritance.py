from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from thesis_doctor.style_extractor import extract_docx_style_profile


class StyleInheritanceTest(unittest.TestCase):
    def test_normal_style_inherits_from_based_on_style(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "inherited.docx"
            _create_docx_with_inherited_normal_style(docx_path)

            profile = extract_docx_style_profile(docx_path)

        self.assertEqual(profile.body_font, "宋体")
        self.assertEqual(profile.body_size_half_points, 24)
        self.assertEqual(profile.body_line_spacing_twips, 360)
        self.assertEqual(profile.body_spacing_before_twips, 0)
        self.assertEqual(profile.body_spacing_after_twips, 0)
        self.assertIn("Normal", profile.paragraph_styles)
        self.assertEqual(profile.paragraph_styles["Normal"]["based_on"], "BaseBody")


def _create_docx_with_inherited_normal_style(path: Path) -> None:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>body paragraph</w:t></w:r></w:p>
    <w:sectPr>
      <w:pgSz w:w="11906" w:h="16838"/>
      <w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417"/>
    </w:sectPr>
  </w:body>
</w:document>
"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="BaseBody">
    <w:name w:val="Base Body"/>
    <w:pPr>
      <w:spacing w:line="360" w:lineRule="auto" w:before="0" w:after="0"/>
    </w:pPr>
    <w:rPr>
      <w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体"/>
      <w:sz w:val="24"/>
    </w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:basedOn w:val="BaseBody"/>
  </w:style>
</w:styles>
"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", styles_xml)


if __name__ == "__main__":
    unittest.main()
