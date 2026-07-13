from __future__ import annotations

import json
import uuid
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from thesis_doctor.local_storage import LocalRunStorage, ORDER_ID_PATTERN, storage_from_base_dir, storage_from_order_dir


TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
PENDING_PAYMENT_RETENTION = timedelta(hours=24)
REPORT_RETENTION = timedelta(days=7)


def timestamp_text(value: datetime | None = None) -> str:
    return (value or datetime.now()).strftime(TIMESTAMP_FORMAT)


def parse_timestamp(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value)
    for fmt in (TIMESTAMP_FORMAT, "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def make_order_id(now: datetime | None = None) -> str:
    current = now or datetime.now()
    return f"order_{current.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"


def is_valid_order_id(order_id: str) -> bool:
    return bool(ORDER_ID_PATTERN.fullmatch(str(order_id or "")))


def validate_order_id(order_id: str) -> str:
    return LocalRunStorage(Path(".")).validate_order_id(order_id)


def write_metadata(path: Path, metadata: dict[str, Any], *, now: datetime | None = None) -> None:
    metadata["updated_at"] = timestamp_text(now)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


def _metadata_path(order_dir: Path, storage: LocalRunStorage | None = None) -> Path:
    if storage is not None and is_valid_order_id(order_dir.name):
        return storage.metadata_path(order_dir.name)
    return order_dir / "metadata.json"


def read_metadata(order_dir: Path, *, storage: LocalRunStorage | None = None) -> dict[str, Any]:
    return json.loads(_metadata_path(order_dir, storage).read_text(encoding="utf-8"))


def safe_read_metadata(order_dir: Path, *, storage: LocalRunStorage | None = None) -> dict[str, Any]:
    metadata_path = _metadata_path(order_dir, storage)
    if not metadata_path.exists():
        return {}
    try:
        return json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def update_metadata(order_dir: Path, *, storage: LocalRunStorage | None = None, **changes: Any) -> dict[str, Any]:
    metadata_path = _metadata_path(order_dir, storage)
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(changes)
    write_metadata(metadata_path, metadata)
    return metadata


def output_has_files(output_dir: Path) -> bool:
    return output_dir.exists() and any(path.is_file() for path in output_dir.rglob("*"))


def count_docx_in_zip(zip_path: Path) -> int:
    with zipfile.ZipFile(zip_path) as archive:
        return sum(1 for name in archive.namelist() if name.lower().endswith(".docx"))


def delivery_pack_docx_count(
    order_dir: Path,
    metadata: dict[str, Any],
    *,
    storage: LocalRunStorage | None = None,
) -> int | None:
    explicit_count = metadata.get("delivery_pack_docx_count")
    if explicit_count is None:
        explicit_count = metadata.get("docx_in_delivery_pack_count")
    if explicit_count is not None:
        try:
            return int(explicit_count)
        except (TypeError, ValueError):
            return None
    delivery_pack = (
        storage.delivery_pack_path(order_dir.name)
        if storage is not None and is_valid_order_id(order_dir.name)
        else order_dir / "output" / "delivery_pack.zip"
    )
    if not delivery_pack.exists():
        return None
    try:
        return count_docx_in_zip(delivery_pack)
    except zipfile.BadZipFile:
        return None


def normalize_order_metadata(
    order_dir: Path,
    metadata: dict[str, Any] | None = None,
    *,
    persist: bool = False,
    now: datetime | None = None,
    storage: LocalRunStorage | None = None,
) -> dict[str, Any]:
    storage = storage or storage_from_order_dir(order_dir)
    current = now or datetime.now()
    normalized = dict(metadata or safe_read_metadata(order_dir, storage=storage))
    order_id = str(normalized.get("order_id") or order_dir.name)
    status = str(normalized.get("order_status") or normalized.get("status") or "unknown")
    created_at = parse_timestamp(normalized.get("created_at")) or current
    updated_at = parse_timestamp(normalized.get("updated_at")) or created_at
    expires_at = parse_timestamp(normalized.get("expires_at"))
    if expires_at is None and status == "pending_payment":
        expires_at = created_at + PENDING_PAYMENT_RETENTION
    report_expires_at = parse_timestamp(normalized.get("report_expires_at"))
    if report_expires_at is None and status == "succeeded":
        report_expires_at = created_at + REPORT_RETENTION

    if is_valid_order_id(order_dir.name):
        input_dir = storage.input_dir(order_dir.name)
        output_dir = storage.output_dir(order_dir.name)
        report_html = storage.report_html_path(order_dir.name)
        delivery_pack = storage.delivery_pack_path(order_dir.name)
        metadata_path = storage.metadata_path(order_dir.name)
    else:
        input_dir = order_dir / "input"
        output_dir = order_dir / "output"
        report_html = order_dir / "output" / "compare_report" / "report.html"
        delivery_pack = order_dir / "output" / "delivery_pack.zip"
        metadata_path = order_dir / "metadata.json"

    input_docx_files = list(input_dir.glob("*.docx"))
    if "input_docx_deleted" in normalized:
        input_docx_deleted = bool(normalized["input_docx_deleted"])
    elif "sources_deleted" in normalized:
        input_docx_deleted = bool(normalized["sources_deleted"])
    else:
        input_docx_deleted = not input_docx_files

    report_html_exists = report_html.exists()
    delivery_pack_exists = delivery_pack.exists()
    docx_count = delivery_pack_docx_count(order_dir, normalized, storage=storage)

    normalized.update(
        {
            "order_id": order_id,
            "status": status,
            "order_status": status,
            "payment_status": str(normalized.get("payment_status") or "unknown"),
            "created_at": created_at.strftime(TIMESTAMP_FORMAT),
            "updated_at": updated_at.strftime(TIMESTAMP_FORMAT),
            "expires_at": expires_at.strftime(TIMESTAMP_FORMAT) if expires_at else None,
            "report_expires_at": report_expires_at.strftime(TIMESTAMP_FORMAT) if report_expires_at else None,
            "input_docx_deleted": input_docx_deleted,
            "sources_deleted": input_docx_deleted,
            "output_exists": output_has_files(output_dir),
            "report_html_exists": report_html_exists,
            "delivery_pack_exists": delivery_pack_exists,
            "delivery_pack_docx_count": docx_count,
            "deleted_at": normalized.get("deleted_at"),
            "deletion_reason": normalized.get("deletion_reason"),
        },
    )
    if persist and metadata_path.exists():
        write_metadata(metadata_path, normalized)
    return normalized


def list_order_summaries(
    base_dir: Path = Path("local_runs"),
    *,
    limit: int = 20,
    task_status_lookup: Callable[[str], str] | None = None,
    stale_processing_marker: Callable[[Path], dict[str, Any]] | None = None,
    storage: LocalRunStorage | None = None,
) -> list[dict[str, Any]]:
    storage = storage or storage_from_base_dir(base_dir)
    base_dir = storage.runs_root()
    if not base_dir.exists():
        return []
    summaries: list[dict[str, Any]] = []
    for order_dir in base_dir.iterdir():
        if not order_dir.is_dir() or order_dir.name.startswith("_"):
            continue
        if not (order_dir / "metadata.json").exists():
            continue
        metadata = (
            stale_processing_marker(order_dir)
            if stale_processing_marker
            else normalize_order_metadata(order_dir, storage=storage)
        )
        task_status = task_status_lookup(str(metadata["order_id"])) if task_status_lookup else "unknown"
        if task_status == "unknown":
            task_status = str(
                metadata.get("task_status")
                or (
                    "succeeded"
                    if metadata["order_status"] == "succeeded"
                    else "failed"
                    if metadata["order_status"] in {"failed", "failed_stale"}
                    else metadata["order_status"]
                ),
            )
        created_at = parse_timestamp(metadata.get("created_at")) or datetime.fromtimestamp(order_dir.stat().st_mtime)
        summaries.append(
            {
                "order_id": metadata["order_id"],
                "created_at": metadata["created_at"],
                "thesis_original_name": str(metadata.get("thesis", {}).get("original_name") or "unrecorded"),
                "reference_original_name": str(
                    metadata.get("reference_format", {}).get("original_name") or "unrecorded",
                ),
                "order_status": metadata["order_status"],
                "payment_status": metadata["payment_status"],
                "task_status": task_status,
                "entered_queue": task_status in {"queued", "processing", "succeeded", "failed"},
                "is_processing": metadata["order_status"] == "processing" or task_status in {"queued", "processing"},
                "input_docx_deleted": bool(metadata["input_docx_deleted"]),
                "report_html_exists": bool(metadata["report_html_exists"]),
                "delivery_pack_exists": bool(metadata["delivery_pack_exists"]),
                "delivery_pack_docx_count": metadata["delivery_pack_docx_count"],
                "_sort_time": created_at,
            },
        )
    summaries.sort(key=lambda item: item["_sort_time"], reverse=True)
    for item in summaries:
        item.pop("_sort_time", None)
    return summaries[:limit]
