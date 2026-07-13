from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from thesis_doctor import local_order_store
from thesis_doctor.local_storage import LocalRunStorage, storage_from_base_dir


PROCESSING_STALE_AFTER = timedelta(hours=6)


def delete_uploaded_sources(input_dir: Path) -> list[Path]:
    deleted: list[Path] = []
    if not input_dir.exists():
        return deleted
    for path in input_dir.iterdir():
        if path.is_file() and path.suffix.lower() == ".docx":
            deleted.append(path)
            path.unlink()
    return deleted


def count_docx_in_zip(zip_path: Path) -> int:
    return local_order_store.count_docx_in_zip(zip_path)


def append_deletion_log(
    base_dir: Path,
    order_dir: Path,
    metadata: dict[str, Any],
    *,
    action: str,
    reason: str,
    deleted_input_docx_count: int,
    deleted_output_exists: bool,
    now: datetime | None = None,
    storage: LocalRunStorage | None = None,
) -> Path:
    storage = storage or storage_from_base_dir(base_dir)
    log_dir = storage.deletion_logs_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    order_id = str(metadata.get("order_id") or order_dir.name)
    try:
        deleted_order_dir = storage.safe_relative_path(order_dir)
    except ValueError:
        deleted_order_dir = f"{storage.runs_root().name}/{order_id}"
    entry = {
        "timestamp": local_order_store.timestamp_text(now),
        "order_id": order_id,
        "action": action,
        "reason": reason,
        "deleted_order_dir": deleted_order_dir,
        "deleted_input_docx_count": deleted_input_docx_count,
        "deleted_output_exists": deleted_output_exists,
        "status_before_delete": metadata.get("order_status") or metadata.get("status"),
        "payment_status_before_delete": metadata.get("payment_status"),
    }
    log_path = storage.deletion_log_path()
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return log_path


def resolve_order_dir_for_delete(
    base_dir: Path,
    order_id: str,
    *,
    error_factory: Callable[[str], Exception] = ValueError,
    storage: LocalRunStorage | None = None,
) -> Path:
    storage = storage or storage_from_base_dir(base_dir)
    try:
        order_dir = storage.order_dir(order_id).resolve()
    except ValueError as exc:
        raise error_factory("Invalid order_id; deletion is not allowed.") from exc
    base_resolved = storage.runs_root().resolve()
    try:
        order_dir.relative_to(base_resolved)
    except ValueError as exc:
        raise error_factory("Order directory is outside local_runs; deletion is not allowed.") from exc
    if order_dir.parent != base_resolved:
        raise error_factory("Only one direct local_runs/order_xxx directory can be deleted.")
    if not order_dir.exists() or not order_dir.is_dir():
        raise error_factory("Local order directory does not exist.")
    return order_dir


def delete_local_order(
    base_dir: Path,
    order_id: str,
    *,
    reason: str = "manual_delete",
    now: datetime | None = None,
    error_factory: Callable[[str], Exception] = ValueError,
    storage: LocalRunStorage | None = None,
) -> dict[str, Any]:
    storage = storage or storage_from_base_dir(base_dir)
    order_dir = resolve_order_dir_for_delete(base_dir, order_id, error_factory=error_factory, storage=storage)
    metadata = local_order_store.normalize_order_metadata(order_dir, persist=False, storage=storage)
    input_docx_count = len(list(storage.input_dir(order_id).glob("*.docx")))
    output_exists = local_order_store.output_has_files(storage.output_dir(order_id))
    append_deletion_log(
        base_dir,
        order_dir,
        metadata,
        action="delete_order",
        reason=reason,
        deleted_input_docx_count=input_docx_count,
        deleted_output_exists=output_exists,
        now=now,
        storage=storage,
    )
    shutil.rmtree(order_dir)
    return {
        "order_id": order_id,
        "deleted_order_count": 1,
        "deleted_input_docx_count": input_docx_count,
        "deleted_output_count": 1 if output_exists else 0,
        "deletion_log_written": True,
    }


def cleanup_expired_orders(
    base_dir: Path = Path("local_runs"),
    *,
    now: datetime | None = None,
    error_factory: Callable[[str], Exception] = ValueError,
    storage: LocalRunStorage | None = None,
) -> dict[str, Any]:
    storage = storage or storage_from_base_dir(base_dir)
    base_dir = storage.runs_root()
    current = now or datetime.now()
    result = {
        "cleaned_order_count": 0,
        "deleted_input_docx_count": 0,
        "deleted_output_count": 0,
        "deletion_log_written": False,
    }
    if not base_dir.exists():
        return result
    for order_dir in list(base_dir.iterdir()):
        if not order_dir.is_dir() or order_dir.name.startswith("_") or not (order_dir / "metadata.json").exists():
            continue
        metadata = local_order_store.normalize_order_metadata(order_dir, persist=False, now=current, storage=storage)
        status = str(metadata.get("order_status") or metadata.get("status") or "")
        input_dir = storage.input_dir(order_dir.name) if local_order_store.is_valid_order_id(order_dir.name) else order_dir / "input"
        metadata_path = storage.metadata_path(order_dir.name) if local_order_store.is_valid_order_id(order_dir.name) else order_dir / "metadata.json"
        changed = False
        if status == "pending_payment":
            expires_at = local_order_store.parse_timestamp(metadata.get("expires_at")) or (
                local_order_store.parse_timestamp(metadata.get("created_at")) or current
            ) + local_order_store.PENDING_PAYMENT_RETENTION
            if current >= expires_at:
                deleted = delete_uploaded_sources(input_dir)
                result["deleted_input_docx_count"] += len(deleted)
                metadata.update(
                    {
                        "status": "expired",
                        "order_status": "expired",
                        "input_docx_deleted": True,
                        "sources_deleted": True,
                        "deleted_at": local_order_store.timestamp_text(current),
                        "deletion_reason": "pending_payment_expired",
                    },
                )
                changed = True
        elif status in {"precheck_failed", "failed"}:
            deleted = delete_uploaded_sources(input_dir)
            result["deleted_input_docx_count"] += len(deleted)
            if deleted or not metadata.get("input_docx_deleted"):
                metadata.update({"input_docx_deleted": True, "sources_deleted": True})
                changed = True
        elif status == "succeeded":
            deleted = delete_uploaded_sources(input_dir)
            result["deleted_input_docx_count"] += len(deleted)
            report_expires_at = local_order_store.parse_timestamp(metadata.get("report_expires_at")) or (
                local_order_store.parse_timestamp(metadata.get("created_at")) or current
            ) + local_order_store.REPORT_RETENTION
            if current >= report_expires_at and local_order_store.is_valid_order_id(order_dir.name):
                delete_result = delete_local_order(
                    base_dir,
                    str(metadata.get("order_id") or order_dir.name),
                    reason="report_retention_expired",
                    now=current,
                    error_factory=error_factory,
                    storage=storage,
                )
                result["deleted_output_count"] += delete_result["deleted_output_count"]
                result["deletion_log_written"] = True
                result["cleaned_order_count"] += 1
                continue
            if deleted or not metadata.get("input_docx_deleted"):
                metadata.update({"input_docx_deleted": True, "sources_deleted": True})
                changed = True
        elif status == "processing":
            created_at = local_order_store.parse_timestamp(metadata.get("created_at")) or current
            if current - created_at >= PROCESSING_STALE_AFTER:
                metadata.update({"status": "stale_processing", "order_status": "stale_processing"})
                changed = True

        if changed:
            normalized = local_order_store.normalize_order_metadata(order_dir, metadata, now=current, storage=storage)
            local_order_store.write_metadata(metadata_path, normalized)
            result["cleaned_order_count"] += 1
    return result
