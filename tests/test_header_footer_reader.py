from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from thesis_doctor.header_footer_reader import read_header_footer_snapshot


class HeaderFooterReaderTest(unittest.TestCase):
    def test_reads_header_footer_refs_page_field_and_even_odd_setting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "with_header_footer.docx"
            _write_header_footer_docx(docx_path)

            snapshot = read_header_footer_snapshot(docx_path)

        self.assertEqual(snapshot.section_count, 1)
        self.assertTrue(snapshot.has_even_and_odd_headers)
        self.assertEqual(snapshot.header_reference_count, 1)
        self.assertEqual(snapshot.footer_reference_count, 1)
        self.assertTrue(snapshot.page_number_field_found)
        self.assertEqual(snapshot.page_number_format, "decimal")
        self.assertEqual(snapshot.page_number_start, 1)
        self.assertLessEqual(max(len(item) for item in snapshot.footer_previews), 80)


def _write_header_footer_docx(path: Path) -> None:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>
    <w:p><w:r><w:t>Fictional body only.</w:t></w:r></w:p>
    <w:sectPr>
      <w:headerReference w:type="default" r:id="rId1"/>
      <w:footerReference w:type="default" r:id="rId2"/>
      <w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="851" w:footer="851"/>
      <w:pgNumType w:start="1" w:fmt="decimal"/>
    </w:sectPr>
  </w:body>
</w:document>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
</Relationships>"""
    footer_xml = """<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>
</w:ftr>"""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as docx:
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/_rels/document.xml.rels", rels_xml)
        docx.writestr("word/header1.xml", '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Short header</w:t></w:r></w:p></w:hdr>')
        docx.writestr("word/footer1.xml", footer_xml)
        docx.writestr("word/settings.xml", '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:evenAndOddHeaders/></w:settings>')


if __name__ == "__main__":
    unittest.main()
