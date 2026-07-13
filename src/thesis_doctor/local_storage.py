from __future__ import annotations

import re
from pathlib import Path


ORDER_ID_PATTERN = re.compile(r"^order_\d{8}_\d{6}_[0-9a-fA-F]{8}$")


class LocalRunStorage:
    """Central path policy for the local_runs MVP storage layout.

    The local storage strategy keeps original docx files only under
    order_xxx/input, customer deliverables under order_xxx/output, and safe
    metadata/log indexes under local_runs. This class owns path construction
    and order_id validation so callers do not build deletion-sensitive paths
    from user input.
    """

    def __init__(self, project_root: Path, runs_dir_name: str = "local_runs") -> None:
        if not runs_dir_name or Path(runs_dir_name).name != runs_dir_name:
            raise ValueError("runs_dir_name must be a single directory name.")
        self.project_root = Path(project_root)
        self.runs_dir_name = runs_dir_name

    def runs_root(self) -> Path:
        return self.project_root / self.runs_dir_name

    def ensure_runs_root(self) -> Path:
        root = self.runs_root()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def validate_order_id(self, order_id: str) -> str:
        value = str(order_id or "")
        if not ORDER_ID_PATTERN.fullmatch(value):
            raise ValueError("Invalid local order_id.")
        return value

    def order_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id)

    def input_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id, "input")

    def output_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output")

    def logs_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id, "logs")

    def metadata_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "metadata.json")

    def payment_events_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "payment_events.json")

    def run_log_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "logs", "run.log")

    def compare_report_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "compare_report")

    def report_html_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "compare_report", "report.html")

    def report_md_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "compare_report", "report.md")

    def issues_xlsx_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "compare_report", "issues.xlsx")

    def summary_json_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "compare_report", "summary.json")

    def selfcheck_dir(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "selfcheck")

    def selfcheck_report_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "selfcheck", "selfcheck_report.md")

    def delivery_pack_path(self, order_id: str) -> Path:
        return self._inside_order(order_id, "output", "delivery_pack.zip")

    def deletion_logs_dir(self) -> Path:
        return self.runs_root() / "_deletion_logs"

    def deletion_log_path(self) -> Path:
        return self.deletion_logs_dir() / "deletion_log.jsonl"

    def task_events_dir(self) -> Path:
        return self.runs_root() / "_task_events"

    def task_events_path(self) -> Path:
        return self.task_events_dir() / "task_events.jsonl"

    def safe_relative_path(self, path: Path) -> str:
        root = self.runs_root().resolve()
        resolved = Path(path).resolve()
        try:
            relative = resolved.relative_to(root)
        except ValueError as exc:
            raise ValueError("Path is outside local_runs.") from exc
        return relative.as_posix()

    def is_inside_runs(self, path: Path) -> bool:
        root = self.runs_root().resolve()
        try:
            Path(path).resolve().relative_to(root)
        except ValueError:
            return False
        return True

    def _inside_order(self, order_id: str, *parts: str) -> Path:
        safe_order_id = self.validate_order_id(order_id)
        path = self.runs_root() / safe_order_id
        if parts:
            path = path.joinpath(*parts)
        if not self.is_inside_runs(path):
            raise ValueError("Order path is outside local_runs.")
        return path


def storage_from_base_dir(base_dir: Path) -> LocalRunStorage:
    base = Path(base_dir)
    return LocalRunStorage(base.parent, base.name)


def storage_from_order_dir(order_dir: Path) -> LocalRunStorage:
    order_path = Path(order_dir)
    return storage_from_base_dir(order_path.parent)
