from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs, create_reference_format_docx
from thesis_doctor import local_web


BODY_MARKER = "DAY43_BODY_MARKER_SHOULD_NOT_APPEAR_IN_STATUS_OR_EVENTS"


class Day43QueueObservabilityTests(unittest.TestCase):
    def test_queue_status_payload_contains_snapshot_and_safe_counts(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0001", body_marker=BODY_MARKER) as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))

            payload = local_web.build_queue_status_payload(workspace.order_dir.parent, task_queue=queue)
            payload_text = json.dumps(payload, ensure_ascii=False)

            self.assertIn("worker_alive", payload)
            self.assertIn("queue_size", payload)
            self.assertIn("active_order_id", payload)
            self.assertIn("completed_task_count", payload)
            self.assertIn("failed_task_count", payload)
            self.assertEqual(payload["queue_size"], 1)
            self.assertEqual(payload["orders_processing_count"], 1)
            self.assertNotIn(BODY_MARKER, payload_text)
            self.assertNotIn(str(workspace.order_dir.resolve()), payload_text)

    def test_queue_page_renders_without_dangerous_clear_all_action(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0002") as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))

            page = local_web.render_queue_page(workspace.order_dir.parent, task_queue=queue)

            self.assertIn("本地任务队列状态", page)
            self.assertIn("查看历史订单", page)
            self.assertIn("清理过期订单", page)
            self.assertNotIn("清空全部", page)

    def test_history_page_shows_task_status_and_processing_note(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0003") as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))

            page = local_web.render_orders_page(workspace.order_dir.parent)

            self.assertIn("task_status", page)
            self.assertIn("queued", page)
            self.assertIn("正在后台生成报告", page)

    def test_failed_detail_page_shows_safe_reason_deleted_prompt_and_no_retry(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0004", body_marker=BODY_MARKER) as workspace:
            local_web.update_metadata(
                workspace.order_dir,
                status="failed",
                order_status="failed",
                payment_status="refund_eligible",
                task_status="failed",
                error_message_safe="fake safe failure summary",
                input_docx_deleted=True,
                sources_deleted=True,
            )

            page = local_web.render_result_page(workspace.order_id, local_web.read_metadata(workspace.order_dir))

            self.assertIn("检查失败", page)
            self.assertIn("fake safe failure summary", page)
            self.assertIn("请重新上传文件后重新生成报告", page)
            self.assertIn("删除本地结果", page)
            self.assertNotIn("重新入队", page)
            self.assertNotIn("重试", page)
            self.assertNotIn(BODY_MARKER, page)

    def test_duplicate_mock_payment_writes_safe_task_event(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0005", body_marker=BODY_MARKER) as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            runner = _fake_success_runner({"count": 0})

            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=runner)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=runner)

            event_log = workspace.order_dir.parent / "_task_events" / "task_events.jsonl"
            events_text = event_log.read_text(encoding="utf-8")
            self.assertIn("task_duplicate_ignored", events_text)
            self.assertNotIn(BODY_MARKER, events_text)
            self.assertEqual(queue.pending_count(), 1)

    def test_stale_processing_is_marked_failed_stale_when_not_active_or_queued(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0006") as workspace:
            old_time = datetime.now() - timedelta(minutes=31)
            local_web.update_metadata(
                workspace.order_dir,
                status="processing",
                order_status="processing",
                payment_status="mock_paid",
                task_status="processing",
            )
            metadata = local_web.read_metadata(workspace.order_dir)
            metadata["updated_at"] = local_web.timestamp_text(old_time)
            workspace.metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            queue = local_web.LocalTaskQueue(auto_start=False)

            metadata = local_web._maybe_mark_stale_processing(workspace.order_dir, task_queue=queue)
            page = local_web.render_result_page(workspace.order_id, metadata)
            event_log = workspace.order_dir.parent / "_task_events" / "task_events.jsonl"

            self.assertEqual(metadata["order_status"], "failed_stale")
            self.assertIn("该订单处理状态可能已中断，请删除后重新上传", page)
            self.assertIn("task_stale_detected", event_log.read_text(encoding="utf-8"))

    def test_run_status_payload_does_not_return_absolute_path_or_body_text(self) -> None:
        with _workspace(order_id="order_20260630_130000_43aa0007", body_marker=BODY_MARKER) as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))

            payload = local_web.build_order_status_payload(workspace.order_dir, task_queue=queue)
            payload_text = json.dumps(payload, ensure_ascii=False)

            self.assertNotIn(str(workspace.order_dir.resolve()), payload_text)
            self.assertNotIn(BODY_MARKER, payload_text)

    def test_private_inputs_is_not_modified_by_queue_observability(self) -> None:
        before = _private_inputs_snapshot()
        with _workspace(order_id="order_20260630_130000_43aa0008") as workspace:
            queue = local_web.LocalTaskQueue(auto_start=False)
            _ = local_web.build_queue_status_payload(workspace.order_dir.parent, task_queue=queue)
            _ = local_web.render_queue_page(workspace.order_dir.parent, task_queue=queue)
            _ = local_web.render_orders_page(workspace.order_dir.parent)
        after = _private_inputs_snapshot()

        self.assertEqual(before, after)


class _WorkspaceContext:
    def __init__(self, *, order_id: str, body_marker: str = "day43 body") -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.order_id = order_id
        self.body_marker = body_marker
        self.workspace: local_web.LocalRunWorkspace | None = None

    def __enter__(self) -> local_web.LocalRunWorkspace:
        tmp = Path(self.temp_dir.name)
        thesis = tmp / "thesis.docx"
        reference = tmp / "reference.docx"
        _create_thesis_sample(thesis, self.body_marker)
        create_reference_format_docx(reference)
        self.workspace = local_web.create_order_workspace(
            base_dir=tmp / "runs",
            thesis_original_name=thesis.name,
            thesis_bytes=thesis.read_bytes(),
            reference_original_name=reference.name,
            reference_bytes=reference.read_bytes(),
            order_id=self.order_id,
        )
        return self.workspace

    def __exit__(self, *_exc: object) -> None:
        self.temp_dir.cleanup()


def _workspace(*, order_id: str, body_marker: str = "day43 body") -> _WorkspaceContext:
    return _WorkspaceContext(order_id=order_id, body_marker=body_marker)


def _fake_success_runner(calls: dict[str, int]):
    def fake_run_trial_run(**kwargs):
        calls["count"] += 1
        out_dir: Path = kwargs["out_dir"]
        (out_dir / "compare_report").mkdir(parents=True, exist_ok=True)
        (out_dir / "selfcheck").mkdir(parents=True, exist_ok=True)
        (out_dir / "compare_report" / "report.html").write_text("<html>report</html>", encoding="utf-8")
        (out_dir / "compare_report" / "issues.xlsx").write_bytes(b"xlsx")
        (out_dir / "selfcheck" / "selfcheck_report.md").write_text("ok", encoding="utf-8")
        with zipfile.ZipFile(out_dir / "delivery_pack.zip", "w") as archive:
            archive.writestr("report.html", "<html>report</html>")
            archive.writestr("issues.xlsx", b"xlsx")
        return {"ready_for_trial_delivery": True}

    return fake_run_trial_run


def _create_thesis_sample(path: Path, body_marker: str) -> None:
    create_docx_from_paragraphs(
        path,
        [
            "摘要",
            "本文用于本地队列可观测性测试，包含足够长的中文摘要段落。",
            "关键词：本地队列；失败恢复；状态接口",
            "Abstract",
            "This thesis-like sample is used for local queue observability tests.",
            ('<w:pStyle w:val="Heading1"/>', "第一章 绪论"),
            ('<w:pStyle w:val="Heading2"/>', "1.1 研究背景"),
            f"这是正文段落 {body_marker}，用于确认状态接口和事件日志不会保存论文正文。",
            "参考文献",
            "[1] 张三. 本地队列测试[J]. 测试学报, 2026.",
        ],
    )


def _private_inputs_snapshot() -> list[str]:
    path = Path("private_inputs")
    if not path.exists():
        return []
    return sorted(str(item.relative_to(path)) for item in path.rglob("*"))


if __name__ == "__main__":
    unittest.main()
