from __future__ import annotations

import html
import json
import mimetypes
import ntpath
import posixpath
import queue
import re
import shutil
import threading
import traceback
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.parse import unquote, unquote_to_bytes, urlparse

from thesis_doctor import local_cleanup as _local_cleanup
from thesis_doctor import local_order_store as _local_order_store
from thesis_doctor import local_payment as _local_payment
from thesis_doctor import local_task_queue as _local_task_queue
from thesis_doctor import local_web_views as _local_web_views
from thesis_doctor.docx_role_detector import DocxRolePrecheckError, ensure_docx_roles
from thesis_doctor.local_storage import LocalRunStorage, storage_from_base_dir, storage_from_order_dir
from thesis_doctor.trial_run import run_trial_run


LOCAL_WEB_HOST = "127.0.0.1"
LOCAL_WEB_PORT = 7860
MOCK_PRICE_CNY = 19.9
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
PENDING_PAYMENT_RETENTION = timedelta(hours=24)
REPORT_RETENTION = timedelta(days=7)
PROCESSING_STALE_AFTER = timedelta(hours=6)
QUEUE_STALE_PROCESSING_AFTER = timedelta(minutes=30)
TASK_EVENTS_DIRNAME = "_task_events"
ORDER_ID_PATTERN = re.compile(r"^order_\d{8}_\d{6}_[0-9a-fA-F]{8}$")
ABSOLUTE_PATH_PATTERN = re.compile(r"(?:[A-Za-z]:\\[^\s<>'\"]+|/[^\s<>'\"]+)")


class UploadValidationError(ValueError):
    """Raised when a local-web upload should be rejected before processing."""


class RolePrecheckError(UploadValidationError):
    """Raised when uploaded docx files do not match thesis/reference roles."""


@dataclass(frozen=True)
class LocalWebUpload:
    thesis_filename: str
    thesis_bytes: bytes
    reference_filename: str
    reference_bytes: bytes


@dataclass(frozen=True)
class LocalRunWorkspace:
    order_id: str
    order_dir: Path
    input_dir: Path
    output_dir: Path
    log_dir: Path
    metadata_path: Path
    thesis_path: Path
    reference_format_path: Path


@dataclass(frozen=True)
class LocalTrialTask:
    workspace: LocalRunWorkspace
    cleanup_sources: bool
    runner: Any


def original_basename(filename: str | None) -> str:
    if not filename:
        raise UploadValidationError("没有读取到上传文件名。")
    cleaned = filename.replace("\x00", "").strip()
    cleaned = posixpath.basename(cleaned)
    cleaned = ntpath.basename(cleaned)
    if not cleaned or cleaned in {".", ".."}:
        raise UploadValidationError("上传文件名无效。")
    return cleaned


def validate_docx_name(filename: str) -> None:
    if Path(filename).suffix.lower() != ".docx":
        raise UploadValidationError("仅支持 Word .docx 文件。")


def parse_multipart_upload(content_type: str | None, body: bytes) -> LocalWebUpload:
    """Parse the two docx fields used by the local upload page.

    This is intentionally small: it supports only multipart/form-data file
    fields needed by local-web, so Python 3.13+ does not need removed
    legacy multipart helpers.
    """
    boundary = _multipart_boundary(content_type)
    if not boundary:
        raise UploadValidationError("上传请求格式无法识别，请重新选择论文 docx 和参考格式 docx 后再试。")

    fields: dict[str, tuple[str, bytes]] = {}
    delimiter = b"--" + boundary
    for raw_part in body.split(delimiter)[1:]:
        if raw_part.startswith(b"--"):
            break
        if raw_part.startswith(b"\r\n"):
            raw_part = raw_part[2:]
        if raw_part.endswith(b"\r\n"):
            raw_part = raw_part[:-2]
        header_block, separator, payload = raw_part.partition(b"\r\n\r\n")
        if not separator:
            raise UploadValidationError("上传请求格式无法识别，请重新选择论文 docx 和参考格式 docx 后再试。")
        headers = _parse_part_headers(header_block)
        disposition = headers.get("content-disposition", "")
        disposition_value, params = _parse_header_parameters(disposition)
        if disposition_value.lower() != "form-data":
            continue
        field_name = params.get("name")
        filename = params.get("filename") or params.get("filename*")
        if not field_name or not filename:
            continue
        safe_filename = original_basename(filename)
        validate_docx_name(safe_filename)
        fields[field_name] = (safe_filename, payload)

    thesis = _uploaded_file_from_fields(fields, ("thesis_file", "thesis"))
    reference = _uploaded_file_from_fields(fields, ("reference_file", "reference_format"))
    return LocalWebUpload(
        thesis_filename=thesis[0],
        thesis_bytes=thesis[1],
        reference_filename=reference[0],
        reference_bytes=reference[1],
    )


def _multipart_boundary(content_type: str | None) -> bytes | None:
    if not content_type:
        return None
    message = Message()
    message["content-type"] = content_type
    if message.get_content_type() != "multipart/form-data":
        return None
    boundary = message.get_param("boundary", header="content-type")
    if not boundary:
        return None
    try:
        return str(boundary).encode("ascii", errors="strict")
    except UnicodeEncodeError:
        return None


def _parse_part_headers(header_block: bytes) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in header_block.decode("utf-8", errors="replace").split("\r\n"):
        if not line or ":" not in line:
            continue
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    return headers


def _parse_header_parameters(value: str) -> tuple[str, dict[str, str]]:
    parts = _split_header_parameters(value)
    if not parts:
        return "", {}
    params: dict[str, str] = {}
    for item in parts[1:]:
        if "=" not in item:
            continue
        key, raw_value = item.split("=", 1)
        key = key.strip().lower()
        decoded = _unquote_header_value(raw_value.strip())
        if key.endswith("*"):
            key = key[:-1]
            decoded = _decode_rfc5987_value(decoded)
        params[key] = decoded
    return parts[0].strip(), params


def _split_header_parameters(value: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    in_quotes = False
    escape = False
    for char in value:
        if escape:
            current.append(char)
            escape = False
            continue
        if char == "\\" and in_quotes:
            escape = True
            continue
        if char == '"':
            in_quotes = not in_quotes
            continue
        if char == ";" and not in_quotes:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    parts.append("".join(current).strip())
    return parts


def _unquote_header_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def _decode_rfc5987_value(value: str) -> str:
    if "''" not in value:
        return value
    charset, encoded = value.split("''", 1)
    try:
        return unquote_to_bytes(encoded).decode(charset or "utf-8", errors="replace")
    except LookupError:
        return unquote(encoded)


def _uploaded_file_from_fields(
    fields: dict[str, tuple[str, bytes]],
    names: tuple[str, ...],
) -> tuple[str, bytes]:
    for name in names:
        if name in fields:
            return fields[name]
    raise UploadValidationError("请同时上传论文 docx 和参考格式 docx。")


def make_order_id(now: datetime | None = None) -> str:
    return _local_order_store.make_order_id(now)


def _is_legacy_safe_order_id(order_id: str) -> bool:
    value = str(order_id or "")
    return bool(re.fullmatch(r"order_[A-Za-z0-9_]+", value))


def create_order_workspace(
    *,
    base_dir: Path = Path("local_runs"),
    thesis_original_name: str,
    thesis_bytes: bytes,
    reference_original_name: str,
    reference_bytes: bytes,
    order_id: str | None = None,
) -> LocalRunWorkspace:
    thesis_name = original_basename(thesis_original_name)
    reference_name = original_basename(reference_original_name)
    validate_docx_name(thesis_name)
    validate_docx_name(reference_name)

    run_id = order_id or make_order_id()
    storage = storage_from_base_dir(base_dir)
    if _local_order_store.is_valid_order_id(run_id):
        order_dir = storage.order_dir(run_id)
        input_dir = storage.input_dir(run_id)
        output_dir = storage.output_dir(run_id)
        log_dir = storage.logs_dir(run_id)
        metadata_path = storage.metadata_path(run_id)
    else:
        if order_id is None or not _is_legacy_safe_order_id(run_id):
            raise UploadValidationError("Invalid local order_id.")
        order_dir = base_dir / run_id
        input_dir = order_dir / "input"
        output_dir = order_dir / "output"
        log_dir = order_dir / "logs"
        metadata_path = order_dir / "metadata.json"
    input_dir.mkdir(parents=True, exist_ok=False)
    output_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    thesis_path = input_dir / "thesis.docx"
    reference_format_path = input_dir / "reference_format.docx"
    thesis_path.write_bytes(thesis_bytes)
    reference_format_path.write_bytes(reference_bytes)

    metadata = {
        "metadata_version": "day40-local-web-order-v1",
        "order_id": run_id,
        "created_at": timestamp_text(),
        "updated_at": timestamp_text(),
        "status": "uploaded",
        "order_status": "uploaded",
        "payment_mode": "mock",
        "price_cny": MOCK_PRICE_CNY,
        "payment_status": "unpaid",
        "expires_at": None,
        "report_expires_at": None,
        "input_docx_deleted": False,
        "output_exists": False,
        "delivery_pack_docx_count": None,
        "deleted_at": None,
        "deletion_reason": None,
        "paid_at": None,
        "payment_event_id": None,
        "payment_events_file": "payment_events.json",
        "privacy_note": "metadata only stores file names, sizes, timestamps, status, and output paths; it does not store thesis body text.",
        "thesis": {
            "original_name": thesis_name,
            "stored_name": thesis_path.name,
            "size_bytes": len(thesis_bytes),
        },
        "reference_format": {
            "original_name": reference_name,
            "stored_name": reference_format_path.name,
            "size_bytes": len(reference_bytes),
        },
        "output": {},
        "docx_in_delivery_pack_count": None,
        "sources_deleted": False,
    }
    write_metadata(metadata_path, metadata)
    return LocalRunWorkspace(
        order_id=run_id,
        order_dir=order_dir,
        input_dir=input_dir,
        output_dir=output_dir,
        log_dir=log_dir,
        metadata_path=metadata_path,
        thesis_path=thesis_path,
        reference_format_path=reference_format_path,
    )


def write_metadata(path: Path, metadata: dict[str, Any]) -> None:
    _local_order_store.write_metadata(path, metadata)


def read_metadata(order_dir: Path) -> dict[str, Any]:
    return _local_order_store.read_metadata(order_dir, storage=storage_from_order_dir(order_dir))


def update_metadata(order_dir: Path, **changes: Any) -> dict[str, Any]:
    return _local_order_store.update_metadata(order_dir, storage=storage_from_order_dir(order_dir), **changes)


def workspace_from_order_dir(order_dir: Path) -> LocalRunWorkspace:
    metadata = read_metadata(order_dir)
    order_id = str(metadata.get("order_id") or order_dir.name)
    storage = storage_from_order_dir(order_dir)
    if _local_order_store.is_valid_order_id(order_id):
        input_dir = storage.input_dir(order_id)
        output_dir = storage.output_dir(order_id)
        log_dir = storage.logs_dir(order_id)
        metadata_path = storage.metadata_path(order_id)
    else:
        input_dir = order_dir / "input"
        output_dir = order_dir / "output"
        log_dir = order_dir / "logs"
        metadata_path = order_dir / "metadata.json"
    return LocalRunWorkspace(
        order_id=order_id,
        order_dir=order_dir,
        input_dir=input_dir,
        output_dir=output_dir,
        log_dir=log_dir,
        metadata_path=metadata_path,
        thesis_path=input_dir / "thesis.docx",
        reference_format_path=input_dir / "reference_format.docx",
    )


def append_payment_event(order_dir: Path, event: dict[str, Any]) -> list[dict[str, Any]]:
    return _local_payment.append_payment_event(order_dir, event, storage=storage_from_order_dir(order_dir))


def delete_uploaded_sources(input_dir: Path) -> list[Path]:
    return _local_cleanup.delete_uploaded_sources(input_dir)


def count_docx_in_zip(zip_path: Path) -> int:
    return _local_cleanup.count_docx_in_zip(zip_path)


def _safe_task_message(message: Any, *, limit: int = 180) -> str:
    return _local_task_queue.safe_task_message(message, limit=limit)


def append_task_event(
    base_dir: Path,
    *,
    order_id: str,
    event_type: str,
    order_status: str,
    task_status: str,
    message_summary: str = "",
    now: datetime | None = None,
) -> Path:
    return _local_task_queue.append_task_event(
        base_dir,
        order_id=order_id,
        event_type=event_type,
        order_status=order_status,
        task_status=task_status,
        message_summary=message_summary,
        now=now,
        storage=storage_from_base_dir(base_dir),
    )


TASK_REGISTRY: dict[str, dict[str, Any]] = {}
TASK_REGISTRY_LOCK = threading.Lock()
DEFAULT_TASK_QUEUE: "LocalTaskQueue | None" = None


class LocalTaskQueue:
    """Single-process local task queue for local-web MVP."""

    def __init__(self, *, auto_start: bool = True) -> None:
        self._queue: queue.Queue[LocalTrialTask] = queue.Queue()
        self._auto_start = auto_start
        self._worker_started = False
        self._worker_thread: threading.Thread | None = None
        self._worker_started_at: str | None = None
        self._active_order_id: str | None = None
        self._active_task_started_at: str | None = None
        self._active_task_status: str | None = None
        self._completed_task_count = 0
        self._failed_task_count = 0
        self._last_error_summary: str | None = None
        self._last_task_finished_at: str | None = None
        self._worker_lock = threading.Lock()
        self._state_lock = threading.Lock()

    def enqueue(
        self,
        workspace: LocalRunWorkspace,
        *,
        cleanup_sources: bool = True,
        runner: Any = None,
    ) -> bool:
        order_id = workspace.order_id
        order_dir_text = str(workspace.order_dir.resolve())
        with TASK_REGISTRY_LOCK:
            existing = TASK_REGISTRY.get(order_id)
            if (
                existing
                and existing.get("task_status") in {"queued", "processing"}
                and existing.get("order_dir") == order_dir_text
            ):
                append_task_event(
                    workspace.order_dir.parent,
                    order_id=order_id,
                    event_type="task_duplicate_ignored",
                    order_status="processing",
                    task_status=str(existing.get("task_status") or "queued"),
                    message_summary="同一个订单已有活动任务，忽略重复入队。",
                )
                return False
            TASK_REGISTRY[order_id] = {
                "task_status": "queued",
                "order_id": order_id,
                "order_dir": order_dir_text,
                "created_at": timestamp_text(),
                "updated_at": timestamp_text(),
            }
        _append_run_log(workspace, "queued", "后台任务已进入本地队列。")
        append_task_event(
            workspace.order_dir.parent,
            order_id=order_id,
            event_type="task_queued",
            order_status="processing",
            task_status="queued",
            message_summary="后台任务已进入本地队列。",
        )
        self._queue.put(LocalTrialTask(workspace=workspace, cleanup_sources=cleanup_sources, runner=runner or run_trial_run))
        if self._auto_start:
            self.start_worker()
        return True

    def start_worker(self) -> None:
        with self._worker_lock:
            if self._worker_started:
                return
            worker = threading.Thread(target=self._worker_loop, name="thesis-doctor-local-task-worker", daemon=True)
            worker.start()
            self._worker_started = True
            self._worker_thread = worker
            self._worker_started_at = timestamp_text()

    def run_next(self) -> bool:
        try:
            task = self._queue.get_nowait()
        except queue.Empty:
            return False
        try:
            self._execute_task(task)
        finally:
            self._queue.task_done()
        return True

    def pending_count(self) -> int:
        return self._queue.qsize()

    def get_snapshot(self) -> dict[str, Any]:
        with self._state_lock:
            return {
                "worker_alive": bool(self._worker_thread and self._worker_thread.is_alive()),
                "worker_started_at": self._worker_started_at,
                "queue_size": self._queue.qsize(),
                "active_order_id": self._active_order_id,
                "active_task_started_at": self._active_task_started_at,
                "active_task_status": self._active_task_status,
                "completed_task_count": self._completed_task_count,
                "failed_task_count": self._failed_task_count,
                "last_error_summary": self._last_error_summary,
                "last_task_finished_at": self._last_task_finished_at,
            }

    def has_active_or_queued(self, order_id: str) -> bool:
        with self._state_lock:
            if self._active_order_id == order_id:
                return True
        with self._queue.mutex:
            return any(task.workspace.order_id == order_id for task in list(self._queue.queue))

    def _execute_task(self, task: LocalTrialTask) -> None:
        workspace = task.workspace
        with self._state_lock:
            self._active_order_id = workspace.order_id
            self._active_task_started_at = timestamp_text()
            self._active_task_status = "processing"
        append_task_event(
            workspace.order_dir.parent,
            order_id=workspace.order_id,
            event_type="task_started",
            order_status="processing",
            task_status="processing",
            message_summary="后台任务开始处理。",
        )
        result_status = _execute_local_trial_task(task)
        metadata = _safe_read_metadata(workspace.order_dir)
        error_summary = _safe_task_message(metadata.get("error_message_safe"))
        with self._state_lock:
            if result_status == "succeeded":
                self._completed_task_count += 1
            else:
                self._failed_task_count += 1
                self._last_error_summary = error_summary or "后台任务失败。"
            self._last_task_finished_at = timestamp_text()
            self._active_order_id = None
            self._active_task_started_at = None
            self._active_task_status = None

    def _worker_loop(self) -> None:
        while True:
            task = self._queue.get()
            try:
                self._execute_task(task)
            finally:
                self._queue.task_done()


def get_default_task_queue() -> LocalTaskQueue:
    global DEFAULT_TASK_QUEUE
    if DEFAULT_TASK_QUEUE is None:
        DEFAULT_TASK_QUEUE = LocalTaskQueue(auto_start=True)
    return DEFAULT_TASK_QUEUE


def get_task_status(order_id: str) -> str:
    with TASK_REGISTRY_LOCK:
        entry = TASK_REGISTRY.get(order_id)
        if entry:
            return str(entry.get("task_status") or "unknown")
    return "unknown"


def _set_task_status(order_id: str, task_status: str, **extra: Any) -> None:
    with TASK_REGISTRY_LOCK:
        entry = dict(TASK_REGISTRY.get(order_id) or {"order_id": order_id, "created_at": timestamp_text()})
        entry.update(extra)
        entry["task_status"] = task_status
        entry["updated_at"] = timestamp_text()
        TASK_REGISTRY[order_id] = entry


def _append_run_log(workspace: LocalRunWorkspace, status: str, message: str) -> None:
    workspace.log_dir.mkdir(parents=True, exist_ok=True)
    safe_message = message.replace("\r", " ").replace("\n", " ")
    line = f"{timestamp_text()} status={status} order_id={workspace.order_id} {safe_message}\n"
    with (workspace.log_dir / "run.log").open("a", encoding="utf-8") as handle:
        handle.write(line)


def timestamp_text(value: datetime | None = None) -> str:
    return _local_order_store.timestamp_text(value)


def parse_timestamp(value: Any) -> datetime | None:
    return _local_order_store.parse_timestamp(value)


def is_valid_order_id(order_id: str) -> bool:
    return _local_order_store.is_valid_order_id(order_id)


def _safe_read_metadata(order_dir: Path) -> dict[str, Any]:
    return _local_order_store.safe_read_metadata(order_dir, storage=storage_from_order_dir(order_dir))


def _output_has_files(output_dir: Path) -> bool:
    return _local_order_store.output_has_files(output_dir)


def _delivery_pack_docx_count(order_dir: Path, metadata: dict[str, Any]) -> int | None:
    return _local_order_store.delivery_pack_docx_count(order_dir, metadata, storage=storage_from_order_dir(order_dir))


def normalize_order_metadata(
    order_dir: Path,
    metadata: dict[str, Any] | None = None,
    *,
    persist: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    return _local_order_store.normalize_order_metadata(order_dir, metadata, persist=persist, now=now)


def list_order_summaries(
    base_dir: Path = Path("local_runs"),
    *,
    limit: int = 20,
    task_queue: LocalTaskQueue | None = None,
) -> list[dict[str, Any]]:
    if not base_dir.exists():
        return []
    summaries: list[dict[str, Any]] = []
    for order_dir in base_dir.iterdir():
        if not order_dir.is_dir() or order_dir.name.startswith("_"):
            continue
        if not (order_dir / "metadata.json").exists():
            continue
        metadata = _maybe_mark_stale_processing(order_dir, task_queue=task_queue)
        task_status = get_task_status(str(metadata["order_id"]))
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
                "thesis_original_name": str(metadata.get("thesis", {}).get("original_name") or "未记录"),
                "reference_original_name": str(
                    metadata.get("reference_format", {}).get("original_name") or "未记录",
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
) -> Path:
    log_dir = base_dir / "_deletion_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    order_id = str(metadata.get("order_id") or order_dir.name)
    try:
        deleted_order_dir = str(order_dir.relative_to(base_dir.parent))
    except ValueError:
        deleted_order_dir = f"{base_dir.name}/{order_id}"
    entry = {
        "timestamp": timestamp_text(now),
        "order_id": order_id,
        "action": action,
        "reason": reason,
        "deleted_order_dir": deleted_order_dir,
        "deleted_input_docx_count": deleted_input_docx_count,
        "deleted_output_exists": deleted_output_exists,
        "status_before_delete": metadata.get("order_status") or metadata.get("status"),
        "payment_status_before_delete": metadata.get("payment_status"),
    }
    log_path = log_dir / "deletion_log.jsonl"
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return log_path


def _resolve_order_dir_for_delete(base_dir: Path, order_id: str) -> Path:
    if not is_valid_order_id(order_id):
        raise UploadValidationError("订单号格式无效，不能执行删除。")
    base_resolved = base_dir.resolve()
    order_dir = (base_dir / order_id).resolve()
    try:
        order_dir.relative_to(base_resolved)
    except ValueError as exc:
        raise UploadValidationError("订单目录不在 local_runs 内，不能执行删除。") from exc
    if order_dir.parent != base_resolved:
        raise UploadValidationError("只能删除 local_runs 下的单个订单目录。")
    if not order_dir.exists() or not order_dir.is_dir():
        raise UploadValidationError("运行记录不存在，不能执行删除。")
    return order_dir


def delete_local_order(
    base_dir: Path,
    order_id: str,
    *,
    reason: str = "manual_delete",
    now: datetime | None = None,
) -> dict[str, Any]:
    order_dir = _resolve_order_dir_for_delete(base_dir, order_id)
    metadata = normalize_order_metadata(order_dir, persist=False)
    input_docx_count = len(list((order_dir / "input").glob("*.docx")))
    output_exists = _output_has_files(order_dir / "output")
    append_deletion_log(
        base_dir,
        order_dir,
        metadata,
        action="delete_order",
        reason=reason,
        deleted_input_docx_count=input_docx_count,
        deleted_output_exists=output_exists,
        now=now,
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
) -> dict[str, Any]:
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
        metadata = normalize_order_metadata(order_dir, persist=False, now=current)
        status = str(metadata.get("order_status") or metadata.get("status") or "")
        changed = False
        if status == "pending_payment":
            expires_at = parse_timestamp(metadata.get("expires_at")) or (
                parse_timestamp(metadata.get("created_at")) or current
            ) + PENDING_PAYMENT_RETENTION
            if current >= expires_at:
                deleted = delete_uploaded_sources(order_dir / "input")
                result["deleted_input_docx_count"] += len(deleted)
                metadata.update(
                    {
                        "status": "expired",
                        "order_status": "expired",
                        "input_docx_deleted": True,
                        "sources_deleted": True,
                        "deleted_at": timestamp_text(current),
                        "deletion_reason": "pending_payment_expired",
                    },
                )
                changed = True
        elif status in {"precheck_failed", "failed"}:
            deleted = delete_uploaded_sources(order_dir / "input")
            result["deleted_input_docx_count"] += len(deleted)
            if deleted or not metadata.get("input_docx_deleted"):
                metadata.update({"input_docx_deleted": True, "sources_deleted": True})
                changed = True
        elif status == "succeeded":
            deleted = delete_uploaded_sources(order_dir / "input")
            result["deleted_input_docx_count"] += len(deleted)
            report_expires_at = parse_timestamp(metadata.get("report_expires_at")) or (
                parse_timestamp(metadata.get("created_at")) or current
            ) + REPORT_RETENTION
            if current >= report_expires_at:
                delete_result = delete_local_order(
                    base_dir,
                    str(metadata.get("order_id") or order_dir.name),
                    reason="report_retention_expired",
                    now=current,
                )
                result["deleted_output_count"] += delete_result["deleted_output_count"]
                result["deletion_log_written"] = True
                result["cleaned_order_count"] += 1
                continue
            if deleted or not metadata.get("input_docx_deleted"):
                metadata.update({"input_docx_deleted": True, "sources_deleted": True})
                changed = True
        elif status == "processing":
            created_at = parse_timestamp(metadata.get("created_at")) or current
            if current - created_at >= PROCESSING_STALE_AFTER:
                metadata.update({"status": "stale_processing", "order_status": "stale_processing"})
                changed = True

        if changed:
            write_metadata(order_dir / "metadata.json", normalize_order_metadata(order_dir, metadata, now=current))
            result["cleaned_order_count"] += 1
    return result


def _task_queue_has_order(task_queue: LocalTaskQueue | None, order_id: str) -> bool:
    if task_queue is not None:
        return task_queue.has_active_or_queued(order_id)
    if DEFAULT_TASK_QUEUE is not None:
        return DEFAULT_TASK_QUEUE.has_active_or_queued(order_id)
    return False


def _maybe_mark_stale_processing(
    order_dir: Path,
    *,
    now: datetime | None = None,
    task_queue: LocalTaskQueue | None = None,
) -> dict[str, Any]:
    metadata = normalize_order_metadata(order_dir, persist=False, now=now)
    if metadata.get("order_status") != "processing":
        return metadata
    order_id = str(metadata.get("order_id") or order_dir.name)
    if _task_queue_has_order(task_queue, order_id):
        return metadata
    updated_at = parse_timestamp(metadata.get("updated_at")) or parse_timestamp(metadata.get("created_at")) or datetime.now()
    current = now or datetime.now()
    if current - updated_at < QUEUE_STALE_PROCESSING_AFTER:
        return metadata
    metadata.update(
        {
            "status": "failed_stale",
            "order_status": "failed_stale",
            "task_status": "failed",
            "error_message_safe": "上次处理可能中断，请重新上传或删除本地订单。",
        },
    )
    metadata["error_message_safe"] = "该订单处理状态可能已中断，请删除后重新上传。"
    write_metadata(order_dir / "metadata.json", metadata)
    _set_task_status(order_id, "failed", error_message_safe=metadata["error_message_safe"])
    append_task_event(
        order_dir.parent,
        order_id=order_id,
        event_type="task_stale_detected",
        order_status="failed_stale",
        task_status="failed",
        message_summary=metadata["error_message_safe"],
    )
    return metadata


def build_order_status_payload(order_dir: Path, *, task_queue: LocalTaskQueue | None = None) -> dict[str, Any]:
    metadata = _maybe_mark_stale_processing(order_dir, task_queue=task_queue)
    order_id = str(metadata.get("order_id") or order_dir.name)
    order_status = str(metadata.get("order_status") or metadata.get("status") or "unknown")
    task_status = get_task_status(order_id)
    if task_status == "unknown":
        task_status = str(metadata.get("task_status") or ("succeeded" if order_status == "succeeded" else "failed" if order_status in {"failed", "failed_stale"} else order_status))
    payload: dict[str, Any] = {
        "order_id": order_id,
        "order_status": order_status,
        "payment_status": str(metadata.get("payment_status") or "unknown"),
        "task_status": task_status,
        "created_at": metadata.get("created_at"),
        "updated_at": metadata.get("updated_at"),
        "input_docx_deleted": bool(metadata.get("input_docx_deleted") or metadata.get("sources_deleted")),
        "output_exists": bool(metadata.get("output_exists")),
        "delivery_pack_exists": bool(metadata.get("delivery_pack_exists")),
        "delivery_pack_docx_count": metadata.get("delivery_pack_docx_count"),
    }
    if metadata.get("error_message_safe"):
        payload["error_message"] = _safe_task_message(metadata.get("error_message_safe"))
    if order_status == "succeeded":
        payload.update(
            {
                "result_url": f"/runs/{html.escape(order_id)}/",
                "report_url": f"/runs/{html.escape(order_id)}/report.html",
                "delivery_pack_url": f"/runs/{html.escape(order_id)}/delivery_pack.zip",
            },
        )
    return payload


def _empty_queue_snapshot() -> dict[str, Any]:
    return {
        "worker_alive": False,
        "worker_started_at": None,
        "queue_size": 0,
        "active_order_id": None,
        "active_task_started_at": None,
        "active_task_status": None,
        "completed_task_count": 0,
        "failed_task_count": 0,
        "last_error_summary": None,
        "last_task_finished_at": None,
    }


def build_queue_status_payload(
    base_dir: Path = Path("local_runs"),
    *,
    task_queue: LocalTaskQueue | None = None,
) -> dict[str, Any]:
    queue_to_use = task_queue or DEFAULT_TASK_QUEUE
    snapshot = queue_to_use.get_snapshot() if queue_to_use is not None else _empty_queue_snapshot()
    summaries = list_order_summaries(base_dir, limit=1000, task_queue=queue_to_use)
    status_counts: dict[str, int] = {
        "processing": 0,
        "pending_payment": 0,
        "failed": 0,
        "succeeded": 0,
    }
    for item in summaries:
        status = str(item.get("order_status") or "")
        if status == "processing":
            status_counts["processing"] += 1
        elif status == "pending_payment":
            status_counts["pending_payment"] += 1
        elif status in {"failed", "failed_stale"}:
            status_counts["failed"] += 1
        elif status == "succeeded":
            status_counts["succeeded"] += 1
    payload = dict(snapshot)
    payload.update(
        {
            "orders_processing_count": status_counts["processing"],
            "orders_pending_payment_count": status_counts["pending_payment"],
            "orders_failed_count": status_counts["failed"],
            "orders_succeeded_count": status_counts["succeeded"],
        },
    )
    return payload


def _execute_local_trial_task(task: LocalTrialTask) -> str:
    workspace = task.workspace
    _set_task_status(workspace.order_id, "processing")
    _append_run_log(workspace, "processing", "后台任务开始运行 trial-run。")
    update_metadata(workspace.order_dir, task_status="processing")
    try:
        _execute_trial_for_workspace(workspace, cleanup_sources=task.cleanup_sources, runner=task.runner)
    except Exception as exc:  # _execute_trial_for_workspace has already written safe metadata/log details.
        _set_task_status(workspace.order_id, "failed", error_message_safe=_safe_task_message(str(exc)))
        _append_run_log(workspace, "failed", f"后台任务失败：{exc}")
        append_task_event(
            workspace.order_dir.parent,
            order_id=workspace.order_id,
            event_type="task_failed",
            order_status="failed",
            task_status="failed",
            message_summary=str(exc),
        )
        return "failed"
    _set_task_status(workspace.order_id, "succeeded")
    _append_run_log(workspace, "succeeded", "后台任务完成，报告和交付包已生成。")
    update_metadata(workspace.order_dir, task_status="succeeded")
    append_task_event(
        workspace.order_dir.parent,
        order_id=workspace.order_id,
        event_type="task_succeeded",
        order_status="succeeded",
        task_status="succeeded",
        message_summary="后台任务完成，报告和交付包已生成。",
    )
    return "succeeded"


def _execute_trial_for_workspace(
    workspace: LocalRunWorkspace,
    *,
    cleanup_sources: bool = True,
    runner: Any = None,
) -> dict[str, Any]:
    update_metadata(workspace.order_dir, status="processing", order_status="processing")
    try:
        trial_runner = runner or run_trial_run
        summary = trial_runner(
            thesis_path=workspace.thesis_path,
            reference_format_path=workspace.reference_format_path,
            out_dir=workspace.output_dir,
            strict=True,
        )
        delivery_pack = workspace.output_dir / "delivery_pack.zip"
        docx_count = count_docx_in_zip(delivery_pack)
        sources_deleted = False
        if cleanup_sources:
            delete_uploaded_sources(workspace.input_dir)
            sources_deleted = True
        metadata = update_metadata(
            workspace.order_dir,
            status="succeeded",
            order_status="succeeded",
            report_expires_at=(datetime.now() + REPORT_RETENTION).strftime(TIMESTAMP_FORMAT),
            output={
                "compare_report_dir": "output/compare_report",
                "report_html": "output/compare_report/report.html",
                "issues_xlsx": "output/compare_report/issues.xlsx",
                "delivery_pack": "output/delivery_pack.zip",
                "selfcheck_report": "output/selfcheck/selfcheck_report.md",
            },
            docx_in_delivery_pack_count=docx_count,
            delivery_pack_docx_count=docx_count,
            sources_deleted=sources_deleted,
            input_docx_deleted=sources_deleted,
            output_exists=True,
            task_status="succeeded",
            trial_run_ready=bool(summary.get("ready_for_trial_delivery")),
        )
        return metadata
    except Exception as exc:
        error_log = workspace.log_dir / "run.log"
        error_log.write_text(traceback.format_exc(), encoding="utf-8")
        sources_deleted = False
        if cleanup_sources:
            delete_uploaded_sources(workspace.input_dir)
            sources_deleted = True
        update_metadata(
            workspace.order_dir,
            status="failed",
            order_status="failed",
            payment_status="refund_eligible",
            error_message_safe=_safe_task_message(str(exc)),
            error_log="logs/run.log",
            sources_deleted=sources_deleted,
            input_docx_deleted=sources_deleted,
            task_status="failed",
        )
        raise


def run_trial_for_workspace(workspace: LocalRunWorkspace, *, cleanup_sources: bool = True) -> dict[str, Any]:
    precheck_workspace_roles(workspace, cleanup_sources=cleanup_sources)
    return _execute_trial_for_workspace(workspace, cleanup_sources=cleanup_sources)


def precheck_order_for_payment(workspace: LocalRunWorkspace) -> dict[str, Any]:
    try:
        precheck_workspace_roles(workspace, cleanup_sources=True)
    except RolePrecheckError:
        update_metadata(
            workspace.order_dir,
            status="precheck_failed",
            order_status="precheck_failed",
            payment_status="not_required",
        )
        raise
    return update_metadata(
        workspace.order_dir,
        status="pending_payment",
        order_status="pending_payment",
        payment_status="unpaid",
        payment_mode="mock",
        price_cny=MOCK_PRICE_CNY,
        expires_at=(datetime.now() + PENDING_PAYMENT_RETENTION).strftime(TIMESTAMP_FORMAT),
        sources_deleted=False,
        input_docx_deleted=False,
    )


def mock_pay_and_run_workspace(
    workspace: LocalRunWorkspace,
    *,
    cleanup_sources: bool = True,
    task_queue: LocalTaskQueue | None = None,
    runner: Any = None,
) -> dict[str, Any]:
    metadata = read_metadata(workspace.order_dir)
    status = str(metadata.get("order_status") or metadata.get("status") or "")
    if status == "succeeded":
        return metadata
    if status == "processing":
        append_task_event(
            workspace.order_dir.parent,
            order_id=workspace.order_id,
            event_type="task_duplicate_ignored",
            order_status="processing",
            task_status=str(metadata.get("task_status") or get_task_status(workspace.order_id) or "processing"),
            message_summary="订单已处于 processing，忽略重复模拟支付。",
        )
        return metadata
    if status == "failed":
        return metadata
    if status != "pending_payment":
        raise UploadValidationError("当前订单不在待支付状态，不能开始模拟支付。")

    event_id = uuid.uuid4().hex
    paid_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    append_payment_event(
        workspace.order_dir,
        {
            "event_id": event_id,
            "event_type": "mock_paid",
            "order_status": "mock_paid",
            "payment_status": "mock_paid",
            "price_cny": metadata.get("price_cny", MOCK_PRICE_CNY),
        },
    )
    update_metadata(
        workspace.order_dir,
        status="mock_paid",
        order_status="mock_paid",
        payment_status="mock_paid",
        paid_at=paid_at,
        payment_event_id=event_id,
    )
    queue_to_use = task_queue or get_default_task_queue()
    metadata = update_metadata(
        workspace.order_dir,
        status="processing",
        order_status="processing",
        payment_status="mock_paid",
        task_status="queued",
    )
    queue_to_use.enqueue(workspace, cleanup_sources=cleanup_sources, runner=runner or run_trial_run)
    return metadata


def precheck_workspace_roles(
    workspace: LocalRunWorkspace,
    *,
    cleanup_sources: bool = False,
) -> dict[str, Any]:
    try:
        result = ensure_docx_roles(workspace.thesis_path, workspace.reference_format_path)
    except DocxRolePrecheckError as exc:
        sources_deleted = False
        if cleanup_sources:
            delete_uploaded_sources(workspace.input_dir)
            sources_deleted = True
        update_metadata(
            workspace.order_dir,
            status="precheck_failed",
            order_status="precheck_failed",
            precheck_status="failed",
            thesis_role_guess=exc.result["thesis_role_guess"],
            thesis_role_confidence=exc.result["thesis_role_confidence"],
            reference_role_guess=exc.result["reference_role_guess"],
            reference_role_confidence=exc.result["reference_role_confidence"],
            precheck_reasons=exc.result["precheck_reasons"],
            role_signals=exc.result["role_signals"],
            error_message_safe=str(exc),
            sources_deleted=sources_deleted,
            input_docx_deleted=sources_deleted,
            payment_status="not_required",
        )
        raise RolePrecheckError(str(exc)) from exc
    metadata = update_metadata(
        workspace.order_dir,
        status="precheck_passed",
        order_status="precheck_passed",
        precheck_status="passed",
        thesis_role_guess=result["thesis_role_guess"],
        thesis_role_confidence=result["thesis_role_confidence"],
        reference_role_guess=result["reference_role_guess"],
        reference_role_confidence=result["reference_role_confidence"],
        precheck_reasons=result["precheck_reasons"],
        role_signals=result["role_signals"],
    )
    return metadata


class LocalWebHandler(BaseHTTPRequestHandler):
    base_dir = Path("local_runs")
    server_version = "thesis-doctor-local-web/1.0"

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_html(render_upload_page())
            return
        if parsed.path == "/orders":
            self._send_html(render_orders_page(self.base_dir, task_queue=DEFAULT_TASK_QUEUE))
            return
        if parsed.path == "/queue/status":
            self._send_json(build_queue_status_payload(self.base_dir, task_queue=DEFAULT_TASK_QUEUE))
            return
        if parsed.path == "/queue":
            self._send_html(render_queue_page(self.base_dir, task_queue=DEFAULT_TASK_QUEUE))
            return
        if parsed.path == "/favicon.ico":
            self._send_no_content()
            return
        if parsed.path.startswith("/runs/"):
            self._handle_run_get(parsed.path)
            return
        self._send_html_error(HTTPStatus.NOT_FOUND, "页面不存在", "页面不存在")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/run":
            self._handle_run_post()
            return
        if parsed.path == "/orders/cleanup":
            result = cleanup_expired_orders(self.base_dir)
            self._send_html(render_orders_page(self.base_dir, cleanup_result=result, task_queue=DEFAULT_TASK_QUEUE))
            return
        if parsed.path.startswith("/runs/") and parsed.path.endswith("/mock-pay"):
            self._handle_mock_payment(parsed.path)
            return
        if parsed.path.startswith("/runs/") and parsed.path.endswith("/delete"):
            self._handle_delete_order(parsed.path)
            return
        if parsed.path.startswith("/runs/") and parsed.path.endswith("/delete-sources"):
            self._handle_delete_sources(parsed.path)
            return
        self._send_html_error(HTTPStatus.NOT_FOUND, "页面不存在", "页面不存在")

    def log_message(self, format: str, *args: Any) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] local-web {self.address_string()} {format % args}")

    def _handle_run_post(self) -> None:
        try:
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise UploadValidationError("上传请求格式无法识别，请重新选择论文 docx 和参考格式 docx 后再试。") from exc
            if content_length <= 0:
                raise UploadValidationError("上传请求格式无法识别，请重新选择论文 docx 和参考格式 docx 后再试。")
            upload = parse_multipart_upload(
                self.headers.get("Content-Type", ""),
                self.rfile.read(content_length),
            )
            workspace = create_order_workspace(
                base_dir=self.base_dir,
                thesis_original_name=upload.thesis_filename,
                thesis_bytes=upload.thesis_bytes,
                reference_original_name=upload.reference_filename,
                reference_bytes=upload.reference_bytes,
            )
            try:
                precheck_order_for_payment(workspace)
            except RolePrecheckError:
                self._send_html(render_failure_page(workspace.order_id, read_metadata(workspace.order_dir)))
                return
            except Exception:
                self._send_html(render_failure_page(workspace.order_id, read_metadata(workspace.order_dir)))
                return
            self._redirect(f"/runs/{workspace.order_id}/")
        except UploadValidationError as exc:
            self._send_html(render_upload_page(error=str(exc)), status=HTTPStatus.BAD_REQUEST)
        except Exception:
            fallback_dir = self.base_dir / "local_web_errors"
            fallback_dir.mkdir(parents=True, exist_ok=True)
            (fallback_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.log").write_text(
                traceback.format_exc(),
                encoding="utf-8",
            )
            self._send_html(
                render_upload_page(error="本地服务处理上传时失败，详细错误已写入 local_runs/local_web_errors。"),
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_mock_payment(self, path: str) -> None:
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if len(parts) < 2:
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        order_id = parts[1]
        order_dir = self.base_dir / order_id
        if not order_dir.exists():
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        workspace = workspace_from_order_dir(order_dir)
        try:
            mock_pay_and_run_workspace(workspace, cleanup_sources=True)
        except UploadValidationError as exc:
            metadata = read_metadata(order_dir)
            metadata["error_message_safe"] = str(exc)
            self._send_html(render_failure_page(order_id, metadata), status=HTTPStatus.BAD_REQUEST)
            return
        except Exception:
            self._send_html(render_failure_page(order_id, read_metadata(order_dir)))
            return
        self._redirect(f"/runs/{order_id}/")

    def _handle_run_get(self, path: str) -> None:
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if len(parts) < 2:
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        order_id = parts[1]
        if not is_valid_order_id(order_id):
            self._send_html_error(HTTPStatus.BAD_REQUEST, "订单号无效", "订单号格式无效。")
            return
        order_dir = self.base_dir / order_id
        if not order_dir.exists():
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        if len(parts) == 3 and parts[2] == "status":
            self._send_json(build_order_status_payload(order_dir, task_queue=DEFAULT_TASK_QUEUE))
            return
        if len(parts) == 2:
            self._send_html(render_result_page(order_id, _maybe_mark_stale_processing(order_dir, task_queue=DEFAULT_TASK_QUEUE)))
            return

        metadata = _maybe_mark_stale_processing(order_dir, task_queue=DEFAULT_TASK_QUEUE)
        if metadata.get("status") != "succeeded" and metadata.get("order_status") != "succeeded":
            self._send_html_error(
                HTTPStatus.FORBIDDEN,
                "报告尚未生成",
                "报告尚未生成，模拟支付成功并检查完成后才能下载。",
            )
            return

        file_key = parts[2]
        file_map = {
            "report.html": order_dir / "output" / "compare_report" / "report.html",
            "issues.xlsx": order_dir / "output" / "compare_report" / "issues.xlsx",
            "delivery_pack.zip": order_dir / "output" / "delivery_pack.zip",
            "selfcheck_report.md": order_dir / "output" / "selfcheck" / "selfcheck_report.md",
        }
        target = file_map.get(file_key)
        if target is None or not target.exists():
            self._send_html_error(HTTPStatus.NOT_FOUND, "文件不存在", "文件不存在")
            return
        self._send_file(target, as_attachment=file_key != "report.html")

    def _handle_delete_sources(self, path: str) -> None:
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if len(parts) < 2:
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        order_id = parts[1]
        order_dir = self.base_dir / order_id
        if not order_dir.exists():
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        delete_uploaded_sources(order_dir / "input")
        update_metadata(order_dir, sources_deleted=True, input_docx_deleted=True)
        self._redirect(f"/runs/{order_id}/")

    def _handle_delete_order(self, path: str) -> None:
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if len(parts) < 2:
            self._send_html_error(HTTPStatus.NOT_FOUND, "运行记录不存在", "运行记录不存在")
            return
        try:
            delete_local_order(self.base_dir, parts[1], reason="manual_delete")
        except UploadValidationError as exc:
            self._send_html_error(HTTPStatus.BAD_REQUEST, "删除失败", str(exc))
            return
        self._redirect("/orders")

    def _send_html(self, body: str, *, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html_error(self, status: HTTPStatus, title: str, message: str) -> None:
        self._send_html(render_http_error_page(title, message), status=status)

    def _send_json(self, payload: dict[str, Any], *, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_no_content(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_file(self, path: Path, *, as_attachment: bool) -> None:
        data = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if as_attachment:
            safe_name = path.name.replace('"', "")
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()


def render_upload_page(error: str | None = None) -> str:
    error_html = f'<div class="error">{html.escape(error)}</div>' if error else ""
    return _page(
        title="论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>论文格式体检助手 本地版</h1>
          <p class="muted">仅在本机运行，默认地址为 <code>http://127.0.0.1:7860</code>。上传文件不会写入 private_inputs，也不会进入交付包。</p>
          <p><a href="/orders">查看历史检查记录</a></p>
          {error_html}
          <form action="/run" method="post" enctype="multipart/form-data">
            <div class="field">
              <label for="thesis_file">上传论文 docx</label>
              <input id="thesis_file" name="thesis_file" type="file" accept=".docx,.DOCX" required>
            </div>
            <div class="field">
              <label for="reference_file">上传参考格式 docx</label>
              <input id="reference_file" name="reference_file" type="file" accept=".docx,.DOCX" required>
            </div>
            <button type="submit">上传并预检</button>
          </form>
        </section>
        <section class="panel">
          <h2>检查状态</h2>
          <p>选择两份 Word 文件后点击“上传并预检”。预检通过后会进入本地模拟支付页；只有点击模拟支付后才会开始生成报告。</p>
        </section>
        <section class="panel">
          <h2>隐私说明</h2>
          <ul>
            <li>本地版只绑定 127.0.0.1，不默认开放公网访问。</li>
            <li>成功生成报告后，默认删除本次上传的原始 docx。</li>
            <li>metadata 只记录文件名、大小、时间、状态和输出路径，不保存论文正文。</li>
            <li>delivery_pack.zip 会检查 .docx 数量，正常应为 0。</li>
          </ul>
        </section>
        """,
    )


def _order_status_note(order_status: str) -> str:
    if order_status == "processing":
        return "正在后台生成报告"
    if order_status == "failed":
        return "检查失败，可查看失败原因或删除后重新上传"
    if order_status == "failed_stale":
        return "该订单处理状态可能已中断，请删除后重新上传"
    if order_status == "pending_payment":
        return "等待模拟支付"
    return ""


def render_orders_page(
    base_dir: Path = Path("local_runs"),
    *,
    cleanup_result: dict[str, Any] | None = None,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    summaries = list_order_summaries(base_dir, limit=20, task_queue=task_queue)
    cleanup_html = ""
    if cleanup_result is not None:
        cleanup_html = f"""
        <div class="notice">
          清理完成：清理了 <strong>{html.escape(str(cleanup_result.get("cleaned_order_count", 0)))}</strong> 个订单；
          删除 input docx <strong>{html.escape(str(cleanup_result.get("deleted_input_docx_count", 0)))}</strong> 个；
          删除 output <strong>{html.escape(str(cleanup_result.get("deleted_output_count", 0)))}</strong> 个；
          deletion log：<strong>{'已写入' if cleanup_result.get("deletion_log_written") else '未写入'}</strong>。
        </div>
        """
    rows = []
    for item in summaries:
        order_id = str(item["order_id"])
        result_link = f'<a href="/runs/{html.escape(order_id)}/">查看结果</a>'
        delete_form = f"""
          <form action="/runs/{html.escape(order_id)}/delete" method="post"
                onsubmit="return confirm('确认删除本次本地检查结果？删除后 report.html、issues.xlsx、delivery_pack.zip 将不可恢复。');">
            <button class="danger" type="submit">删除本地结果</button>
          </form>
        """
        rows.append(
            f"""
            <tr>
              <td><code>{html.escape(order_id)}</code></td>
              <td>{html.escape(str(item["created_at"]))}</td>
              <td>{html.escape(str(item["thesis_original_name"]))}</td>
              <td>{html.escape(str(item["reference_original_name"]))}</td>
              <td>{html.escape(str(item["order_status"]))}</td>
              <td>{html.escape(str(item["payment_status"]))}</td>
              <td><code>{html.escape(str(item["task_status"]))}</code></td>
              <td>{_yes_no(bool(item["entered_queue"]))}</td>
              <td>{_yes_no(bool(item["is_processing"]))}</td>
              <td>{_yes_no(bool(item["input_docx_deleted"]))}</td>
              <td>{_yes_no(bool(item["report_html_exists"]))}</td>
              <td>{_yes_no(bool(item["delivery_pack_exists"]))}</td>
              <td>{html.escape(_order_status_note(str(item["order_status"])))}</td>
              <td>{result_link}</td>
              <td>{delete_form}</td>
            </tr>
            """,
        )
    table_body = "\n".join(rows) if rows else '<tr><td colspan="15">暂无历史检查记录。</td></tr>'
    return _page(
        title="历史检查记录 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>历史检查记录</h1>
          <p class="muted">默认显示最近 20 条本地订单。页面只展示订单号、文件名和状态，不展示论文正文或本机绝对路径。</p>
          <div class="actions">
            <a href="/">返回首页</a>
            <a href="/queue">本地任务队列状态</a>
            <form action="/orders/cleanup" method="post">
              <button type="submit">清理过期订单</button>
            </form>
          </div>
          {cleanup_html}
        </section>
        <section class="panel wide">
          <table>
            <thead>
              <tr>
                <th>订单号</th>
                <th>创建时间</th>
                <th>原始论文文件名</th>
                <th>原始参考格式文件名</th>
                <th>订单状态</th>
                <th>支付状态</th>
                <th>task_status</th>
                <th>已进入队列</th>
                <th>正在处理</th>
                <th>原始 docx 已删除</th>
                <th>report.html</th>
                <th>delivery_pack.zip</th>
                <th>状态提示</th>
                <th>查看结果</th>
                <th>删除</th>
              </tr>
            </thead>
            <tbody>{table_body}</tbody>
          </table>
        </section>
        """,
    )


def render_queue_page(
    base_dir: Path = Path("local_runs"),
    *,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    payload = build_queue_status_payload(base_dir, task_queue=task_queue)
    summaries = list_order_summaries(base_dir, limit=50, task_queue=task_queue)
    processing_orders = [item for item in summaries if item["order_status"] == "processing"][:10]
    failed_orders = [item for item in summaries if item["order_status"] in {"failed", "failed_stale"}][:10]

    def order_rows(items: list[dict[str, Any]], empty_text: str) -> str:
        rows: list[str] = []
        for item in items:
            order_id = str(item["order_id"])
            rows.append(
                f"""
                <tr>
                  <td><code>{html.escape(order_id)}</code></td>
                  <td>{html.escape(str(item["created_at"]))}</td>
                  <td>{html.escape(str(item["order_status"]))}</td>
                  <td><code>{html.escape(str(item["task_status"]))}</code></td>
                  <td>{html.escape(_order_status_note(str(item["order_status"])))}</td>
                  <td><a href="/runs/{html.escape(order_id)}/">查看详情</a></td>
                </tr>
                """,
            )
        return "\n".join(rows) if rows else f'<tr><td colspan="6">{html.escape(empty_text)}</td></tr>'

    return _page(
        title="本地任务队列状态 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>本地任务队列状态</h1>
          <div class="actions">
            <a href="/">返回首页</a>
            <a href="/orders">查看历史订单</a>
            <form action="/orders/cleanup" method="post">
              <button type="submit">清理过期订单</button>
            </form>
          </div>
        </section>
        <section class="panel">
          <h2>队列快照</h2>
          <table>
            <tbody>
              <tr><th>worker 是否运行</th><td>{_yes_no(bool(payload["worker_alive"]))}</td></tr>
              <tr><th>worker 启动时间</th><td>{html.escape(str(payload.get("worker_started_at") or ""))}</td></tr>
              <tr><th>当前正在处理的订单</th><td>{html.escape(str(payload.get("active_order_id") or ""))}</td></tr>
              <tr><th>当前任务开始时间</th><td>{html.escape(str(payload.get("active_task_started_at") or ""))}</td></tr>
              <tr><th>当前任务状态</th><td>{html.escape(str(payload.get("active_task_status") or ""))}</td></tr>
              <tr><th>队列等待数量</th><td>{html.escape(str(payload["queue_size"]))}</td></tr>
              <tr><th>已完成任务数</th><td>{html.escape(str(payload["completed_task_count"]))}</td></tr>
              <tr><th>失败任务数</th><td>{html.escape(str(payload["failed_task_count"]))}</td></tr>
              <tr><th>最近错误摘要</th><td>{html.escape(str(payload.get("last_error_summary") or ""))}</td></tr>
              <tr><th>最近任务完成时间</th><td>{html.escape(str(payload.get("last_task_finished_at") or ""))}</td></tr>
            </tbody>
          </table>
        </section>
        <section class="panel">
          <h2>订单计数</h2>
          <table>
            <tbody>
              <tr><th>processing</th><td>{html.escape(str(payload["orders_processing_count"]))}</td></tr>
              <tr><th>pending_payment</th><td>{html.escape(str(payload["orders_pending_payment_count"]))}</td></tr>
              <tr><th>failed</th><td>{html.escape(str(payload["orders_failed_count"]))}</td></tr>
              <tr><th>succeeded</th><td>{html.escape(str(payload["orders_succeeded_count"]))}</td></tr>
            </tbody>
          </table>
        </section>
        <section class="panel wide">
          <h2>最近 processing 订单</h2>
          <table>
            <thead><tr><th>订单号</th><th>创建时间</th><th>order_status</th><th>task_status</th><th>提示</th><th>入口</th></tr></thead>
            <tbody>{order_rows(processing_orders, "暂无 processing 订单。")}</tbody>
          </table>
        </section>
        <section class="panel wide">
          <h2>最近 failed 订单</h2>
          <table>
            <thead><tr><th>订单号</th><th>创建时间</th><th>order_status</th><th>task_status</th><th>提示</th><th>入口</th></tr></thead>
            <tbody>{order_rows(failed_orders, "暂无 failed 订单。")}</tbody>
          </table>
        </section>
        """,
    )


ORDER_STATUS_LABELS = {
    "pending_payment": "等待支付",
    "mock_paid": "已模拟支付",
    "processing": "处理中",
    "succeeded": "检查成功",
    "failed": "检查失败",
    "precheck_failed": "预检失败",
    "expired": "已过期",
    "deleted": "已删除",
    "failed_stale": "处理中断",
    "precheck_passed": "预检通过",
    "uploaded": "已上传",
    "unknown": "未知",
}

PAYMENT_STATUS_LABELS = {
    "unpaid": "未支付",
    "mock_paid": "已模拟支付",
    "not_required": "无需支付",
    "refund_eligible": "可退款",
    "unknown": "未知",
}

TASK_STATUS_LABELS = {
    "queued": "排队中",
    "processing": "处理中",
    "succeeded": "已完成",
    "failed": "失败",
    "precheck_failed": "预检失败",
    "pending_payment": "等待支付",
    "failed_stale": "处理中断",
    "unknown": "未知",
}


def _status_label(mapping: dict[str, str], status: object) -> str:
    raw_status = str(status or "unknown")
    return mapping.get(raw_status, raw_status)


def _badge_class(status: object) -> str:
    raw_status = str(status or "unknown")
    if raw_status in {"succeeded", "precheck_passed"}:
        return "badge-success"
    if raw_status in {"failed", "precheck_failed", "failed_stale", "expired", "deleted"}:
        return "badge-error"
    if raw_status in {"pending_payment", "queued", "mock_paid"}:
        return "badge-warning"
    if raw_status in {"processing", "uploaded"}:
        return "badge-info"
    return "badge-muted"


def _badge(label: str, status: object) -> str:
    return f'<span class="badge {_badge_class(status)}">{html.escape(label)}</span>'


def _detail_item(label: str, value: object) -> str:
    return f"""
      <div class="detail-item">
        <span class="field-label">{html.escape(label)}</span>
        <span class="field-value">{html.escape(str(value))}</span>
      </div>
    """


def _metric_card(label: str, value: object, *, status: object = "unknown") -> str:
    return f"""
      <div class="metric-card">
        <span class="field-label">{html.escape(label)}</span>
        <strong class="field-value">{html.escape(str(value))}</strong>
        {_badge(_status_label(TASK_STATUS_LABELS, status), status) if status != "unknown" else ""}
      </div>
    """


def _order_card(item: dict[str, Any]) -> str:
    order_id = str(item["order_id"])
    order_status = str(item["order_status"])
    payment_status = str(item["payment_status"])
    task_status = str(item["task_status"])
    order_note = _order_status_note(order_status)
    report_exists = bool(item["report_html_exists"])
    delivery_exists = bool(item["delivery_pack_exists"])
    can_download = order_status == "succeeded"
    report_link = (
        f'<a class="button-link secondary" href="/runs/{html.escape(order_id)}/report.html" target="_blank">查看报告</a>'
        if can_download and report_exists
        else ""
    )
    delivery_link = (
        f'<a class="button-link secondary" href="/runs/{html.escape(order_id)}/delivery_pack.zip">下载交付包</a>'
        if can_download and delivery_exists
        else ""
    )
    delete_form = f"""
      <form action="/runs/{html.escape(order_id)}/delete" method="post"
            onsubmit="return confirm('确认删除本次本地检查结果？删除后 report.html、issues.xlsx、delivery_pack.zip 将不可恢复。');">
        <button class="danger" type="submit">删除本地结果</button>
      </form>
    """
    return f"""
      <article class="order-card order-card-{html.escape(order_status.replace("_", "-"))}">
        <div class="order-card-header">
          <div class="order-title">
            <code class="order-id">{html.escape(order_id)}</code>
            <div class="order-date">创建时间：{html.escape(str(item["created_at"]))}</div>
          </div>
          {_badge(_status_label(ORDER_STATUS_LABELS, order_status), order_status)}
        </div>
        <div class="file-grid">
          <div class="file-item">
            <span class="field-label">论文文件名</span>
            <span class="file-name" title="{html.escape(str(item["thesis_original_name"]))}">{html.escape(str(item["thesis_original_name"]))}</span>
          </div>
          <div class="file-item">
            <span class="field-label">参考格式文件名</span>
            <span class="file-name" title="{html.escape(str(item["reference_original_name"]))}">{html.escape(str(item["reference_original_name"]))}</span>
          </div>
        </div>
        <div class="status-grid">
          {_detail_item("当前状态", _status_label(ORDER_STATUS_LABELS, order_status))}
          {_detail_item("可查看报告", "是" if can_download and report_exists else "否")}
          {_detail_item("原文已删除", _yes_no(bool(item["input_docx_deleted"])))}
        </div>
        {f'<p class="status-note">{html.escape(order_note)}</p>' if order_note else ""}
        <div class="order-actions">
          <a class="button-link" href="/runs/{html.escape(order_id)}/">查看详情</a>
          {report_link}
          {delivery_link}
          {delete_form}
        </div>
        <details>
          <summary>查看技术状态</summary>
          <div class="details-grid">
            {_detail_item("order_status", f"{order_status} / {_status_label(ORDER_STATUS_LABELS, order_status)}")}
            {_detail_item("payment_status", f"{payment_status} / {_status_label(PAYMENT_STATUS_LABELS, payment_status)}")}
            {_detail_item("task_status", f"{task_status} / {_status_label(TASK_STATUS_LABELS, task_status)}")}
            {_detail_item("已进入队列", _yes_no(bool(item["entered_queue"])))}
            {_detail_item("正在处理", _yes_no(bool(item["is_processing"])))}
            {_detail_item("delivery_pack_docx_count", item["delivery_pack_docx_count"])}
            {_detail_item("metadata 状态", order_status)}
            {_detail_item("report.html", _yes_no(report_exists))}
            {_detail_item("delivery_pack.zip", _yes_no(delivery_exists))}
          </div>
        </details>
      </article>
    """


def render_orders_page(
    base_dir: Path = Path("local_runs"),
    *,
    cleanup_result: dict[str, Any] | None = None,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    summaries = list_order_summaries(base_dir, limit=20, task_queue=task_queue)
    cleanup_html = ""
    if cleanup_result is not None:
        cleanup_html = f"""
        <div class="notice">
          清理完成：清理了 <strong>{html.escape(str(cleanup_result.get("cleaned_order_count", 0)))}</strong> 个订单；
          删除 input docx <strong>{html.escape(str(cleanup_result.get("deleted_input_docx_count", 0)))}</strong> 个；
          删除 output <strong>{html.escape(str(cleanup_result.get("deleted_output_count", 0)))}</strong> 个；
          deletion log：<strong>{"已写入" if cleanup_result.get("deletion_log_written") else "未写入"}</strong>。
        </div>
        """
    cards = "\n".join(_order_card(item) for item in summaries)
    if not cards:
        cards = '<div class="notice">暂无历史检查记录。</div>'
    return _page(
        title="历史检查记录 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>历史检查记录</h1>
          <p class="muted">默认显示最近 20 条本地订单。普通视图只展示订单号、文件名、当前状态和可用操作；技术状态放在折叠区，不展示论文正文或本机绝对路径。</p>
          <div class="actions">
            <a class="button-link secondary" href="/">返回首页</a>
            <a class="button-link secondary" href="/queue">本地任务队列状态</a>
            <form action="/orders/cleanup" method="post">
              <button type="submit">清理过期订单</button>
            </form>
          </div>
          {cleanup_html}
        </section>
        <section class="card-list">
          {cards}
        </section>
        """,
    )


def _queue_order_card(item: dict[str, Any]) -> str:
    order_id = str(item["order_id"])
    order_status = str(item["order_status"])
    task_status = str(item["task_status"])
    note = _order_status_note(order_status)
    return f"""
      <article class="queue-card">
        <div class="queue-card-header">
          <div>
            <code class="order-id">{html.escape(order_id)}</code>
            <div class="order-date">创建时间：{html.escape(str(item["created_at"]))}</div>
          </div>
          {_badge(_status_label(ORDER_STATUS_LABELS, order_status), order_status)}
        </div>
        <div class="details-grid">
          {_detail_item("order_status", f"{order_status} / {_status_label(ORDER_STATUS_LABELS, order_status)}")}
          {_detail_item("task_status", f"{task_status} / {_status_label(TASK_STATUS_LABELS, task_status)}")}
          {_detail_item("状态提示", note or "无")}
        </div>
        <div class="order-actions">
          <a class="button-link secondary" href="/runs/{html.escape(order_id)}/">查看详情</a>
        </div>
      </article>
    """


def _queue_order_list(items: list[dict[str, Any]], empty_text: str) -> str:
    if not items:
        return f'<div class="notice">{html.escape(empty_text)}</div>'
    return '<div class="card-list">' + "\n".join(_queue_order_card(item) for item in items) + "</div>"


def render_queue_page(
    base_dir: Path = Path("local_runs"),
    *,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    payload = build_queue_status_payload(base_dir, task_queue=task_queue)
    summaries = list_order_summaries(base_dir, limit=50, task_queue=task_queue)
    processing_orders = [item for item in summaries if item["order_status"] == "processing"][:10]
    failed_orders = [item for item in summaries if item["order_status"] in {"failed", "failed_stale"}][:10]
    worker_status = "processing" if payload.get("worker_alive") else "unknown"
    active_order_id = payload.get("active_order_id") or "无"
    last_error = payload.get("last_error_summary") or "无"
    return _page(
        title="本地任务队列状态 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>本地任务队列状态</h1>
          <div class="actions">
            <a class="button-link secondary" href="/">返回首页</a>
            <a class="button-link secondary" href="/orders">查看历史订单</a>
            <form action="/orders/cleanup" method="post">
              <button type="submit">清理过期订单</button>
            </form>
          </div>
        </section>
        <section class="panel">
          <h2>队列快照</h2>
          <div class="metric-grid">
            {_metric_card("worker 是否运行", _yes_no(bool(payload.get("worker_alive"))), status=worker_status)}
            {_metric_card("当前处理订单", active_order_id)}
            {_metric_card("队列等待数量", payload.get("queue_size", 0))}
            {_metric_card("当前任务状态", payload.get("active_task_status") or "无", status=payload.get("active_task_status") or "unknown")}
            {_metric_card("已完成任务数", payload.get("completed_task_count", 0), status="succeeded")}
            {_metric_card("失败任务数", payload.get("failed_task_count", 0), status="failed" if payload.get("failed_task_count") else "unknown")}
            {_metric_card("processing 订单", payload.get("orders_processing_count", 0), status="processing")}
            {_metric_card("succeeded 订单", payload.get("orders_succeeded_count", 0), status="succeeded")}
          </div>
          <div class="details-grid">
            {_detail_item("worker_started_at", payload.get("worker_started_at") or "无")}
            {_detail_item("active_task_started_at", payload.get("active_task_started_at") or "无")}
            {_detail_item("last_task_finished_at", payload.get("last_task_finished_at") or "无")}
            {_detail_item("最近错误摘要", last_error)}
            {_detail_item("pending_payment 订单", payload.get("orders_pending_payment_count", 0))}
            {_detail_item("failed 订单", payload.get("orders_failed_count", 0))}
          </div>
        </section>
        <section class="panel">
          <h2>最近 processing 订单</h2>
          {_queue_order_list(processing_orders, "暂无 processing 订单。")}
        </section>
        <section class="panel">
          <h2>最近 failed 订单</h2>
          {_queue_order_list(failed_orders, "暂无 failed 订单。")}
        </section>
        """,
    )


def render_result_page(order_id: str, metadata: dict[str, Any]) -> str:
    metadata = normalize_order_metadata(Path("local_runs") / order_id, metadata, persist=False)
    status = str(metadata.get("order_status") or metadata.get("status") or "unknown")
    status_label = _status_label(ORDER_STATUS_LABELS, status)
    docx_count = metadata.get("delivery_pack_docx_count")
    sources_deleted = "是" if metadata.get("input_docx_deleted") else "否"
    if status in {"failed", "failed_stale", "precheck_failed"}:
        return render_failure_page(order_id, metadata)
    if status == "expired":
        return render_expired_page(order_id, metadata)
    if status in {"pending_payment", "precheck_passed"}:
        return render_pending_payment_page(order_id, metadata)
    if status in {"mock_paid", "processing", "uploaded", "stale_processing"}:
        return render_processing_page(order_id, metadata)
    return _page(
        title="检查成功 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>检查成功</h1>
          <p>检查状态：<strong>{html.escape(status_label)}</strong> <span class="muted">({html.escape(str(status))})</span></p>
          <p>本次运行目录：<code>local_runs/{html.escape(order_id)}</code></p>
          <p>原始上传 docx 是否已删除：<strong>{sources_deleted}</strong></p>
          <p>delivery_pack.zip 中 .docx 数量：<strong>{html.escape(str(docx_count))}</strong></p>
        </section>
        <section class="panel">
          <h2>结果入口</h2>
          <div class="links">
            <a class="button-link secondary" href="/runs/{html.escape(order_id)}/report.html" target="_blank">查看 report.html</a>
            <a class="button-link secondary" href="/runs/{html.escape(order_id)}/issues.xlsx">下载 issues.xlsx</a>
            <a class="button-link secondary" href="/runs/{html.escape(order_id)}/delivery_pack.zip">下载 delivery_pack.zip</a>
            <a class="button-link secondary" href="/runs/{html.escape(order_id)}/selfcheck_report.md" target="_blank">查看 selfcheck_report.md</a>
          </div>
        </section>
        <section class="panel">
          <h2>清理</h2>
          <form action="/runs/{html.escape(order_id)}/delete-sources" method="post">
            <button type="submit">删除本次上传原文</button>
          </form>
          <p class="muted">成功生成报告后系统已默认删除 input 目录中的原始 docx。这个按钮用于再次确认清理。</p>
        </section>
        """,
    )


def render_pending_payment_page(order_id: str, metadata: dict[str, Any]) -> str:
    thesis_name = metadata.get("thesis", {}).get("original_name", "未记录")
    reference_name = metadata.get("reference_format", {}).get("original_name", "未记录")
    price = metadata.get("price_cny", MOCK_PRICE_CNY)
    precheck_status = metadata.get("precheck_status", "passed")
    expires_at = metadata.get("expires_at") or "创建后 24 小时"
    return _page(
        title="预检通过，等待支付 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>预检通过，等待模拟支付</h1>
          <p>本次运行目录：<code>local_runs/{html.escape(order_id)}</code></p>
          <p>论文文件：<strong>{html.escape(str(thesis_name))}</strong></p>
          <p>参考格式：<strong>{html.escape(str(reference_name))}</strong></p>
          <p>预检状态：<strong>{html.escape(str(precheck_status))}</strong></p>
          <p>本地模拟价格：<strong>{html.escape(str(price))} 元</strong></p>
          <p>该订单将在 <strong>{html.escape(str(expires_at))}</strong> 后过期；超过待支付保留时间会删除原始上传文件。</p>
        </section>
        <section class="panel">
          <h2>模拟支付</h2>
          <p class="muted">本地版仅模拟支付流程，不会产生真实扣费。上线后，该步骤会替换为微信支付。</p>
          <form action="/runs/{html.escape(order_id)}/mock-pay" method="post">
            <button type="submit">模拟支付成功并开始检查</button>
          </form>
        </section>
        <section class="panel">
          <h2>隐私说明</h2>
          <p>待支付阶段会暂时保留本次上传的两份 docx，用于模拟支付后生成报告；检查成功或失败后会按策略删除原始上传文件。</p>
        </section>
        """,
    )


def render_expired_page(order_id: str, metadata: dict[str, Any]) -> str:
    return _page(
        title="订单已过期 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>订单已过期</h1>
          <p>本次运行目录：<code>local_runs/{html.escape(order_id)}</code></p>
          <p>原始上传文件已删除。</p>
          <div class="error">该订单已超过待支付保留时间，原始上传文件已删除。请重新上传后生成报告。</div>
          <p><a href="/">返回重新上传</a></p>
        </section>
        """,
    )


def render_processing_page(order_id: str, metadata: dict[str, Any]) -> str:
    status = metadata.get("order_status") or metadata.get("status") or "processing"
    status_label = _status_label(ORDER_STATUS_LABELS, status)
    stale_note = ""
    if status == "stale_processing":
        stale_note = '<div class="notice">该订单处理时间较久，已标记为 stale_processing。请查看本地日志后决定是否重新上传。</div>'
    polling_script = f"""
          <p id="task-status-line" class="muted">正在读取任务状态...</p>
          <script>
            const statusLine = document.getElementById("task-status-line");
            async function refreshOrderStatus() {{
              try {{
                const response = await fetch("/runs/{html.escape(order_id)}/status", {{ cache: "no-store" }});
                if (!response.ok) {{
                  statusLine.textContent = "状态读取失败，请稍后刷新本页。";
                  return;
                }}
                const data = await response.json();
                statusLine.textContent = "当前任务状态：" + data.task_status;
                if (data.order_status === "succeeded" || data.order_status === "failed" || data.order_status === "failed_stale") {{
                  window.location.reload();
                }}
              }} catch (error) {{
                statusLine.textContent = "状态读取失败，请稍后刷新本页。";
              }}
            }}
            refreshOrderStatus();
            setInterval(refreshOrderStatus, 2000);
          </script>
    """
    return _page(
        title="正在生成报告 - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>正在生成报告</h1>
          <p>当前状态：<strong>{html.escape(status_label)}</strong> <span class="muted">({html.escape(str(status))})</span></p>
          <p>本次运行目录：<code>local_runs/{html.escape(order_id)}</code></p>
          <p>正在生成报告，请勿关闭页面。论文较大或图表较多时可能需要几十秒到数分钟。</p>
          <p>你也可以稍后从历史检查记录重新进入本订单。</p>
          {stale_note}
          {polling_script}
        </section>
        """,
    )


def render_failure_page(order_id: str, metadata: dict[str, Any]) -> str:
    message = metadata.get("error_message_safe") or "检查失败，请确认上传的是有效 docx 文件。"
    heading = "预检失败" if metadata.get("order_status") == "precheck_failed" or metadata.get("status") == "precheck_failed" else "检查失败"
    payment_note = ""
    if metadata.get("payment_status") == "refund_eligible":
        payment_note = "<p>检查失败，本次模拟支付不应消耗次数。真实上线后应自动退款或返还检查次数。</p>"
    deleted_note = "<p>原始上传文件已删除。</p>" if metadata.get("input_docx_deleted") or metadata.get("sources_deleted") else ""
    recovery_note = ""
    if metadata.get("input_docx_deleted") or metadata.get("sources_deleted"):
        recovery_note = '<div class="notice">请重新上传文件后重新生成报告。</div>'
    if str(metadata.get("order_status") or metadata.get("status")) == "failed_stale":
        recovery_note = '<div class="notice">该订单处理状态可能已中断，请删除后重新上传。</div>'
    return _page(
        title=f"{heading} - 论文格式体检助手 本地版",
        content=f"""
        <section class="panel">
          <h1>{heading}</h1>
          <p>本次运行目录：<code>local_runs/{html.escape(order_id)}</code></p>
          <div class="error">{html.escape(str(message))}</div>
          {payment_note}
          {deleted_note}
          {recovery_note}
          <p>请确认第一个文件上传论文正文，第二个文件上传学校/学院参考格式要求。</p>
          <p>普通页面不展示长 traceback。若是程序异常，详细错误会写入本地日志：<code>local_runs/{html.escape(order_id)}/logs/run.log</code></p>
          <form action="/runs/{html.escape(order_id)}/delete" method="post"
                onsubmit="return confirm('确认删除本次本地检查结果？删除后 report.html、issues.xlsx、delivery_pack.zip 将不可恢复。');">
            <button class="danger" type="submit">删除本地结果</button>
          </form>
          <form action="/runs/{html.escape(order_id)}/delete-sources" method="post">
            <button type="submit">删除本次上传原文</button>
          </form>
          <p><a href="/">返回重新上传</a></p>
        </section>
        """,
    )


def _yes_no(value: bool) -> str:
    return "是" if value else "否"


def render_http_error_page(title: str, message: str) -> str:
    return _page(
        title=title,
        content=f"""
        <section class="panel">
          <h1>{html.escape(title)}</h1>
          <div class="error">{html.escape(message)}</div>
          <p><a href="/">返回首页</a></p>
        </section>
        """,
    )


def _page(*, title: str, content: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    :root {{ color-scheme: light; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: "Microsoft YaHei", Arial, sans-serif; background: #f6f7f9; color: #20242a; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 28px 18px 48px; }}
    .panel {{ background: #fff; border: 1px solid #e3e6eb; border-radius: 8px; padding: 20px; margin: 0 0 16px; }}
    h1 {{ margin: 0 0 12px; font-size: 28px; line-height: 1.25; }}
    h2 {{ margin: 0 0 12px; font-size: 20px; line-height: 1.35; }}
    h3 {{ margin: 0 0 8px; font-size: 16px; line-height: 1.4; }}
    .muted {{ color: #606875; }}
    .field {{ margin: 16px 0; }}
    label {{ display: block; font-weight: 700; margin-bottom: 8px; }}
    input[type=file] {{ display: block; width: 100%; padding: 12px; border: 1px dashed #aab2c0; border-radius: 6px; background: #fbfcfe; }}
    button, .button-link {{ display: inline-flex; align-items: center; justify-content: center; min-height: 40px; border: 0; border-radius: 6px; padding: 10px 14px; background: #1264d8; color: #fff; font-size: 14px; line-height: 1.25; text-decoration: none; cursor: pointer; white-space: nowrap; }}
    button:hover {{ background: #0f55b8; }}
    .button-link:hover {{ background: #0f55b8; color: #fff; }}
    button.secondary, .button-link.secondary {{ border: 1px solid #c8d3e2; background: #fff; color: #17406f; }}
    button.secondary:hover, .button-link.secondary:hover {{ background: #f1f5fb; color: #17406f; }}
    button.danger, .button-link.danger {{ background: #b42318; color: #fff; }}
    button.danger:hover {{ background: #8f1c14; }}
    .error {{ border: 1px solid #f0b7b7; background: #fff3f3; color: #9d1c1c; border-radius: 6px; padding: 12px; margin: 12px 0; }}
    .notice {{ border: 1px solid #b6d6ff; background: #f3f8ff; color: #17406f; border-radius: 6px; padding: 12px; margin: 12px 0; }}
    .actions {{ display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }}
    .links {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .links a {{ display: inline-block; border: 1px solid #1264d8; color: #1264d8; text-decoration: none; border-radius: 6px; padding: 9px 12px; background: #f7fbff; }}
    .card-list {{ display: grid; gap: 14px; }}
    .order-card, .queue-card, .metric-card {{ background: #fff; border: 1px solid #e0e5ec; border-radius: 8px; padding: 16px; }}
    .order-card-header, .queue-card-header {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; margin-bottom: 12px; }}
    .order-title {{ min-width: 0; }}
    .order-id {{ display: inline-block; max-width: 100%; overflow-wrap: anywhere; font-family: Consolas, "Courier New", monospace; font-size: 13px; }}
    .order-date {{ margin-top: 4px; color: #606875; font-size: 13px; }}
    .file-grid, .status-grid, .details-grid, .metric-grid {{ display: grid; gap: 10px; }}
    .file-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 10px 0; }}
    .status-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 12px 0; }}
    .details-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 10px; }}
    .metric-grid {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
    .file-item, .status-item, .detail-item {{ min-width: 0; border: 1px solid #edf0f4; border-radius: 6px; padding: 10px; background: #fbfcfe; }}
    .field-label {{ display: block; margin-bottom: 4px; color: #606875; font-size: 12px; }}
    .file-name, .field-value {{ display: block; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .status-note {{ margin: 8px 0 0; color: #4b5563; }}
    .badge {{ display: inline-flex; align-items: center; border-radius: 999px; padding: 5px 10px; font-size: 13px; font-weight: 700; white-space: nowrap; }}
    .badge-success {{ background: #e9f7ef; color: #17633a; }}
    .badge-warning {{ background: #fff6db; color: #755200; }}
    .badge-error {{ background: #fff0f0; color: #9d1c1c; }}
    .badge-info {{ background: #edf6ff; color: #17406f; }}
    .badge-muted {{ background: #eef1f5; color: #4b5563; }}
    .order-actions {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; }}
    .order-actions form, .actions form {{ margin: 0; }}
    details {{ margin-top: 12px; border-top: 1px solid #eef1f5; padding-top: 10px; }}
    summary {{ cursor: pointer; color: #17406f; font-weight: 700; }}
    .table-wrap {{ width: 100%; overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th, td {{ border-bottom: 1px solid #e3e6eb; padding: 10px 8px; text-align: left; vertical-align: top; }}
    th {{ background: #f3f5f8; font-weight: 700; }}
    td form {{ margin: 0; }}
    code {{ background: #eef1f5; padding: 2px 5px; border-radius: 4px; overflow-wrap: anywhere; }}
    @media (max-width: 760px) {{
      main {{ padding: 18px 12px 36px; }}
      .panel {{ padding: 16px; }}
      .order-card-header, .queue-card-header {{ display: block; }}
      .file-grid, .status-grid, .details-grid, .metric-grid {{ grid-template-columns: 1fr; }}
      button, .button-link {{ width: 100%; white-space: normal; }}
      .actions, .order-actions {{ align-items: stretch; }}
    }}
  </style>
</head>
<body>
  <main>
    {content}
  </main>
</body>
</html>"""


# Day46 service-boundary adapters. Keep the old local_web public function
# names so existing tests and routes continue to work while business logic
# moves into smaller local_* modules.
def list_order_summaries(
    base_dir: Path = Path("local_runs"),
    *,
    limit: int = 20,
    task_queue: LocalTaskQueue | None = None,
) -> list[dict[str, Any]]:
    storage = storage_from_base_dir(base_dir)
    return _local_order_store.list_order_summaries(
        base_dir,
        limit=limit,
        task_status_lookup=get_task_status,
        stale_processing_marker=lambda order_dir: _maybe_mark_stale_processing(order_dir, task_queue=task_queue),
        storage=storage,
    )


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
) -> Path:
    storage = storage_from_base_dir(base_dir)
    return _local_cleanup.append_deletion_log(
        base_dir,
        order_dir,
        metadata,
        action=action,
        reason=reason,
        deleted_input_docx_count=deleted_input_docx_count,
        deleted_output_exists=deleted_output_exists,
        now=now,
        storage=storage,
    )


def _resolve_order_dir_for_delete(base_dir: Path, order_id: str) -> Path:
    return _local_cleanup.resolve_order_dir_for_delete(
        base_dir,
        order_id,
        error_factory=UploadValidationError,
        storage=storage_from_base_dir(base_dir),
    )


def delete_local_order(
    base_dir: Path,
    order_id: str,
    *,
    reason: str = "manual_delete",
    now: datetime | None = None,
) -> dict[str, Any]:
    return _local_cleanup.delete_local_order(
        base_dir,
        order_id,
        reason=reason,
        now=now,
        error_factory=UploadValidationError,
        storage=storage_from_base_dir(base_dir),
    )


def cleanup_expired_orders(
    base_dir: Path = Path("local_runs"),
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    return _local_cleanup.cleanup_expired_orders(
        base_dir,
        now=now,
        error_factory=UploadValidationError,
        storage=storage_from_base_dir(base_dir),
    )


def _empty_queue_snapshot() -> dict[str, Any]:
    return _local_task_queue.empty_queue_snapshot()


def render_orders_page(
    base_dir: Path = Path("local_runs"),
    *,
    cleanup_result: dict[str, Any] | None = None,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    return _local_web_views.render_orders_page(
        base_dir,
        cleanup_result=cleanup_result,
        task_queue=task_queue,
        summary_loader=list_order_summaries,
    )


def render_queue_page(
    base_dir: Path = Path("local_runs"),
    *,
    task_queue: LocalTaskQueue | None = None,
) -> str:
    return _local_web_views.render_queue_page(
        base_dir,
        task_queue=task_queue,
        summary_loader=list_order_summaries,
        queue_status_loader=build_queue_status_payload,
    )


def run_local_web(
    *,
    host: str = LOCAL_WEB_HOST,
    port: int = LOCAL_WEB_PORT,
    base_dir: Path = Path("local_runs"),
) -> None:
    if host != "127.0.0.1":
        raise ValueError("local-web 默认只允许绑定 127.0.0.1。")
    base_dir.mkdir(parents=True, exist_ok=True)

    class Handler(LocalWebHandler):
        pass

    Handler.base_dir = base_dir
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"论文格式体检助手 本地版已启动：http://{host}:{port}")
    print("按 Ctrl+C 停止服务。")
    server.serve_forever()
