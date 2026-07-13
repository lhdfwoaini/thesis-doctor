from __future__ import annotations

import unittest

from thesis_doctor.word_units import (
    chinese_font_size_to_pt,
    half_points_to_pt,
    mm_to_twips,
    twips_to_mm,
)


class WordUnitsTest(unittest.TestCase):
    def test_twips_and_mm_conversion(self) -> None:
        self.assertAlmostEqual(twips_to_mm(1440), 25.4, places=2)
        self.assertAlmostEqual(mm_to_twips(25), 1417, delta=1)

    def test_half_points_to_pt(self) -> None:
        self.assertEqual(half_points_to_pt(24), 12.0)

    def test_chinese_font_size_mapping(self) -> None:
        self.assertEqual(chinese_font_size_to_pt("小四"), 12.0)
        self.assertEqual(chinese_font_size_to_pt("五号"), 10.5)


if __name__ == "__main__":
    unittest.main()
