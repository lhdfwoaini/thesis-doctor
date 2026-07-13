from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_day10_normative_reference_docx, create_thesis_for_reference_compare


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "thesis_doctor", *args],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


class XlsxActionColumnsTest(unittest.TestCase):
    def test_issues_xlsx_customer_sheet_and_technical_action_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thesis = root / "thesis.docx"
            reference = root / "reference.docx"
            out_dir = root / "out"
            create_thesis_for_reference_compare(thesis)
            create_day10_normative_reference_docx(reference)

            result = run_cli(
                "compare",
                "--thesis",
                str(thesis),
                "--reference-format",
                str(reference),
                "--out",
                str(out_dir),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with zipfile.ZipFile(out_dir / "issues.xlsx") as workbook:
                customer_sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
                technical_sheet = workbook.read("xl/worksheets/sheet2.xml").decode("utf-8")

        for header in ("问题位置", "问题说明", "证据片段", "修改建议"):
            self.assertIn(header, customer_sheet)
        self.assertNotIn("修改优先级", customer_sheet)
        for header in (
            "action_priority",
            "recommended_action",
            "reference_basis",
            "manual_review_hint",
            "customer_visible_group",
            "checkability",
            "source_rule_id",
            "source_preview",
        ):
            self.assertIn(header, technical_sheet)
        self.assertNotIn("P1", customer_sheet)
        self.assertNotIn("P2", customer_sheet)


if __name__ == "__main__":
    unittest.main()
