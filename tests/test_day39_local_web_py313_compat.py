from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_reference_format_docx
from thesis_doctor import local_web
from thesis_doctor.docx_role_detector import detect_docx_role


class Day39LocalWebPy313CompatTests(unittest.TestCase):
    def test_local_web_source_does_not_import_cgi(self) -> None:
        source = Path(local_web.__file__).read_text(encoding="utf-8")

        self.assertNotIn("import cgi", source)
        self.assertNotIn("cgi.FieldStorage", source)

    def test_multipart_upload_parser_reads_expected_file_fields_and_chinese_names(self) -> None:
        body, content_type = _build_multipart(
            [
                (
                    "thesis_file",
                    "北江水动力与水质模型研究（最终版）.DOCX",
                    b"PK thesis bytes",
                ),
                (
                    "reference_file",
                    "某大学研究生学位论文格式规范2026.docx",
                    b"PK reference bytes",
                ),
            ],
        )

        upload = local_web.parse_multipart_upload(content_type, body)

        self.assertEqual(upload.thesis_filename, "北江水动力与水质模型研究（最终版）.DOCX")
        self.assertEqual(upload.reference_filename, "某大学研究生学位论文格式规范2026.docx")
        self.assertEqual(upload.thesis_bytes, b"PK thesis bytes")
        self.assertEqual(upload.reference_bytes, b"PK reference bytes")

    def test_multipart_upload_parser_allows_uppercase_docx_and_rejects_non_docx(self) -> None:
        ok_body, ok_content_type = _build_multipart(
            [
                ("thesis_file", "论文.DOCX", b"PK thesis bytes"),
                ("reference_file", "格式要求.DOCX", b"PK reference bytes"),
            ],
        )

        upload = local_web.parse_multipart_upload(ok_content_type, ok_body)

        self.assertEqual(upload.thesis_filename, "论文.DOCX")
        self.assertEqual(upload.reference_filename, "格式要求.DOCX")

        bad_body, bad_content_type = _build_multipart(
            [
                ("thesis_file", "论文.pdf", b"not docx"),
                ("reference_file", "格式要求.docx", b"PK reference bytes"),
            ],
        )
        with self.assertRaises(local_web.UploadValidationError):
            local_web.parse_multipart_upload(bad_content_type, bad_body)

    def test_swapped_upload_still_precheck_failed_after_multipart_parse(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.docx"
            reference = tmp / "参考格式.docx"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            body, content_type = _build_multipart(
                [
                    ("thesis_file", "参考格式.docx", reference.read_bytes()),
                    ("reference_file", "论文.docx", thesis.read_bytes()),
                ],
            )

            upload = local_web.parse_multipart_upload(content_type, body)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name=upload.thesis_filename,
                thesis_bytes=upload.thesis_bytes,
                reference_original_name=upload.reference_filename,
                reference_bytes=upload.reference_bytes,
                order_id="order_swapped_py313",
            )

            with self.assertRaises(local_web.RolePrecheckError):
                local_web.precheck_workspace_roles(workspace, cleanup_sources=True)

            self.assertFalse((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertFalse((workspace.output_dir / "delivery_pack.zip").exists())
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_correct_order_still_generates_report_and_clean_delivery_pack(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.DOCX"
            reference = tmp / "参考格式.DOCX"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            body, content_type = _build_multipart(
                [
                    ("thesis_file", "论文.DOCX", thesis.read_bytes()),
                    ("reference_file", "参考格式.DOCX", reference.read_bytes()),
                ],
            )
            upload = local_web.parse_multipart_upload(content_type, body)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name=upload.thesis_filename,
                thesis_bytes=upload.thesis_bytes,
                reference_original_name=upload.reference_filename,
                reference_bytes=upload.reference_bytes,
                order_id="order_ok_py313",
            )
            original = local_web.run_trial_run

            def fake_run_trial_run(**kwargs):
                out_dir = kwargs["out_dir"]
                (out_dir / "compare_report").mkdir(parents=True, exist_ok=True)
                (out_dir / "compare_report" / "report.html").write_text("<html></html>", encoding="utf-8")
                with zipfile.ZipFile(out_dir / "delivery_pack.zip", "w") as archive:
                    archive.writestr("report.html", "<html></html>")
                return {"ready_for_trial_delivery": True}

            local_web.run_trial_run = fake_run_trial_run
            try:
                metadata = local_web.run_trial_for_workspace(workspace, cleanup_sources=True)
            finally:
                local_web.run_trial_run = original

            self.assertEqual(metadata["status"], "succeeded")
            self.assertTrue((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertEqual(metadata["docx_in_delivery_pack_count"], 0)
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_delivery_pack_docx_count_remains_zero_for_generated_zip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "delivery_pack.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("report.html", "<html></html>")
                archive.writestr("issues.xlsx", b"xlsx")

            self.assertEqual(local_web.count_docx_in_zip(zip_path), 0)


def _build_multipart(parts: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = "----thesis-doctor-day39-boundary"
    chunks: list[bytes] = []
    for field_name, filename, content in parts:
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
                "Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n"
                "\r\n"
            ).encode("utf-8")
        )
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _create_thesis_sample(path: Path) -> None:
    from tests.helpers import create_docx_from_paragraphs

    create_docx_from_paragraphs(
        path,
        [
            "摘要",
            "本文围绕河流水动力与水质模型展开研究，构建指标体系并开展实证分析。",
            "关键词：水动力；水质；模型",
            "Abstract",
            "This thesis studies hydrodynamics and water quality.",
            ('<w:pStyle w:val="Heading1"/>', "第一章 绪论"),
            ('<w:pStyle w:val="Heading2"/>', "1.1 研究背景"),
            "这是第一章中的正文自然段，包含较长的中文描述，用于模拟真实论文正文，并引用已有研究[1]作为依据。",
            "本文技术路线如图1-1所示，变量说明见表1-1。",
            "参考文献",
            "[1] 张三. 水质模型研究[J]. 环境科学, 2024.",
        ],
    )


if __name__ == "__main__":
    unittest.main()
