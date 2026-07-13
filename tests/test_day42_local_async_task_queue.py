from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import create_docx_from_paragraphs, create_reference_format_docx
from thesis_doctor import local_web


class Day42LocalAsyncTaskQueueTests(unittest.TestCase):
    def test_mock_paid_enqueues_task_without_running_trial_run_synchronously(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            queue = local_web.LocalTaskQueue(auto_start=False)

            metadata = local_web.mock_pay_and_run_workspace(
                workspace,
                task_queue=queue,
                runner=_fake_success_runner(calls),
            )

            self.assertEqual(calls["count"], 0)
            self.assertEqual(metadata["payment_status"], "mock_paid")
            self.assertEqual(metadata["order_status"], "processing")
            self.assertEqual(local_web.get_task_status(workspace.order_id), "queued")
            self.assertFalse((workspace.output_dir / "compare_report" / "report.html").exists())

    def test_status_payload_is_json_safe_and_contains_processing_fields(self) -> None:
        with _workspace(body_marker="这段论文正文不能进入状态接口") as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))

            payload = local_web.build_order_status_payload(workspace.order_dir)
            payload_text = json.dumps(payload, ensure_ascii=False)

            self.assertEqual(payload["order_id"], workspace.order_id)
            self.assertEqual(payload["order_status"], "processing")
            self.assertEqual(payload["payment_status"], "mock_paid")
            self.assertEqual(payload["task_status"], "queued")
            self.assertIn("delivery_pack_exists", payload)
            self.assertNotIn("这段论文正文不能进入状态接口", payload_text)
            self.assertNotIn(str(workspace.order_dir.resolve()), payload_text)

    def test_processing_page_contains_polling_status_logic(self) -> None:
        page = local_web.render_result_page(
            "order_20260630_120000_aaaaaaaa",
            {"order_id": "order_20260630_120000_aaaaaaaa", "order_status": "processing", "payment_status": "mock_paid"},
        )

        self.assertIn("/runs/order_20260630_120000_aaaaaaaa/status", page)
        self.assertIn("setInterval", page)
        self.assertIn("你也可以稍后从历史检查记录重新进入本订单", page)
        self.assertNotIn("/runs/order_20260630_120000_aaaaaaaa/delivery_pack.zip", page)

    def test_background_task_success_marks_succeeded_creates_outputs_and_deletes_input(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner(calls))

            queue.run_next()
            metadata = local_web.read_metadata(workspace.order_dir)

            self.assertEqual(calls["count"], 1)
            self.assertEqual(metadata["order_status"], "succeeded")
            self.assertTrue((workspace.output_dir / "compare_report" / "report.html").exists())
            self.assertTrue((workspace.output_dir / "delivery_pack.zip").exists())
            self.assertEqual(metadata["delivery_pack_docx_count"], 0)
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])

    def test_background_task_failure_marks_failed_and_hides_downloads(self) -> None:
        with _workspace(body_marker="这段论文正文不能进入日志") as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_failure_runner)

            queue.run_next()
            metadata = local_web.read_metadata(workspace.order_dir)
            page = local_web.render_result_page(workspace.order_id, metadata)
            log_text = (workspace.log_dir / "run.log").read_text(encoding="utf-8")

            self.assertEqual(metadata["order_status"], "failed")
            self.assertNotIn("/report.html", page)
            self.assertNotIn("/delivery_pack.zip", page)
            self.assertEqual(list(workspace.input_dir.glob("*.docx")), [])
            self.assertNotIn("这段论文正文不能进入日志", log_text)

    def test_repeated_mock_payment_does_not_enqueue_two_tasks(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            runner = _fake_success_runner({"count": 0})

            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=runner)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=runner)

            self.assertEqual(queue.pending_count(), 1)

    def test_succeeded_order_does_not_run_again(self) -> None:
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            calls = {"count": 0}
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner(calls))
            queue.run_next()

            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner(calls))

            self.assertEqual(calls["count"], 1)
            self.assertEqual(queue.pending_count(), 0)

    def test_private_inputs_is_not_touched_by_async_helpers(self) -> None:
        before = _private_inputs_snapshot()
        with _workspace() as workspace:
            local_web.precheck_order_for_payment(workspace)
            queue = local_web.LocalTaskQueue(auto_start=False)
            local_web.mock_pay_and_run_workspace(workspace, task_queue=queue, runner=_fake_success_runner({"count": 0}))
            queue.run_next()
        after = _private_inputs_snapshot()

        self.assertEqual(before, after)


class _WorkspaceContext:
    def __init__(self, *, body_marker: str = "正文自然段") -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.body_marker = body_marker
        self.workspace: local_web.LocalRunWorkspace | None = None

    def __enter__(self) -> local_web.LocalRunWorkspace:
        tmp = Path(self.temp_dir.name)
        thesis = tmp / "论文.docx"
        reference = tmp / "参考格式.docx"
        _create_thesis_sample(thesis, self.body_marker)
        create_reference_format_docx(reference)
        self.workspace = local_web.create_order_workspace(
            base_dir=tmp / "runs",
            thesis_original_name=thesis.name,
            thesis_bytes=thesis.read_bytes(),
            reference_original_name=reference.name,
            reference_bytes=reference.read_bytes(),
            order_id="order_20260630_120000_aaaaaaaa",
        )
        return self.workspace

    def __exit__(self, *_exc: object) -> None:
        self.temp_dir.cleanup()


def _workspace(*, body_marker: str = "正文自然段") -> _WorkspaceContext:
    return _WorkspaceContext(body_marker=body_marker)


def _fake_success_runner(calls: dict[str, int]):
    def fake_run_trial_run(**kwargs):
        calls["count"] += 1
        out_dir: Path = kwargs["out_dir"]
        (out_dir / "compare_report").mkdir(parents=True, exist_ok=True)
        (out_dir / "selfcheck").mkdir(parents=True, exist_ok=True)
        (out_dir / "compare_report" / "report.html").write_text("<html>报告</html>", encoding="utf-8")
        (out_dir / "compare_report" / "issues.xlsx").write_bytes(b"xlsx")
        (out_dir / "selfcheck" / "selfcheck_report.md").write_text("ok", encoding="utf-8")
        with zipfile.ZipFile(out_dir / "delivery_pack.zip", "w") as archive:
            archive.writestr("report.html", "<html>报告</html>")
            archive.writestr("issues.xlsx", b"xlsx")
        return {"ready_for_trial_delivery": True}

    return fake_run_trial_run


def _fake_failure_runner(**_kwargs):
    raise ValueError("fake processing failure")


def _create_thesis_sample(path: Path, body_marker: str) -> None:
    create_docx_from_paragraphs(
        path,
        [
            "摘要",
            "本文围绕本地异步任务流程展开测试，包含足够长的中文摘要段落，用于模拟真实论文结构。",
            "关键词：本地上传；任务队列；模拟支付",
            "Abstract",
            "This thesis-like sample is used for local async task tests.",
            ('<w:pStyle w:val="Heading1"/>', "第一章 绪论"),
            ('<w:pStyle w:val="Heading2"/>', "1.1 研究背景"),
            f"这是第一章中的{body_marker}，包含较长的中文描述，用于模拟真实论文正文，并引用已有研究[1]作为依据。",
            "本文技术路线如图1-1所示，变量说明见表1-1。",
            "参考文献",
            "[1] 张三. 本地异步任务流程研究[J]. 测试学报, 2026.",
        ],
    )


def _private_inputs_snapshot() -> list[str]:
    path = Path("private_inputs")
    if not path.exists():
        return []
    return sorted(str(item.relative_to(path)) for item in path.rglob("*"))


if __name__ == "__main__":
    unittest.main()
