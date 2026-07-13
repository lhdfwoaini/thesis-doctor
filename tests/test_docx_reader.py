from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thesis_doctor.docx_reader import read_docx_snapshot

from tests.helpers import LONG_PARAGRAPH, create_minimal_docx


class DocxReaderTest(unittest.TestCase):
    def test_reads_minimal_docx_structure_without_full_text_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "demo.docx"
            create_minimal_docx(docx_path)

            snapshot = read_docx_snapshot(docx_path)

        self.assertEqual(snapshot.file_name, "demo.docx")
        self.assertEqual(snapshot.paragraph_count, 6)
        self.assertEqual(snapshot.table_count, 1)
        self.assertEqual(snapshot.heading_candidate_count, 2)
        self.assertEqual(snapshot.figure_caption_candidate_count, 1)
        self.assertEqual(snapshot.table_caption_candidate_count, 1)
        self.assertTrue(snapshot.reference_section_found)
        self.assertEqual(snapshot.parse_warnings, [])

        previews = [paragraph.text_preview for paragraph in snapshot.paragraphs]
        self.assertNotIn(LONG_PARAGRAPH, previews)
        self.assertTrue(any(preview.endswith("...") for preview in previews))

        first = snapshot.paragraphs[0]
        self.assertEqual(first.index, 1)
        self.assertEqual(first.style_id, "Heading1")
        self.assertEqual(first.style_name, "Heading 1")
        self.assertTrue(first.is_heading_candidate)


if __name__ == "__main__":
    unittest.main()
