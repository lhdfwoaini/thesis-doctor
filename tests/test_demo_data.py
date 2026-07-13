from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.demo_data import create_demo_docx
from thesis_doctor.docx_reader import read_docx_snapshot
from tests.helpers import LONG_PARAGRAPH


class DemoDataTest(unittest.TestCase):
    def test_create_demo_docx_generates_parseable_fictional_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "demo_input.docx"

            created = create_demo_docx(docx_path)
            snapshot = read_docx_snapshot(created)

            self.assertEqual(created, docx_path)
            self.assertTrue(docx_path.exists())
            self.assertTrue(zipfile.is_zipfile(docx_path))
            self.assertGreaterEqual(snapshot.paragraph_count, 8)
            self.assertGreaterEqual(snapshot.table_count, 1)
            self.assertTrue(any("虚构" in paragraph.text_preview for paragraph in snapshot.paragraphs))
            self.assertFalse(any(LONG_PARAGRAPH in paragraph.text_preview for paragraph in snapshot.paragraphs))


if __name__ == "__main__":
    unittest.main()
