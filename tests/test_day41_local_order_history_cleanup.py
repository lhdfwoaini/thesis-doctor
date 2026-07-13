from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from thesis_doctor import local_web


class Day41LocalOrderHistoryCleanupTests(unittest.TestCase):
    def test_history_list_reads_multiple_metadata_ordered_recent_first(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260629_100000_aaaaaaaa", created_at="2026-06-29 10:00:00")
            _make_order(base_dir, "order_20260630_100000_bbbbbbbb", created_at="2026-06-30 10:00:00")

            summaries = local_web.list_order_summaries(base_dir)

            self.assertEqual([item["order_id"] for item in summaries], [
                "order_20260630_100000_bbbbbbbb",
                "order_20260629_100000_aaaaaaaa",
            ])

    def test_history_page_does_not_show_body_text_or_absolute_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(
                base_dir,
                "order_20260630_100000_aaaaaaaa",
                thesis_name="论文.docx",
                body_text="这是一段不应该出现在历史页面的论文正文",
            )

            page = local_web.render_orders_page(base_dir)

            self.assertIn("历史检查记录", page)
            self.assertIn("论文.docx", page)
            self.assertNotIn("这是一段不应该出现在历史页面的论文正文", page)
            self.assertNotIn(str(base_dir.resolve()), page)

    def test_pending_payment_not_expired_keeps_input_docx(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(
                base_dir,
                "order_20260630_100000_aaaaaaaa",
                status="pending_payment",
                created_at="2026-06-30 10:00:00",
                with_input=True,
            )

            result = local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 6, 30, 12, 0, 0))

            self.assertEqual(result["deleted_input_docx_count"], 0)
            self.assertTrue((order_dir / "input" / "thesis.docx").exists())
            self.assertEqual(local_web.read_metadata(order_dir)["order_status"], "pending_payment")

    def test_pending_payment_expired_deletes_input_and_marks_expired(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(
                base_dir,
                "order_20260629_100000_aaaaaaaa",
                status="pending_payment",
                created_at="2026-06-29 10:00:00",
                with_input=True,
            )

            result = local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 6, 30, 12, 0, 0))
            metadata = local_web.read_metadata(order_dir)

            self.assertEqual(result["deleted_input_docx_count"], 1)
            self.assertFalse((order_dir / "input" / "thesis.docx").exists())
            self.assertEqual(metadata["order_status"], "expired")
            self.assertTrue(metadata["input_docx_deleted"])

    def test_precheck_failed_cleanup_ensures_input_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(base_dir, "order_20260630_100000_aaaaaaaa", status="precheck_failed", with_input=True)

            local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 6, 30, 12, 0, 0))

            self.assertEqual(list((order_dir / "input").glob("*.docx")), [])
            self.assertTrue(local_web.read_metadata(order_dir)["input_docx_deleted"])

    def test_failed_cleanup_ensures_input_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(base_dir, "order_20260630_100000_aaaaaaaa", status="failed", with_input=True)

            local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 6, 30, 12, 0, 0))

            self.assertEqual(list((order_dir / "input").glob("*.docx")), [])
            self.assertTrue(local_web.read_metadata(order_dir)["input_docx_deleted"])

    def test_succeeded_cleanup_deletes_input_but_keeps_output_before_report_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(
                base_dir,
                "order_20260630_100000_aaaaaaaa",
                status="succeeded",
                created_at="2026-06-30 10:00:00",
                with_input=True,
                with_output=True,
            )

            local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 7, 1, 10, 0, 0))

            self.assertTrue(order_dir.exists())
            self.assertEqual(list((order_dir / "input").glob("*.docx")), [])
            self.assertTrue((order_dir / "output" / "compare_report" / "report.html").exists())

    def test_succeeded_after_report_retention_deletes_order_and_logs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(
                base_dir,
                "order_20260620_100000_aaaaaaaa",
                status="succeeded",
                created_at="2026-06-20 10:00:00",
                with_output=True,
            )

            result = local_web.cleanup_expired_orders(base_dir, now=datetime(2026, 6, 30, 12, 0, 0))

            self.assertFalse(order_dir.exists())
            self.assertEqual(result["deleted_output_count"], 1)
            self.assertTrue((base_dir / "_deletion_logs" / "deletion_log.jsonl").exists())

    def test_delete_order_only_removes_local_runs_order_dir(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            base_dir = root / "local_runs"
            private_inputs = root / "private_inputs"
            private_inputs.mkdir()
            sentinel = private_inputs / "原始论文.docx"
            sentinel.write_bytes(b"private")
            order_dir = _make_order(base_dir, "order_20260630_100000_aaaaaaaa", with_output=True)

            local_web.delete_local_order(base_dir, "order_20260630_100000_aaaaaaaa", reason="manual_test")

            self.assertFalse(order_dir.exists())
            self.assertTrue(sentinel.exists())

    def test_invalid_order_id_does_not_delete_anything(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(base_dir, "order_20260630_100000_aaaaaaaa")

            with self.assertRaises(local_web.UploadValidationError):
                local_web.delete_local_order(base_dir, "bad-order", reason="manual_test")

            self.assertTrue(order_dir.exists())

    def test_path_traversal_order_id_does_not_delete_anything(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = _make_order(base_dir, "order_20260630_100000_aaaaaaaa")

            with self.assertRaises(local_web.UploadValidationError):
                local_web.delete_local_order(base_dir, "../private_inputs", reason="manual_test")

            self.assertTrue(order_dir.exists())

    def test_delete_order_writes_deletion_log_without_body_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(
                base_dir,
                "order_20260630_100000_aaaaaaaa",
                body_text="这是一段不应进入删除日志的论文正文",
                with_input=True,
                with_output=True,
            )

            local_web.delete_local_order(base_dir, "order_20260630_100000_aaaaaaaa", reason="manual_test")
            log_text = (base_dir / "_deletion_logs" / "deletion_log.jsonl").read_text(encoding="utf-8")

            self.assertIn("order_20260630_100000_aaaaaaaa", log_text)
            self.assertIn("manual_test", log_text)
            self.assertNotIn("这是一段不应进入删除日志的论文正文", log_text)

    def test_delivery_pack_docx_count_is_zero_for_success_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            _make_order(base_dir, "order_20260630_100000_aaaaaaaa", status="succeeded", with_output=True)

            summary = local_web.list_order_summaries(base_dir)[0]

            self.assertEqual(summary["delivery_pack_docx_count"], 0)

    def test_old_metadata_missing_fields_does_not_break_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_dir = Path(temp_dir) / "local_runs"
            order_dir = base_dir / "order_20260630_100000_aaaaaaaa"
            order_dir.mkdir(parents=True)
            (order_dir / "metadata.json").write_text(
                json.dumps({"status": "succeeded", "thesis": {"original_name": "旧论文.docx"}}, ensure_ascii=False),
                encoding="utf-8",
            )

            page = local_web.render_orders_page(base_dir)
            result_page = local_web.render_result_page("order_20260630_100000_aaaaaaaa", local_web.read_metadata(order_dir))

            self.assertIn("旧论文.docx", page)
            self.assertIn("检查成功", result_page)


def _make_order(
    base_dir: Path,
    order_id: str,
    *,
    status: str = "pending_payment",
    payment_status: str = "unpaid",
    created_at: str = "2026-06-30 10:00:00",
    thesis_name: str = "论文.docx",
    reference_name: str = "参考格式.docx",
    body_text: str | None = None,
    with_input: bool = False,
    with_output: bool = False,
) -> Path:
    order_dir = base_dir / order_id
    input_dir = order_dir / "input"
    output_dir = order_dir / "output"
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    if with_input:
        (input_dir / "thesis.docx").write_bytes(b"thesis")
    if with_output:
        report_dir = output_dir / "compare_report"
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.html").write_text("<html>报告</html>", encoding="utf-8")
        (report_dir / "issues.xlsx").write_bytes(b"xlsx")
        with zipfile.ZipFile(output_dir / "delivery_pack.zip", "w") as archive:
            archive.writestr("report.html", "<html>报告</html>")
            archive.writestr("issues.xlsx", b"xlsx")
    created = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    metadata = {
        "order_id": order_id,
        "status": status,
        "order_status": status,
        "payment_status": payment_status,
        "created_at": created_at,
        "updated_at": created_at,
        "expires_at": (created + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S"),
        "report_expires_at": (created + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),
        "thesis": {"original_name": thesis_name},
        "reference_format": {"original_name": reference_name},
        "sources_deleted": not with_input,
        "body_text_for_test": body_text,
    }
    (order_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return order_dir


if __name__ == "__main__":
    unittest.main()
