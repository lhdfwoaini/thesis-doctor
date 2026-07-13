from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from thesis_doctor.docx_reader import read_docx_snapshot
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.reference_case_generator import generate_reference_cases
from thesis_doctor.reference_profile import FormatRule, ReferenceProfile
from thesis_doctor.style_extractor import extract_docx_style_profile, extract_paragraph_style_samples


class EffectiveStyleCompareTest(unittest.TestCase):
    def test_extracts_paragraph_effective_style_samples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_style = generate_reference_cases(Path(tmp))[1]
            samples = extract_paragraph_style_samples(bad_style)

        body_samples = [sample for sample in samples if sample.role == "body"]
        self.assertTrue(body_samples)
        self.assertEqual(body_samples[0].effective_font, "Arial")
        self.assertEqual(body_samples[0].effective_size_pt, 10.5)
        self.assertEqual(body_samples[0].effective_line_spacing, 1.0)
        self.assertLessEqual(len(body_samples[0].text_preview), 48)

    def test_body_effective_style_mismatch_generates_sample_issue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_style = generate_reference_cases(Path(tmp))[1]
            snapshot = read_docx_snapshot(bad_style)
            style_profile = extract_docx_style_profile(bad_style)
            profile = ReferenceProfile(
                source_file="reference.docx",
                source_type="specification",
                rules=[
                    FormatRule(
                        code="BODY_FONT_SONGTI",
                        category="body_style",
                        target="body_font",
                        expected={"font_family_candidates": ["宋体", "SimSun", "瀹嬩綋"]},
                        checkability="partial",
                    ),
                    FormatRule(
                        code="BODY_SIZE_XIAOSI",
                        category="body_style",
                        target="body_size",
                        expected={"font_size_pt": 12.0},
                        checkability="partial",
                    ),
                    FormatRule(
                        code="BODY_LINE_SPACING_1_5",
                        category="body_style",
                        target="line_spacing",
                        expected={"line_spacing": 1.5, "line_spacing_twips": 360},
                        checkability="partial",
                    ),
                ],
            )

            issues, stats = compare_to_reference_profile(snapshot, style_profile, profile)

        codes = {issue.id for issue in issues}
        self.assertIn("BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertIn("BODY_EFFECTIVE_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE", codes)
        self.assertGreater(stats["style_sample_counts"]["body"], 0)


if __name__ == "__main__":
    unittest.main()
