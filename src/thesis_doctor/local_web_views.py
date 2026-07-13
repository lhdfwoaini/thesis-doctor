from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Callable

from thesis_doctor import local_order_store, local_task_queue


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


def order_status_note(order_status: str) -> str:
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
    task_queue: Any | None = None,
    summary_loader: Callable[..., list[dict[str, Any]]] | None = None,
) -> str:
    loader = summary_loader or local_order_store.list_order_summaries
    summaries = loader(base_dir, limit=20, task_queue=task_queue) if summary_loader else loader(base_dir, limit=20)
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
    return page(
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


def render_queue_page(
    base_dir: Path = Path("local_runs"),
    *,
    task_queue: Any | None = None,
    summary_loader: Callable[..., list[dict[str, Any]]] | None = None,
    queue_status_loader: Callable[..., dict[str, Any]] | None = None,
) -> str:
    loader = summary_loader or local_order_store.list_order_summaries
    payload_loader = queue_status_loader or _default_queue_status_payload
    payload = payload_loader(base_dir, task_queue=task_queue)
    summaries = loader(base_dir, limit=50, task_queue=task_queue) if summary_loader else loader(base_dir, limit=50)
    processing_orders = [item for item in summaries if item["order_status"] == "processing"][:10]
    failed_orders = [item for item in summaries if item["order_status"] in {"failed", "failed_stale"}][:10]
    worker_status = "processing" if payload.get("worker_alive") else "unknown"
    active_order_id = payload.get("active_order_id") or "无"
    last_error = payload.get("last_error_summary") or "无"
    return page(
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


def _default_queue_status_payload(base_dir: Path, *, task_queue: Any | None = None) -> dict[str, Any]:
    snapshot = task_queue.get_snapshot() if task_queue is not None else local_task_queue.empty_queue_snapshot()
    summaries = local_order_store.list_order_summaries(base_dir, limit=1000)
    status_counts = {"processing": 0, "pending_payment": 0, "failed": 0, "succeeded": 0}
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
    return {
        **snapshot,
        "orders_processing_count": status_counts["processing"],
        "orders_pending_payment_count": status_counts["pending_payment"],
        "orders_failed_count": status_counts["failed"],
        "orders_succeeded_count": status_counts["succeeded"],
    }


def _order_card(item: dict[str, Any]) -> str:
    order_id = str(item["order_id"])
    order_status = str(item["order_status"])
    payment_status = str(item["payment_status"])
    task_status = str(item["task_status"])
    note = order_status_note(order_status)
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
        {f'<p class="status-note">{html.escape(note)}</p>' if note else ""}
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


def _queue_order_card(item: dict[str, Any]) -> str:
    order_id = str(item["order_id"])
    order_status = str(item["order_status"])
    task_status = str(item["task_status"])
    note = order_status_note(order_status)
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


def _yes_no(value: bool) -> str:
    return "是" if value else "否"


def page(*, title: str, content: str) -> str:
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
