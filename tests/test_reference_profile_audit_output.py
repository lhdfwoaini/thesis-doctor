from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare
from thesis_doctor.cli import handle_compare


class _Args:
    def __init__(self, thesis: Path, reference_format: Path, out_dir: Path) -> None:
        self.thesis = thesis
        self.reference_format = reference_format
        self.out_dir = out_dir
        self.reference_source_type = "auto"


class ReferenceProfileAuditOutputTest(unittest.TestCase):
    def test_compare_writes_reference_profile_audit_without_full_reference_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            exit_code = handle_compare(_Args(thesis, reference, out_dir))
            audit_text = (out_dir / "reference_profile_audit.md").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn("reference_profile_audit", audit_text)
        self.assertIn("auto", audit_text)
        self.assertIn("partial", audit_text)
        self.assertIn("manual", audit_text)
        self.assertIn("unsupported", audit_text)
        self.assertNotIn("DAY10_FULL_REFERENCE_PARAGRAPH_SHOULD_NOT_BE_SAVED", audit_text)


if __name__ == "__main__":
    unittest.main()
