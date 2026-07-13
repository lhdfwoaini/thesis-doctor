from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thesis_doctor.docx_reader import read_docx_snapshot
from thesis_doctor.rule_engine import run_checks

from tests.helpers import create_docx_from_paragraphs


def issue_codes(paragraphs: list[str], *, table_count: int = 0) -> set[str]:
    with tempfile.TemporaryDirectory() as tmp:
        docx_path = Path(tmp) / "case.docx"
        create_docx_from_paragraphs(docx_path, paragraphs, table_count=table_count)
        snapshot = read_docx_snapshot(docx_path)
    return {issue.id for issue in run_checks(snapshot)}


class FormatRulesTest(unittest.TestCase):
    def test_normal_headings_do_not_report_level_jump(self) -> None:
        codes = issue_codes(["第1章 绪论", "1.1 研究背景", "1.2 研究方法", "摘要", "关键词", "参考文献"])

        self.assertNotIn("HEADING_LEVEL_JUMP", codes)

    def test_heading_level_jump_is_reported(self) -> None:
        codes = issue_codes(["1 绪论", "1.1.1 研究方法", "摘要", "关键词", "参考文献"])

        self.assertIn("HEADING_LEVEL_JUMP", codes)

    def test_duplicate_heading_number_is_reported(self) -> None:
        codes = issue_codes(["1 绪论", "1.1 研究背景", "1.1 研究意义", "摘要", "关键词", "参考文献"])

        self.assertIn("HEADING_NUMBER_DUPLICATE", codes)

    def test_abstract_and_keywords_present_are_not_reported_missing(self) -> None:
        codes = issue_codes(["第1章 绪论", "摘要", "关键词", "参考文献"])

        self.assertNotIn("ABSTRACT_MISSING", codes)
        self.assertNotIn("KEYWORDS_MISSING", codes)

    def test_spaced_cjk_abstract_and_keywords_are_detected(self) -> None:
        codes = issue_codes(["1 绪论", "摘  要", "关 键 词：格式；体检", "参考文献"])

        self.assertNotIn("ABSTRACT_MISSING", codes)
        self.assertNotIn("KEYWORDS_MISSING", codes)

    def test_english_abstract_and_keyword_variants_are_detected(self) -> None:
        codes = issue_codes(["1 Introduction", "ABSTRACT", "Key words: format; checker", "References"])

        self.assertNotIn("ABSTRACT_MISSING", codes)
        self.assertNotIn("KEYWORDS_MISSING", codes)

    def test_missing_abstract_is_reported(self) -> None:
        codes = issue_codes(["第1章 绪论", "关键词", "参考文献"])

        self.assertIn("ABSTRACT_MISSING", codes)

    def test_abstract_without_keywords_is_reported(self) -> None:
        codes = issue_codes(["第1章 绪论", "摘要", "参考文献"])

        self.assertIn("KEYWORDS_MISSING", codes)

    def test_figure_caption_duplicate_and_gap_are_reported(self) -> None:
        duplicate_codes = issue_codes(["摘要", "关键词", "图1-1 模型", "图1-1 模型副本", "参考文献"])
        gap_codes = issue_codes(["摘要", "关键词", "图1-1 模型", "图1-3 结果", "参考文献"])

        self.assertIn("FIGURE_CAPTION_DUPLICATE", duplicate_codes)
        self.assertIn("FIGURE_CAPTION_SEQUENCE_GAP", gap_codes)

    def test_table_caption_duplicate_and_missing_are_reported(self) -> None:
        duplicate_codes = issue_codes(["摘要", "关键词", "表1-1 参数", "表1-1 参数副本", "参考文献"])
        missing_codes = issue_codes(["摘要", "关键词", "参考文献"], table_count=1)

        self.assertIn("TABLE_CAPTION_DUPLICATE", duplicate_codes)
        self.assertIn("TABLE_WITHOUT_CAPTION", missing_codes)


if __name__ == "__main__":
    unittest.main()
