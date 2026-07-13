from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs


ROOT = Path(__file__).resolve().parents[1]


def run_analyze(docx_path: Path, out_dir: Path) -> tuple[set[str], dict[str, object]]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run(
        [sys.executable, "-m", "thesis_doctor", "analyze", str(docx_path), "--out", str(out_dir)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    issue_codes = {issue["code"] for issue in summary["issues"]}
    return issue_codes, summary


class ReferenceChecksTest(unittest.TestCase):
    def test_citation_without_reference_and_uncited_reference_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "references.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "第1章 绪论",
                    "摘要",
                    "关键词：论文格式；体检",
                    "近年来已有研究表明[1-2]，相关方法仍在发展[4]。",
                    "参考文献",
                    "[1] 张三. 论文格式研究.",
                    "[2] 李四. 文档结构检查.",
                    "[3] 王五. 本地处理规范.",
                ],
            )

            issue_codes, summary = run_analyze(docx_path, tmp_path / "report")

        self.assertEqual(summary["reference_item_count"], 3)
        self.assertEqual(summary["body_citation_number_count"], 3)
        self.assertEqual(summary["body_citation_numbers_max"], 4)
        self.assertIn("CITATION_WITHOUT_REFERENCE_ITEM", issue_codes)
        self.assertIn("CITATION_NUMBER_OUT_OF_RANGE", issue_codes)
        self.assertIn("REFERENCE_ITEM_UNCITED", issue_codes)
        self.assertEqual(summary["missing_reference_number_count"], 1)
        self.assertEqual(summary["uncited_reference_count"], 1)

    def test_duplicate_and_sequence_gap_references_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "references.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "正文引用[1]。",
                    "参考文献",
                    "[1] 第一条.",
                    "[1] 重复编号.",
                    "[3] 跳号条目.",
                ],
            )

            issue_codes, _summary = run_analyze(docx_path, tmp_path / "report")

        self.assertIn("REFERENCE_NUMBER_DUPLICATE", issue_codes)
        self.assertIn("REFERENCE_NUMBER_SEQUENCE_GAP", issue_codes)

    def test_references_without_body_citations_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "references.docx"
            create_docx_from_paragraphs(
                docx_path,
                [
                    "第1章 绪论",
                    "这是一段没有编号引用的正文。",
                    "参考文献",
                    "[1] 张三. 论文格式研究.",
                ],
            )

            issue_codes, _summary = run_analyze(docx_path, tmp_path / "report")

        self.assertIn("CITATION_NOT_FOUND", issue_codes)


if __name__ == "__main__":
    unittest.main()
