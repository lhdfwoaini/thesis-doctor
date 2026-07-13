from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_minimal_docx


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "thesis_doctor", *args],
        cwd=cwd or ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


class CliSmokeTest(unittest.TestCase):
    def test_help_shows_analyze_command(self) -> None:
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("analyze", result.stdout)
        self.assertIn("论文格式体检助手", result.stdout)

    def test_analyze_reports_missing_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "report"
            result = run_cli("analyze", "missing.docx", "--out", str(out_dir))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("输入文件不存在", result.stderr)

    def test_analyze_invalid_docx_reports_parse_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_docx = tmp_path / "sample.docx"
            input_docx.write_bytes(b"placeholder docx bytes")
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(input_docx), "--out", str(out_dir))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("解析 docx 失败", result.stderr)

    def test_analyze_valid_docx_lists_all_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_docx = tmp_path / "sample.docx"
            create_minimal_docx(input_docx)
            out_dir = tmp_path / "report"

            result = run_cli("analyze", str(input_docx), "--out", str(out_dir))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("report.md", result.stdout)
        self.assertIn("report.html", result.stdout)
        self.assertIn("issues.xlsx", result.stdout)
        self.assertIn("summary.json", result.stdout)


if __name__ == "__main__":
    unittest.main()
