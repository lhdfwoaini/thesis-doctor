from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.xlsx_writer import write_issues_xlsx


class XlsxUsabilityTest(unittest.TestCase):
    def test_customer_and_technical_sheets_have_freeze_filter_and_readable_widths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.xlsx"
            write_issues_xlsx(
                path,
                [
                    {
                        "severity": "warning",
                        "category": "reference_caption_position",
                        "code": "FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE",
                        "location": "paragraph 8",
                        "message": "Figure caption position may differ from the reference format.",
                        "evidence_preview": "Figure 1-1 fictional caption",
                        "suggestion": "checkability=partial; source_preview=figure captions should be below figures",
                        "action_priority": "P2",
                        "recommended_action": "Review figure/table caption placement in Word/WPS.",
                        "reference_basis": "reference format requires: figure captions should be below figures",
                        "manual_review_hint": "Partially checkable; review rendered Word/WPS result.",
                        "customer_visible_group": "Suggested Review",
                        "checkability": "partial",
                        "source_rule_id": "FIGURE_CAPTION_POSITION_MISMATCH",
                        "source_preview": "figure captions should be below figures",
                    }
                ],
            )

            with zipfile.ZipFile(path) as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        for worksheet in (customer_sheet, technical_sheet):
            self.assertIn("<sheetViews>", worksheet)
            self.assertIn('state="frozen"', worksheet)
            self.assertIn('topLeftCell="A2"', worksheet)
            self.assertIn("<autoFilter", worksheet)
            self.assertIn('customWidth="1"', worksheet)
        self.assertIn('ref="A1:E2"', customer_sheet)
        self.assertIn('ref="A1:O2"', technical_sheet)
        self.assertIn('width="58"', customer_sheet)
        self.assertIn('width="42"', technical_sheet)
        self.assertIn("图题位置需要人工复核。", customer_sheet)
        self.assertNotIn("P2", customer_sheet)
        self.assertNotIn("checkability", customer_sheet)


if __name__ == "__main__":
    unittest.main()
