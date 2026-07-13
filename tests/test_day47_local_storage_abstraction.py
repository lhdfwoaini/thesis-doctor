from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from thesis_doctor import local_cleanup, local_order_store, local_payment, local_task_queue, local_web
from thesis_doctor.local_storage import LocalRunStorage


BODY_MARKER = "DAY47_BODY_MARKER_SHOULD_NOT_APPEAR_IN_STORAGE_LOGS_OR_VIEWS"
ORDER_ID = "order_20260701_150000_abcdef12"


class Day47LocalStorageAbstractionTests(unittest.TestCase):
    def test_storage_creates_root_and_returns_expected_safe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = LocalRunStorage(Path(temp_dir))

            self.assertEqual(storage.ensure_runs_root(), Path(temp_dir) / "local_runs")
            self.assertTrue(storage.runs_root().exists())
            self.assertEqual(storage.validate_order_id(ORDER_ID), ORDER_ID)
            self.assertEqual(storage.metadata_path(ORDER_ID), storage.order_dir(ORDER_ID) / "metadata.json")
            self.assertEqual(storage.payment_events_path(ORDER_ID), storage.order_dir(ORDER_ID) / "payment_events.json")
            self.assertEqual(storage.report_html_path(ORDER_ID), storage.compare_report_dir(ORDER_ID) / "report.html")
            self.assertEqual(storage.delivery_pack_path(ORDER_ID), storage.output_dir(ORDER_ID) / "delivery_pack.zip")
            self.assertEqual(storage.deletion_log_path(), storage.runs_root() / "_deletion_logs" / "deletion_log.jsonl")
            self.assertEqual(storage.task_events_path(), storage.runs_root() / "_task_events" / "task_events.jsonl")
            self.assertTrue(storage.is_inside_runs(storage.order_dir(ORDER_ID)))
            self.assertTrue(storage.is_inside_runs(storage.report_html_path(ORDER_ID)))
            self.assertFalse(storage.is_inside_runs(Path(temp_dir) / "private_inputs" / "paper.docx"))

            relative = storage.safe_relative_path(storage.report_html_path(ORDER_ID))
            self.assertEqual(relative, f"{ORDER_ID}/output/compare_report/report.html")
            self.assertFalse(Path(relative).is_absolute())
            self.assertNotIn(str(Path(temp_dir).resolve()), relative)

    def test_storage_rejects_invalid_order_ids(self) -> None:
        storage = LocalRunStorage(Path("unused"))
        invalid_values = [
            "",
            "../xxx",
            r"..\xxx",
            r"order_20260630_001716_a0944601\..\private_inputs",
            r"C:\xxx",
            "/tmp/xxx",
            "order_20260701_150000_abcdef12/child",
            "order_20260701_150000_abcdef12:bad",
            "not_an_order",
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    storage.validate_order_id(value)

    def test_order_store_reads_old_metadata_through_storage_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = LocalRunStorage(Path(temp_dir))
            order_dir = _make_order(storage, ORDER_ID, old_metadata=True, with_output=True)

            metadata = local_order_store.normalize_order_metadata(order_dir, storage=storage)
            summaries = local_order_store.list_order_summaries(storage.runs_root(), limit=20, storage=storage)

            self.assertEqual(metadata["order_id"], ORDER_ID)
            self.assertEqual(metadata["order_status"], "succeeded")
            self.assertTrue(metadata["report_html_exists"])
            self.assertEqual(metadata["delivery_pack_docx_count"], 0)
            self.assertEqual(summaries[0]["order_id"], ORDER_ID)

    def test_cleanup_payment_and_task_events_use_storage_paths_safely(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            storage = LocalRunStorage(root)
            private_inputs = root / "private_inputs"
            private_inputs.mkdir()
            sentinel = private_inputs / "private.docx"
            sentinel.write_bytes(b"private")
            order_dir = _make_order(storage, ORDER_ID, status="pending_payment", payment_status="unpaid", with_input=True)

            payment_metadata = local_payment.record_mock_payment(order_dir, event_id="evt_day47", storage=storage)
            event_path = local_task_queue.append_task_event(
                storage.runs_root(),
                order_id=ORDER_ID,
                event_type="task_queued",
                order_status="processing",
                task_status="queued",
                message_summary=f"{BODY_MARKER} {root}\\secret\\paper.docx",
                storage=storage,
            )
            payment_events_path = storage.payment_events_path(ORDER_ID)
            self.assertTrue(payment_events_path.exists())
            delete_result = local_cleanup.delete_local_order(storage.runs_root(), ORDER_ID, reason="day47_test", storage=storage)

            self.assertTrue(payment_metadata["event_written"])
            self.assertEqual(event_path, storage.task_events_path())
            self.assertTrue(storage.deletion_log_path().exists())
            self.assertEqual(delete_result["deleted_order_count"], 1)
            self.assertTrue(sentinel.exists())
            self.assertNotIn(BODY_MARKER, storage.task_events_path().read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                local_cleanup.delete_local_order(storage.runs_root(), "../private_inputs", storage=storage)

    def test_local_web_orders_and_queue_status_still_read_legacy_orders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = LocalRunStorage(Path(temp_dir))
            _make_order(storage, ORDER_ID, status="processing", task_status="queued")

            orders_page = local_web.render_orders_page(storage.runs_root())
            payload = local_web.build_queue_status_payload(
                storage.runs_root(),
                task_queue=local_web.LocalTaskQueue(auto_start=False),
            )

            self.assertIn('class="order-card', orders_page)
            self.assertIn(ORDER_ID, orders_page)
            self.assertIn("worker_alive", payload)
            self.assertIn("queue_size", payload)
            self.assertIn("active_order_id", payload)
            self.assertNotIn(str(storage.runs_root().resolve()), orders_page)

    def test_private_inputs_untouched_and_delivery_pack_docx_count_zero(self) -> None:
        before = _private_inputs_snapshot()
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = LocalRunStorage(Path(temp_dir))
            order_dir = _make_order(storage, ORDER_ID, with_output=True)

            self.assertEqual(local_order_store.delivery_pack_docx_count(order_dir, {}, storage=storage), 0)

        after = _private_inputs_snapshot()
        self.assertEqual(before, after)


def _make_order(
    storage: LocalRunStorage,
    order_id: str,
    *,
    status: str = "succeeded",
    payment_status: str = "mock_paid",
    task_status: str = "succeeded",
    old_metadata: bool = False,
    with_input: bool = False,
    with_output: bool = False,
) -> Path:
    order_dir = storage.order_dir(order_id)
    storage.input_dir(order_id).mkdir(parents=True, exist_ok=True)
    storage.output_dir(order_id).mkdir(parents=True, exist_ok=True)
    if with_input:
        (storage.input_dir(order_id) / "thesis.docx").write_bytes(b"thesis")
    if with_output:
        storage.compare_report_dir(order_id).mkdir(parents=True, exist_ok=True)
        storage.report_html_path(order_id).write_text("<html>report</html>", encoding="utf-8")
        storage.issues_xlsx_path(order_id).write_bytes(b"xlsx")
        with zipfile.ZipFile(storage.delivery_pack_path(order_id), "w") as archive:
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
            "body_text_for_test": BODY_MARKER,
        }
    storage.metadata_path(order_id).write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return order_dir


def _private_inputs_snapshot() -> list[str]:
    path = Path("private_inputs")
    if not path.exists():
        return []
    return sorted(str(item.relative_to(path)) for item in path.rglob("*"))


if __name__ == "__main__":
    unittest.main()
