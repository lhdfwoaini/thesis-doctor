from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from thesis_doctor import local_order_store
from thesis_doctor.local_storage import LocalRunStorage, storage_from_order_dir


MOCK_PRICE_CNY = 19.9


def append_payment_event(
    order_dir: Path,
    event: dict[str, Any],
    *,
    storage: LocalRunStorage | None = None,
) -> list[dict[str, Any]]:
    storage = storage or storage_from_order_dir(order_dir)
    events_path = (
        storage.payment_events_path(order_dir.name)
        if local_order_store.is_valid_order_id(order_dir.name)
        else order_dir / "payment_events.json"
    )
    if events_path.exists():
        events = json.loads(events_path.read_text(encoding="utf-8"))
    else:
        events = []
    safe_event = {
        "event_id": event.get("event_id") or uuid.uuid4().hex,
        "event_type": event.get("event_type", "mock_payment_event"),
        "payment_mode": "mock",
        "created_at": local_order_store.timestamp_text(),
        "order_status": event.get("order_status"),
        "payment_status": event.get("payment_status"),
        "price_cny": event.get("price_cny", MOCK_PRICE_CNY),
    }
    events.append(safe_event)
    events_path.parent.mkdir(parents=True, exist_ok=True)
    events_path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    return events


def record_mock_payment(
    order_dir: Path,
    *,
    price_cny: float = MOCK_PRICE_CNY,
    event_id: str | None = None,
    storage: LocalRunStorage | None = None,
) -> dict[str, Any]:
    storage = storage or storage_from_order_dir(order_dir)
    metadata = local_order_store.read_metadata(order_dir, storage=storage)
    payment_status = str(metadata.get("payment_status") or "unknown")
    order_status = str(metadata.get("order_status") or metadata.get("status") or "unknown")
    if payment_status == "mock_paid" or order_status in {"mock_paid", "processing", "succeeded", "failed"}:
        metadata["event_written"] = False
        return metadata

    effective_event_id = event_id or uuid.uuid4().hex
    append_payment_event(
        order_dir,
        {
            "event_id": effective_event_id,
            "event_type": "mock_paid",
            "order_status": "mock_paid",
            "payment_status": "mock_paid",
            "price_cny": price_cny,
        },
        storage=storage,
    )
    metadata.update(
        {
            "status": "mock_paid",
            "order_status": "mock_paid",
            "payment_status": "mock_paid",
            "paid_at": local_order_store.timestamp_text(),
            "payment_event_id": effective_event_id,
        },
    )
    metadata_path = (
        storage.metadata_path(order_dir.name)
        if local_order_store.is_valid_order_id(order_dir.name)
        else order_dir / "metadata.json"
    )
    local_order_store.write_metadata(metadata_path, metadata)
    metadata["event_written"] = True
    return metadata
