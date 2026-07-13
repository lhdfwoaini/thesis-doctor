from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs, create_reference_format_docx
from thesis_doctor import local_web
from thesis_doctor.docx_role_detector import detect_docx_role


class Day38DocxRolePrecheckTests(unittest.TestCase):
    def test_thesis_sample_is_detected_as_thesis(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "北江论文（最终版）.DOCX"
            _create_thesis_sample(path)

            result = detect_docx_role(path)

            self.assertEqual(result["role_guess"], "thesis")
            self.assertGreaterEqual(result["confidence"], 0.6)
            self.assertIn("paragraph_count", result["signals"])

    def test_reference_format_sample_is_detected_as_reference_format(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "学校论文格式要求.DOCX"
            create_reference_format_docx(path)

            result = detect_docx_role(path)

            self.assertEqual(result["role_guess"], "reference_format")
            self.assertGreaterEqual(result["confidence"], 0.6)
            self.assertIn("reference_score", result["signals"])

    def test_mixed_reference_format_with_template_examples_is_not_misclassified_as_thesis(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "学校论文格式规范与模板样例.docx"
            create_docx_from_paragraphs(
                path,
                [
                    "研究生学位论文格式要求与撰写规范",
                    "页面设置：A4 纸，页边距上、下、左、右均为 25mm。",
                    "正文采用小四宋体，英文和数字采用 Times New Roman，1.5 倍行距，首行缩进 2 字符。",
                    "图题置于图下，表题置于表上，图号和表序按章编号。",
                    "参考文献格式采用 GB/T 7714，参考文献条目应包含 [J]、[M]、[D] 等文献类型标识。",
                    "以下为论文模板样例，不代表正文内容。",
                    "摘要",
                    "关键词：格式；模板；规范",
                    "第一章 绪论",
                    "1.1 研究背景及意义",
                    "参考文献",
                    "[1] 张三. 模板样例[J].",
                ],
            )

            result = detect_docx_role(path)

            self.assertEqual(result["role_guess"], "reference_format")
            self.assertGreaterEqual(result["confidence"], 0.6)

    def test_reference_format_with_many_template_body_examples_still_prefers_reference_role(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "学校论文格式规范长模板.docx"
            paragraphs = [
                "研究生学位论文格式要求与撰写规范",
                "页面设置：A4 纸，页边距上、下、左、右均为 25mm。",
                "正文采用小四宋体，英文和数字采用 Times New Roman，1.5 倍行距，首行缩进 2 字符。",
                "图题置于图下，表题置于表上，图号和表序按章编号。",
                "参考文献格式采用 GB/T 7714，参考文献条目应包含 [J]、[M]、[D] 等文献类型标识。",
                "以下为论文模板样例，不代表正文内容。",
                "摘要",
                "关键词：格式；模板；规范",
                "第一章 绪论",
                "1.1 研究背景及意义",
            ]
            paragraphs.extend(
                f"这是模板中的正文样例段落第{i}段，用于展示论文正文排版效果，虽然看起来像自然段，但它属于参考格式文件中的样例内容。"
                for i in range(30)
            )
            paragraphs.extend(["参考文献", "[1] 张三. 模板样例[J]."])
            create_docx_from_paragraphs(path, paragraphs)

            result = detect_docx_role(path)

            self.assertEqual(result["role_guess"], "reference_format")
            self.assertGreaterEqual(result["confidence"], 0.6)

    def test_swapped_upload_is_blocked_before_trial_run_and_outputs_are_not_created(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.docx"
            reference = tmp / "格式要求.docx"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name="格式要求.docx",
                thesis_bytes=reference.read_bytes(),
                reference_original_name="论文.docx",
                reference_bytes=thesis.read_bytes(),
                order_id="order_swapped",
            )

            called = {"trial_run": False}
            original = local_web.run_trial_run

            def fake_run_trial_run(**_kwargs):
                called["trial_run"] = True
                return {"ready_for_trial_delivery": True}

            local_web.run_trial_run = fake_run_trial_run
            try:
                with self.assertRaises(local_web.RolePrecheckError) as context:
                    local_web.run_trial_for_workspace(workspace)
            finally:
                local_web.run_trial_run = original

            self.assertFalse(called["trial_run"])
            self.assertIn("疑似上传顺序弄反", str(context.exception))
            self.assertFalse((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertFalse((workspace.output_dir / "delivery_pack.zip").exists())
            metadata = json.loads(workspace.metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(metadata["status"], "precheck_failed")
            self.assertEqual(metadata["precheck_status"], "failed")
            self.assertEqual(metadata["thesis_role_guess"], "reference_format")
            self.assertEqual(metadata["reference_role_guess"], "thesis")
            self.assertTrue(metadata["sources_deleted"])
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_swapped_failure_page_shows_chinese_guidance(self) -> None:
        page = local_web.render_failure_page(
            "order_swapped",
            {
                "status": "precheck_failed",
                "error_message_safe": "疑似上传顺序弄反：第一个文件更像参考格式，第二个文件更像论文。",
            },
        )

        self.assertIn("预检失败", page)
        self.assertIn("疑似上传顺序弄反", page)
        self.assertIn("返回重新上传", page)

    def test_metadata_does_not_store_docx_text_after_precheck_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.docx"
            reference = tmp / "格式要求.docx"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name="格式要求.docx",
                thesis_bytes=reference.read_bytes(),
                reference_original_name="论文.docx",
                reference_bytes=thesis.read_bytes(),
                order_id="order_privacy",
            )

            with self.assertRaises(local_web.RolePrecheckError):
                local_web.precheck_workspace_roles(workspace, cleanup_sources=True)

            metadata_text = workspace.metadata_path.read_text(encoding="utf-8")
            self.assertNotIn("这是第一章中的正文自然段", metadata_text)
            self.assertNotIn("正文采用小四宋体", metadata_text)
            self.assertIn('"precheck_status": "failed"', metadata_text)

    def test_correct_order_passes_precheck_and_uppercase_docx_remains_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.DOCX"
            reference = tmp / "格式要求.DOCX"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name="论文.DOCX",
                thesis_bytes=thesis.read_bytes(),
                reference_original_name="格式要求.DOCX",
                reference_bytes=reference.read_bytes(),
                order_id="order_ok",
            )

            result = local_web.precheck_workspace_roles(workspace)

            self.assertEqual(result["precheck_status"], "passed")
            self.assertEqual(result["thesis_role_guess"], "thesis")
            self.assertEqual(result["reference_role_guess"], "reference_format")


def _create_thesis_sample(path: Path) -> None:
    paragraphs = [
        "学位论文原创性声明",
        "摘要",
        "本文围绕校园空间与学生健康之间的关系展开研究，构建指标体系并开展实证分析。",
        "关键词：校园空间；健康促进；实证分析",
        "Abstract",
        "This thesis studies campus green space and student health with empirical evidence.",
        "目录",
        ('<w:pStyle w:val="Heading1"/>', "第一章 绪论"),
        ('<w:pStyle w:val="Heading2"/>', "1.1 研究背景及意义"),
        "这是第一章中的正文自然段，包含较长的中文描述，用于模拟真实论文正文，并引用已有研究[1]作为依据。",
        "本文的技术路线如图1-1所示，变量说明见表1-1。",
        "图1-1 技术路线图",
        "表1-1 变量说明",
        ('<w:pStyle w:val="Heading1"/>', "参考文献"),
        "[1] 张三. 校园空间研究[J]. 城市规划, 2024.",
    ]
    create_docx_from_paragraphs(path, paragraphs, table_count=1)


if __name__ == "__main__":
    unittest.main()
