from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor.delivery_pack import create_delivery_package
from thesis_doctor.docx_reader import read_docx_snapshot
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.reference_case_generator import generate_reference_cases
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.report_writer import write_reference_compare_report
from thesis_doctor.style_extractor import extract_docx_style_profile, extract_paragraph_style_samples


class HeadingStyleCompareTest(unittest.TestCase):
    def test_bad_heading_case_generates_heading_style_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_heading = generate_reference_cases(root)[3]
            snapshot = read_docx_snapshot(bad_heading)
            style_profile = extract_docx_style_profile(bad_heading)
            profile = _heading_reference_profile()

            issues, stats = compare_to_reference_profile(snapshot, style_profile, profile)

        codes = {issue.id for issue in issues}
        self.assertIn("THESIS_TITLE_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("CHAPTER_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertGreater(stats["heading_style_sample_count"], 0)
        self.assertGreater(stats["heading_style_issue_count"], 0)
        self.assertGreater(stats["heading_role_counts"]["chapter_heading"], 0)

    def test_heading_samples_are_privacy_safe_and_include_roles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_heading = generate_reference_cases(Path(tmp))[3]
            samples = extract_paragraph_style_samples(bad_heading)

        roles = {sample.role for sample in samples}
        self.assertIn("thesis_title", roles)
        self.assertIn("chapter_heading", roles)
        self.assertIn("section_heading_level_1", roles)
        self.assertIn("section_heading_level_2", roles)
        self.assertTrue(all(len(sample.text_preview) <= 48 for sample in samples))

    def test_report_summary_audit_and_package_include_heading_fields_without_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report_dir = root / "report"
            bad_heading = generate_reference_cases(root)[3]
            snapshot = read_docx_snapshot(bad_heading)
            style_profile = extract_docx_style_profile(bad_heading)
            profile = _heading_reference_profile()
            issues, stats = compare_to_reference_profile(snapshot, style_profile, profile)

            write_reference_compare_report(report_dir, snapshot, issues, profile, stats)
            summary = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
            audit_text = (report_dir / "reference_profile_audit.md").read_text(encoding="utf-8")

            docs_dir = root / "docs"
            docs_dir.mkdir()
            for name in (
                "customer_report_readme.md",
                "issue_code_dictionary.md",
                "privacy_delivery_checklist.md",
                "customer_faq_reference_compare.md",
                "v02_pretrial_checklist.md",
            ):
                (docs_dir / name).write_text("customer doc", encoding="utf-8")
            zip_path = root / "delivery.zip"
            create_delivery_package(report_dir, zip_path, project_root=root)
            with zipfile.ZipFile(zip_path) as package:
                package_names = package.namelist()

        self.assertGreater(summary["heading_style_sample_count"], 0)
        self.assertGreater(summary["heading_style_mismatch_count"], 0)
        self.assertIn("heading_role_counts", summary)
        self.assertIn("Heading Style Compare Capability", audit_text)
        self.assertIn("Heading Rule Manual Review Scope", audit_text)
        self.assertFalse(any(name.endswith(".docx") for name in package_names))


def _heading_reference_profile() -> ReferenceProfile:
    return ReferenceProfile(
        source_file="reference.docx",
        source_type="specification",
        rules=[
            _rule("THESIS_TITLE_STYLE_RULE", "thesis_title", 22.0, "center"),
            _rule("CHAPTER_HEADING_STYLE_RULE", "chapter_heading", 18.0, "center"),
            _rule("SECTION1_HEADING_STYLE_RULE", "section_heading_level_1", 15.0, "left"),
            _rule("SECTION2_HEADING_STYLE_RULE", "section_heading_level_2", 14.0, "left"),
            _rule("SECTION3_HEADING_STYLE_RULE", "section_heading_level_3", 12.0, "left"),
            FormatRule(
                code="HEADING_TEXT_RULE",
                category="heading_style",
                target="heading_text",
                expected={"max_chars": 15, "forbid_end_punctuation": True},
                checkability="partial",
                source_preview="chapter and section headings should be concise and avoid punctuation",
            ),
        ],
    )


def _rule(code: str, role: str, size_pt: float, alignment: str) -> FormatRule:
    return FormatRule(
        code=code,
        category="heading_style",
        target=role,
        expected={
            "role": role,
            "font_family_candidates": ["SimHei"],
            "font_size_pt": size_pt,
            "alignment": alignment,
            "line_spacing": 1.0,
            "spacing_before_pt": 6.0,
            "spacing_after_pt": 6.0,
        },
        checkability="partial",
        source_preview=f"{role} reference heading rule",
    )


if __name__ == "__main__":
    unittest.main()
