from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs, create_reference_format_docx
from thesis_doctor import local_web


class Day40LocalOrderMockPaymentTests(unittest.TestCase):
    def test_precheck_passed_stops_at_pending_payment_without_outputs(self) -> None:
        with _workspace() as workspace:
            metadata = local_web.precheck_order_for_payment(workspace)

            self.assertEqual(metadata["status"], "pending_payment")
            self.assertEqual(metadata["order_status"], "pending_payment")
            self.assertEqual(metadata["payment_status"], "unpaid")
            self.assertFalse((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertFalse((workspace.output_dir / "delivery_pack.zip").exists())
            self.assertTrue(workspace.thesis_path.exists())
            self.assertTrue(workspace.reference_format_path.exists())

    def test_pending_payment_page_has_mock_payment_button_and_no_downloads(self) -> None:
        metadata = {
            "status": "pending_payment",
            "order_status": "pending_payment",
            "payment_status": "unpaid",
            "price_cny": 19.9,
            "thesis": {"original_name": "论文 原始文件名.docx"},
            "reference_format": {"original_name": "参考格式 原始文件名.docx"},
            "precheck_status": "passed",
        }

        page = local_web.render_result_page("order_pending", metadata)

        self.assertIn("/runs/order_pending/mock-pay", page)
        self.assertIn("19.9", page)
        self.assertNotIn("/runs/order_pending/report.html", page)
        self.assertNotIn("/runs/order_pending/delivery_pack.zip", page)

    def test_mock_payment_triggers_trial_run_and_success_outputs(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            task_queue = local_web.LocalTaskQueue(auto_start=False)

            with _patched_trial_runner(calls):
                metadata = local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)

            self.assertEqual(calls["count"], 0)
            self.assertEqual(metadata["status"], "processing")
            self.assertEqual(metadata["order_status"], "processing")
            self.assertEqual(metadata["payment_status"], "mock_paid")
            self.assertEqual(task_queue.pending_count(), 1)

            with _patched_trial_runner(calls):
                task_queue.run_next()
            metadata = local_web.read_metadata(workspace.order_dir)

            self.assertEqual(calls["count"], 1)
            self.assertEqual(metadata["status"], "succeeded")
            self.assertEqual(metadata["order_status"], "succeeded")
            self.assertEqual(metadata["payment_status"], "mock_paid")
            self.assertTrue(metadata["paid_at"])
            self.assertEqual(metadata["docx_in_delivery_pack_count"], 0)
            self.assertTrue((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertTrue((workspace.output_dir / "delivery_pack.zip").exists())
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_repeated_mock_payment_does_not_start_second_trial_run(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            task_queue = local_web.LocalTaskQueue(auto_start=False)

            with _patched_trial_runner(calls):
                first = local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)
                second = local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)

            self.assertEqual(first["status"], "processing")
            self.assertEqual(second["status"], "processing")
            self.assertEqual(task_queue.pending_count(), 1)
            with _patched_trial_runner(calls):
                task_queue.run_next()
            self.assertEqual(calls["count"], 1)

    def test_precheck_failed_blocks_payment_and_outputs_and_deletes_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            thesis = tmp / "论文.docx"
            reference = tmp / "参考格式.docx"
            _create_thesis_sample(thesis)
            create_reference_format_docx(reference)
            workspace = local_web.create_order_workspace(
                base_dir=tmp / "runs",
                thesis_original_name="参考格式.docx",
                thesis_bytes=reference.read_bytes(),
                reference_original_name="论文.docx",
                reference_bytes=thesis.read_bytes(),
                order_id="order_swapped_day40",
            )

            with self.assertRaises(local_web.RolePrecheckError):
                local_web.precheck_order_for_payment(workspace)

            metadata = local_web.read_metadata(workspace.order_dir)
            page = local_web.render_result_page(workspace.order_id, metadata)
            self.assertEqual(metadata["status"], "precheck_failed")
            self.assertEqual(metadata["order_status"], "precheck_failed")
            self.assertEqual(metadata["payment_status"], "not_required")
            self.assertNotIn("/mock-pay", page)
            self.assertFalse((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertFalse((workspace.output_dir / "delivery_pack.zip").exists())
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_mock_payment_only_allowed_from_pending_payment(self) -> None:
        with _workspace() as workspace:
            with self.assertRaises(local_web.UploadValidationError):
                local_web.mock_pay_and_run_workspace(workspace)

    def test_processing_page_has_no_download_links(self) -> None:
        page = local_web.render_result_page(
            "order_processing",
            {"status": "processing", "order_status": "processing", "payment_status": "mock_paid"},
        )

        self.assertIn("processing", page)
        self.assertNotIn("/runs/order_processing/report.html", page)
        self.assertNotIn("/runs/order_processing/delivery_pack.zip", page)

    def test_failed_mock_paid_order_hides_downloads_and_marks_refund_eligible(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            task_queue = local_web.LocalTaskQueue(auto_start=False)

            original = local_web.run_trial_run

            def failing_runner(**_kwargs):
                raise ValueError("fake processing failure")

            local_web.run_trial_run = failing_runner
            try:
                local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)
                task_queue.run_next()
            finally:
                local_web.run_trial_run = original

            metadata = local_web.read_metadata(workspace.order_dir)
            page = local_web.render_result_page(workspace.order_id, metadata)
            self.assertEqual(metadata["status"], "failed")
            self.assertEqual(metadata["order_status"], "failed")
            self.assertEqual(metadata["payment_status"], "refund_eligible")
            self.assertNotIn("/report.html", page)
            self.assertNotIn("/delivery_pack.zip", page)
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_payment_events_file_records_mock_payment_without_body_text(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            task_queue = local_web.LocalTaskQueue(auto_start=False)
            with _patched_trial_runner(calls):
                local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)
                task_queue.run_next()

            events_text = (workspace.order_dir / "payment_events.json").read_text(encoding="utf-8")
            self.assertIn("mock_paid", events_text)
            self.assertNotIn("正文自然段", events_text)
            self.assertNotIn("格式要求", events_text)

    def test_metadata_keeps_order_payment_status_and_no_body_text(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            metadata_text = workspace.metadata_path.read_text(encoding="utf-8")

            self.assertIn('"order_status": "pending_payment"', metadata_text)
            self.assertIn('"payment_status": "unpaid"', metadata_text)
            self.assertNotIn("正文自然段", metadata_text)
            self.assertNotIn("格式要求", metadata_text)

    def test_success_page_is_the_only_page_with_download_links(self) -> None:
        metadata = {
            "status": "succeeded",
            "order_status": "succeeded",
            "payment_status": "mock_paid",
            "docx_in_delivery_pack_count": 0,
            "sources_deleted": True,
        }

        page = local_web.render_result_page("order_success", metadata)

        self.assertIn("/runs/order_success/report.html", page)
        self.assertIn("/runs/order_success/issues.xlsx", page)
        self.assertIn("/runs/order_success/delivery_pack.zip", page)
        self.assertIn("/runs/order_success/selfcheck_report.md", page)

    def test_workspace_from_order_dir_reconstructs_paths(self) -> None:
        with _workspace() as workspace:
            loaded = local_web.workspace_from_order_dir(workspace.order_dir)

            self.assertEqual(loaded.order_id, workspace.order_id)
            self.assertEqual(loaded.thesis_path, workspace.thesis_path)
            self.assertEqual(loaded.reference_format_path, workspace.reference_format_path)

    def test_private_inputs_is_not_touched_by_local_order_helpers(self) -> None:
        before = _private_inputs_snapshot()
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            task_queue = local_web.LocalTaskQueue(auto_start=False)
            with _patched_trial_runner(calls):
                local_web.mock_pay_and_run_workspace(workspace, task_queue=task_queue)
                task_queue.run_next()
        after = _private_inputs_snapshot()

        self.assertEqual(before, after)


class _WorkspaceContext:
    def __init__(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace: local_web.LocalRunWorkspace | None = None

    def __enter__(self) -> local_web.LocalRunWorkspace:
        tmp = Path(self.temp_dir.name)
        thesis = tmp / "论文 原始文件名.DOCX"
        reference = tmp / "参考格式 原始文件名.docx"
        _create_thesis_sample(thesis)
        create_reference_format_docx(reference)
        self.workspace = local_web.create_order_workspace(
            base_dir=tmp / "runs",
            thesis_original_name=thesis.name,
            thesis_bytes=thesis.read_bytes(),
            reference_original_name=reference.name,
            reference_bytes=reference.read_bytes(),
            order_id="order_day40_ok",
        )
        return self.workspace

    def __exit__(self, *_exc: object) -> None:
        self.temp_dir.cleanup()


class _PatchedTrialRunner:
    def __init__(self, calls: dict[str, int]) -> None:
        self.calls = calls
        self.original = local_web.run_trial_run

    def __enter__(self) -> None:
        def fake_run_trial_run(**kwargs):
            self.calls["count"] += 1
            out_dir: Path = kwargs["out_dir"]
            (out_dir / "compare_report").mkdir(parents=True, exist_ok=True)
            (out_dir / "selfcheck").mkdir(parents=True, exist_ok=True)
            (out_dir / "compare_report" / "report.html").write_text("<html></html>", encoding="utf-8")
            (out_dir / "compare_report" / "issues.xlsx").write_bytes(b"xlsx")
            (out_dir / "selfcheck" / "selfcheck_report.md").write_text("ok", encoding="utf-8")
            with zipfile.ZipFile(out_dir / "delivery_pack.zip", "w") as archive:
                archive.writestr("report.html", "<html></html>")
                archive.writestr("issues.xlsx", b"xlsx")
            return {"ready_for_trial_delivery": True}

        local_web.run_trial_run = fake_run_trial_run

    def __exit__(self, *_exc: object) -> None:
        local_web.run_trial_run = self.original


def _workspace() -> _WorkspaceContext:
    return _WorkspaceContext()


def _patched_trial_runner(calls: dict[str, int]) -> _PatchedTrialRunner:
    return _PatchedTrialRunner(calls)


def _create_thesis_sample(path: Path) -> None:
    create_docx_from_paragraphs(
        path,
        [
            "摘要",
            "本文围绕本地网页上传流程展开测试，包含足够长的中文摘要段落，用于模拟真实论文结构。",
            "关键词：本地上传；订单状态；模拟支付",
            "Abstract",
            "This thesis-like sample is used for local web order tests.",
            ('<w:pStyle w:val="Heading1"/>', "第一章 绪论"),
            ('<w:pStyle w:val="Heading2"/>', "1.1 研究背景"),
            "这是第一章中的正文自然段，包含较长的中文描述，用于模拟真实论文正文，并引用已有研究[1]作为依据，避免角色预检误判。",
            "本文技术路线如图1-1所示，变量说明见表1-1。",
            "参考文献",
            "[1] 张三. 本地上传流程研究[J]. 测试学报, 2026.",
        ],
    )


def _private_inputs_snapshot() -> list[str]:
    path = Path("private_inputs")
    if not path.exists():
        return []
    return sorted(str(item.relative_to(path)) for item in path.rglob("*"))


if __name__ == "__main__":
    unittest.main()
