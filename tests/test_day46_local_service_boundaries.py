from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from thesis_doctor import local_cleanup, local_order_store, local_payment, local_task_queue, local_web, local_web_views


BODY_MARKER = "DAY46_BODY_MARKER_SHOULD_NOT_APPEAR_IN_SERVICE_LOGS_OR_VIEWS"


class Day46LocalServiceBoundariesTests(unittest.TestCase):
    def test_order_store_normalizes_old_metadata_and_rejects_traversal_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(base_dir, "order_20260701_140000_abcdef12", old_metadata=True)

            metadata = local_order_store.normalize_order_metadata(order_dir)

            self.assertEqual(metadata["order_id"], "order_20260701_140000_abcdef12")
            self.assertEqual(metadata["order_status"], "succeeded")
            self.assertEqual(metadata["payment_status"], "unknown")
            self.assertTrue(metadata["input_docx_deleted"])
            self.assertIn("report_html_exists", metadata)
            with self.assertRaises(ValueError):
                local_order_store.validate_order_id("../private_inputs")

    def test_cleanup_deletes_only_valid_local_order_and_writes_safe_log(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            base_dir = root / "local_runs"
            private_inputs = root / "private_inputs"
            private_inputs.mkdir()
            sentinel = private_inputs / "private.docx"
            sentinel.write_bytes(b"private")
            _make_order(
                base_dir,
                "order_20260701_141000_abcdef13",
                with_input=True,
                with_output=True,
                body_text=BODY_MARKER,
            )

            result = local_cleanup.delete_local_order(
                base_dir,
                "order_20260701_141000_abcdef13",
                reason="day46_test",
            )
            log_text = (base_dir / "_deletion_logs" / "deletion_log.jsonl").read_text(encoding="utf-8")

            self.assertEqual(result["deleted_order_count"], 1)
            self.assertTrue(sentinel.exists())
            self.assertIn("day46_test", log_text)
            self.assertNotIn(BODY_MARKER, log_text)
            with self.assertRaises(ValueError):
                local_cleanup.delete_local_order(base_dir, "../private_inputs")

    def test_payment_records_mock_event_once_for_already_paid_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(
                base_dir,
                "order_20260701_142000_abcdef14",
                status="pending_payment",
                payment_status="unpaid",
                task_status="pending_payment",
            )

            first = local_payment.record_mock_payment(order_dir, price_cny=19.9, event_id="evt_day46")
            second = local_payment.record_mock_payment(order_dir, price_cny=19.9, event_id="evt_day46_duplicate")
            events = json.loads((order_dir / "payment_events.json").read_text(encoding="utf-8"))

            self.assertTrue(first["event_written"])
            self.assertFalse(second["event_written"])
            self.assertEqual(len(events), 1)
            self.assertEqual(local_order_store.read_metadata(order_dir)["payment_status"], "mock_paid")

    def test_task_event_helpers_are_safe_and_queue_alias_dedupes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            workspace = local_web.create_order_workspace(
                base_dir=base_dir,
                thesis_original_name="thesis.docx",
                thesis_bytes=b"not-a-real-docx",
                reference_original_name="reference.docx",
                reference_bytes=b"not-a-real-docx",
                order_id="order_20260701_143000_abcdef15",
            )
            queue = local_task_queue.LocalTaskQueue(auto_start=False)

            queued_first = queue.enqueue(workspace, runner=lambda **_kwargs: {})
            queued_second = queue.enqueue(workspace, runner=lambda **_kwargs: {})
            snapshot_text = json.dumps(queue.get_snapshot(), ensure_ascii=False)
            event_log = (base_dir / "_task_events" / "task_events.jsonl").read_text(encoding="utf-8")

            self.assertTrue(queued_first)
            self.assertFalse(queued_second)
            self.assertEqual(queue.pending_count(), 1)
            self.assertNotIn(BODY_MARKER, snapshot_text)
            self.assertIn("task_duplicate_ignored", event_log)

            local_task_queue.append_task_event(
                base_dir,
                order_id=workspace.order_id,
                event_type="safe_message_test",
                order_status="processing",
                task_status="queued",
                message_summary=f"{BODY_MARKER} C:\\secret\\thesis.docx",
            )
            event_log = (base_dir / "_task_events" / "task_events.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("C:\\secret\\thesis.docx", event_log)

    def test_views_render_orders_without_absolute_paths_or_body_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260701_144000_abcdef16", body_text=BODY_MARKER, with_output=True)

            page = local_web_views.render_orders_page(base_dir)

            self.assertIn('class="order-card', page)
            self.assertNotIn(str(base_dir.resolve()), page)
            self.assertNotIn(BODY_MARKER, page)

    def test_local_web_still_exposes_handler_and_private_inputs_untouched(self) -> None:
        before = _private_inputs_snapshot()

        self.assertTrue(hasattr(local_web, "LocalWebHandler"))
        self.assertTrue(callable(local_web.run_local_web))

        after = _private_inputs_snapshot()
        self.assertEqual(before, after)


def _make_order(
    base_dir: Path,
    order_id: str,
    *,
    status: str = "succeeded",
    payment_status: str = "mock_paid",
    task_status: str = "succeeded",
    old_metadata: bool = False,
    with_input: bool = False,
    with_output: bool = False,
    body_text: str | None = None,
) -> Path:
    order_dir = base_dir / order_id
    (order_dir / "input").mkdir(parents=True, exist_ok=True)
    (order_dir / "output").mkdir(parents=True, exist_ok=True)
    if with_input:
        (order_dir / "input" / "thesis.docx").write_bytes(b"thesis")
    if with_output:
        report_dir = order_dir / "output" / "compare_report"
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.html").write_text("<html>report</html>", encoding="utf-8")
        (report_dir / "issues.xlsx").write_bytes(b"xlsx")
        with zipfile.ZipFile(order_dir / "output" / "delivery_pack.zip", "w") as archive:
            archive.writestr("report.html", "<html>report</html>")
            archive.writestr("issues.xlsx", b"xlsx")

    created = datetime.now()
    if old_metadata:
        metadata = {
            "status": status,
            "created_at": created.strftime(local_order_store.TIMESTAMP_FORMAT),
            "thesis": {"original_name": "old-thesis.docx"},
        }
    else:
        metadata = {
            "order_id": order_id,
            "status": status,
            "order_status": status,
            "payment_status": payment_status,
            "task_status": task_status,
            "created_at": created.strftime(local_order_store.TIMESTAMP_FORMAT),
            "updated_at": created.strftime(local_order_store.TIMESTAMP_FORMAT),
            "expires_at": (created + timedelta(hours=24)).strftime(local_order_store.TIMESTAMP_FORMAT),
            "report_expires_at": (created + timedelta(days=7)).strftime(local_order_store.TIMESTAMP_FORMAT),
            "thesis": {"original_name": "thesis.docx"},
            "reference_format": {"original_name": "reference.docx"},
            "input_docx_deleted": not with_input,
            "sources_deleted": not with_input,
            "delivery_pack_docx_count": 0 if with_output else None,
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
