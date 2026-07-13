from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_reference_format_docx, create_thesis_for_reference_compare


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


class CompareReferenceProfileOutputTest(unittest.TestCase):
    def test_compare_summary_and_issues_explain_reference_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            thesis_docx = tmp_path / "thesis.docx"
            reference_docx = tmp_path / "reference.docx"
            out_dir = tmp_path / "out"
            create_thesis_for_reference_compare(thesis_docx)
            create_reference_format_docx(reference_docx)

            result = run_cli(
                "compare",
                "--thesis",
                str(thesis_docx),
                "--reference-format",
                str(reference_docx),
                "--out",
                str(out_dir),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            profile = json.loads((out_dir / "reference_profile.json").read_text(encoding="utf-8"))
            report_md = (out_dir / "report.md").read_text(encoding="utf-8")

        self.assertEqual(summary["mode"], "reference_compare")
        self.assertEqual(summary["legacy_mode"], "compare")
        self.assertEqual(summary["reference_profile"]["reference_kind"], profile["reference_kind"])
        self.assertGreater(summary["reference_profile"]["machine_checkable_count"], 0)
        self.assertFalse(summary["content_saved"])
        self.assertEqual(summary["privacy_mode"], "preview_only")
        self.assertIn("PAGE_MARGIN_MISMATCH_BY_REFERENCE", summary["issue_code_counts"])
        reference_issue = next(
            row for row in summary["issues"] if row["code"].endswith("_BY_REFERENCE")
        )
        self.assertIn("source_preview", reference_issue["suggestion"])
        self.assertIn("checkability", reference_issue["suggestion"])
        self.assertIn("confidence", reference_issue["suggestion"])
        self.assertIn("reference_profile.json", summary["outputs"])
        self.assertIn("技术明细说明", report_md)

    def test_package_includes_reference_profile_but_skips_original_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            thesis_docx = tmp_path / "thesis.docx"
            reference_docx = tmp_path / "reference.docx"
            out_dir = tmp_path / "out"
            package_path = tmp_path / "delivery.zip"
            create_thesis_for_reference_compare(thesis_docx)
            create_reference_format_docx(reference_docx)

            compare = run_cli(
                "compare",
                "--thesis",
                str(thesis_docx),
                "--reference-format",
                str(reference_docx),
                "--out",
                str(out_dir),
            )
            self.assertEqual(compare.returncode, 0, compare.stderr)
            (out_dir / "copied_thesis.docx").write_bytes(thesis_docx.read_bytes())
            (out_dir / "copied_reference.docx").write_bytes(reference_docx.read_bytes())

            package = run_cli("package", str(out_dir), "--out", str(package_path))

            self.assertEqual(package.returncode, 0, package.stderr)
            with zipfile.ZipFile(package_path) as archive:
                names = set(archive.namelist())

        self.assertIn("reference_profile.json", names)
        self.assertFalse(any(name.lower().endswith(".docx") for name in names))

    def test_real_reference_format_docx_smoke_is_skipped_when_missing(self) -> None:
        reference_docx = ROOT / "references" / "毕业论文格式.docx"
        if not reference_docx.exists():
            self.skipTest("references/毕业论文格式.docx is missing")


if __name__ == "__main__":
    unittest.main()
