from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from thesis_doctor import local_order_store
from thesis_doctor.local_storage import LocalRunStorage, storage_from_base_dir


TASK_EVENTS_DIRNAME = "_task_events"
ABSOLUTE_PATH_PATTERN = re.compile(r"(?:[A-Za-z]:\\[^\s<>'\"]+|/[^\s<>'\"]+)")
BODY_MARKER_PATTERN = re.compile(r"DAY\d+_BODY_MARKER_[A-Z0-9_]+")


def safe_task_message(message: Any, *, limit: int = 180) -> str:
    text = str(message or "").replace("\r", " ").replace("\n", " ").strip()
    text = ABSOLUTE_PATH_PATTERN.sub("[local path]", text)
    text = BODY_MARKER_PATTERN.sub("[body marker]", text)
    return text[:limit]


def append_task_event(
    base_dir: Path,
    *,
    order_id: str,
    event_type: str,
    order_status: str,
    task_status: str,
    message_summary: str = "",
    now: datetime | None = None,
    storage: LocalRunStorage | None = None,
) -> Path:
    storage = storage or storage_from_base_dir(base_dir)
    event_dir = storage.task_events_dir()
    event_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": local_order_store.timestamp_text(now),
        "order_id": order_id,
        "event_type": event_type,
        "order_status": order_status,
        "task_status": task_status,
        "message_summary": safe_task_message(message_summary),
    }
    event_path = storage.task_events_path()
    with event_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return event_path


def empty_queue_snapshot() -> dict[str, Any]:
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


def __getattr__(name: str) -> Any:
    if name in {"LocalTaskQueue", "LocalTrialTask"}:
        from thesis_doctor import local_web

        return getattr(local_web, name)
    raise AttributeError(name)
