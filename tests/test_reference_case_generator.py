from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.reference_case_generator import generate_reference_cases


class ReferenceCaseGeneratorTest(unittest.TestCase):
    def test_generates_fictional_reference_compare_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generated = generate_reference_cases(out_dir)

            names = {path.name for path in generated}

        self.assertEqual(
            names,
            {
                "reference_case_good_enough.docx",
                "reference_case_bad_style.docx",
                "reference_case_bad_structure.docx",
                "reference_case_bad_heading_style.docx",
                "reference_case_bad_layout_table.docx",
            },
        )

    def test_generated_cases_are_valid_docx_and_do_not_contain_real_thesis_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            generated = generate_reference_cases(Path(tmp))
            for path in generated:
                with zipfile.ZipFile(path) as docx:
                    names = set(docx.namelist())
                    document_xml = docx.read("word/document.xml").decode("utf-8")
                self.assertIn("word/document.xml", names)
                self.assertIn("word/styles.xml", names)
                self.assertNotIn("REAL_THESIS_CONTENT", document_xml)


if __name__ == "__main__":
    unittest.main()
