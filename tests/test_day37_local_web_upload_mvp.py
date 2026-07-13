from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from thesis_doctor import local_web


class Day37LocalWebUploadMvpTests(unittest.TestCase):
    def test_original_basename_accepts_chinese_spaces_parentheses_and_uppercase_docx(self) -> None:
        name = local_web.original_basename(r"C:\fakepath\北江水动力与水质模型研究（最终版）.DOCX")

        self.assertEqual(name, "北江水动力与水质模型研究（最终版）.DOCX")
        local_web.validate_docx_name(name)

    def test_validate_docx_name_rejects_non_docx(self) -> None:
        with self.assertRaises(local_web.UploadValidationError):
            local_web.validate_docx_name("论文.pdf")

    def test_create_order_workspace_uses_safe_internal_names_and_metadata_has_no_body(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp_path = Path(temp_dir)
            workspace = local_web.create_order_workspace(
                base_dir=tmp_path,
                thesis_original_name="张三 论文（最终版）.DOCX",
                thesis_bytes=b"PK fake thesis bytes with no thesis body",
                reference_original_name="某大学 格式规范2026.docx",
                reference_bytes=b"PK fake reference bytes with no reference body",
                order_id="order_20260629_120000_abcdef12",
            )

            metadata = json.loads(workspace.metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(workspace.thesis_path.name, "thesis.docx")
            self.assertEqual(workspace.reference_format_path.name, "reference_format.docx")
            self.assertEqual(metadata["thesis"]["original_name"], "张三 论文（最终版）.DOCX")
            self.assertEqual(metadata["reference_format"]["original_name"], "某大学 格式规范2026.docx")
            self.assertNotIn("fake thesis bytes", workspace.metadata_path.read_text(encoding="utf-8"))
            self.assertNotIn("fake reference bytes", workspace.metadata_path.read_text(encoding="utf-8"))

    def test_delete_uploaded_sources_removes_only_input_docx(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp_path = Path(temp_dir)
            input_dir = tmp_path / "input"
            input_dir.mkdir()
            (input_dir / "thesis.docx").write_bytes(b"thesis")
            (input_dir / "reference_format.docx").write_bytes(b"reference")
            (input_dir / "notes.txt").write_text("keep", encoding="utf-8")

            deleted = local_web.delete_uploaded_sources(input_dir)

            self.assertEqual(sorted(path.name for path in deleted), ["reference_format.docx", "thesis.docx"])
            self.assertFalse((input_dir / "thesis.docx").exists())
            self.assertFalse((input_dir / "reference_format.docx").exists())
            self.assertTrue((input_dir / "notes.txt").exists())

    def test_count_docx_in_delivery_pack(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp_path = Path(temp_dir)
            clean_zip = tmp_path / "delivery_pack.zip"
            with zipfile.ZipFile(clean_zip, "w") as archive:
                archive.writestr("report.html", "<html></html>")
                archive.writestr("issues.xlsx", b"xlsx")
            self.assertEqual(local_web.count_docx_in_zip(clean_zip), 0)

            bad_zip = tmp_path / "bad_delivery_pack.zip"
            with zipfile.ZipFile(bad_zip, "w") as archive:
                archive.writestr("report.html", "<html></html>")
                archive.writestr("original.DOCX", b"docx")
            self.assertEqual(local_web.count_docx_in_zip(bad_zip), 1)

    def test_failure_page_provides_delete_uploaded_sources_button(self) -> None:
        page = local_web.render_failure_page("order_20260629_120000_abcdef12", {"status": "failed"})

        self.assertIn("/runs/order_20260629_120000_abcdef12/delete-sources", page)
        self.assertIn("删除本次上传原文", page)


if __name__ == "__main__":
    unittest.main()
