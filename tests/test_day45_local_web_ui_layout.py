from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from thesis_doctor import local_web


BODY_MARKER = "DAY45_BODY_MARKER_SHOULD_NOT_APPEAR_IN_LOCAL_WEB_UI"


class Day45LocalWebUILayoutTests(unittest.TestCase):
    def test_orders_page_uses_cards_chinese_statuses_and_safe_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260701_090000_day45001", status="pending_payment")
            _make_order(base_dir, "order_20260701_091000_day45002", status="processing", task_status="queued")
            _make_order(base_dir, "order_20260701_092000_day45003", status="succeeded", with_output=True)
            _make_order(
                base_dir,
                "order_20260701_093000_day45004",
                status="precheck_failed",
                error_message_safe="上传文件角色不匹配",
                body_text=BODY_MARKER,
            )

            page = local_web.render_orders_page(base_dir)

            self.assertIn('class="order-card', page)
            self.assertIn("等待支付", page)
            self.assertIn("处理中", page)
            self.assertIn("检查成功", page)
            self.assertIn("预检失败", page)
            self.assertIn("查看技术状态", page)
            self.assertIn("task_status", page)
            self.assertIn("查看详情", page)
            self.assertIn("删除本地结果", page)
            self.assertNotIn(BODY_MARKER, page)
            self.assertNotIn(str(base_dir.resolve()), page)

    def test_orders_page_download_entries_depend_on_success_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260701_100000_day45005", status="succeeded", with_output=True)
            _make_order(base_dir, "order_20260701_101000_day45006", status="precheck_failed")

            page = local_web.render_orders_page(base_dir)

            self.assertIn("/runs/order_20260701_100000_day45005/report.html", page)
            self.assertIn("/runs/order_20260701_100000_day45005/delivery_pack.zip", page)
            self.assertNotIn("/runs/order_20260701_101000_day45006/delivery_pack.zip", page)

    def test_queue_page_renders_with_card_layout_and_status_json_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260701_110000_day45007", status="processing", task_status="queued")
            queue = local_web.LocalTaskQueue(auto_start=False)

            page = local_web.render_queue_page(base_dir, task_queue=queue)
            payload = local_web.build_queue_status_payload(base_dir, task_queue=queue)

            self.assertIn("本地任务队列状态", page)
            self.assertIn('class="metric-card', page)
            self.assertIn("查看历史订单", page)
            self.assertNotIn("清空全部", page)
            self.assertIn("worker_alive", payload)
            self.assertIn("queue_size", payload)
            self.assertIn("active_order_id", payload)

    def test_processing_detail_page_keeps_polling_and_hides_downloads(self) -> None:
        order_id = "order_20260701_120000_day45008"

        page = local_web.render_result_page(
            order_id,
            {"order_id": order_id, "order_status": "processing", "payment_status": "mock_paid"},
        )

        self.assertIn(f"/runs/{order_id}/status", page)
        self.assertIn("setInterval", page)
        self.assertNotIn(f"/runs/{order_id}/delivery_pack.zip", page)

    def test_private_inputs_is_not_modified_by_layout_rendering(self) -> None:
        before = _private_inputs_snapshot()
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260701_130000_day45009", status="succeeded", with_output=True)
            _ = local_web.render_orders_page(base_dir)
            _ = local_web.render_queue_page(base_dir, task_queue=local_web.LocalTaskQueue(auto_start=False))
        after = _private_inputs_snapshot()

        self.assertEqual(before, after)


def _make_order(
    base_dir: Path,
    order_id: str,
    *,
    status: str,
    payment_status: str | None = None,
    task_status: str | None = None,
    thesis_name: str = "论文文件名很长很长用于测试页面省略号.docx",
    reference_name: str = "参考格式文件名很长很长用于测试页面省略号.docx",
    error_message_safe: str | None = None,
    body_text: str | None = None,
    with_output: bool = False,
) -> Path:
    order_dir = base_dir / order_id
    (order_dir / "input").mkdir(parents=True, exist_ok=True)
    (order_dir / "output").mkdir(parents=True, exist_ok=True)
    if with_output:
        report_dir = order_dir / "output" / "compare_report"
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.html").write_text("<html>report</html>", encoding="utf-8")
        (report_dir / "issues.xlsx").write_bytes(b"xlsx")
        with zipfile.ZipFile(order_dir / "output" / "delivery_pack.zip", "w") as archive:
            archive.writestr("report.html", "<html>report</html>")
            archive.writestr("issues.xlsx", b"xlsx")

    created = datetime.now()
    metadata = {
        "order_id": order_id,
        "status": status,
        "order_status": status,
        "payment_status": payment_status or ("mock_paid" if status in {"processing", "succeeded", "failed"} else "unpaid"),
        "task_status": task_status or ("succeeded" if status == "succeeded" else "failed" if status in {"failed", "precheck_failed"} else status),
        "created_at": created.strftime(local_web.TIMESTAMP_FORMAT),
        "updated_at": created.strftime(local_web.TIMESTAMP_FORMAT),
        "expires_at": (created + timedelta(hours=24)).strftime(local_web.TIMESTAMP_FORMAT),
        "report_expires_at": (created + timedelta(days=7)).strftime(local_web.TIMESTAMP_FORMAT),
        "thesis": {"original_name": thesis_name},
        "reference_format": {"original_name": reference_name},
        "input_docx_deleted": status in {"succeeded", "failed", "precheck_failed"},
        "sources_deleted": status in {"succeeded", "failed", "precheck_failed"},
        "delivery_pack_docx_count": 0 if with_output else None,
        "error_message_safe": error_message_safe,
        "body_text_for_test": body_text,
    }
    (order_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return order_dir


def _private_inputs_snapshot() -> list[str]:
    path = Path("private_inputs")
    if not path.exists():
        return []
    return sorted(str(item.relative_to(path)) for item in path.rglob("*"))


if __name__ == "__main__":
    unittest.main()
