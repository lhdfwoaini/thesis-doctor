"""Check that the public repository does not contain private thesis artifacts.

The script is intentionally conservative for paths and generated artifacts, but
it avoids reading binary document/report files. When Git is available it checks
tracked and staged files; otherwise it scans the public source/documentation
areas as a local fallback.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

PUBLIC_ROOTS = [
    ".github",
    "docs",
    "rules",
    "scripts",
    "src",
    "tests",
]

PUBLIC_FILES = [
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "README.md",
    "README_EN.md",
    "SECURITY.md",
    "pyproject.toml",
]

SKIP_PARTS = {
    ".git",
    ".agents",
    ".codex",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "venv",
}

FORBIDDEN_DIRS = {
    "01_客户输入",
    "02_交付结果",
    "03_运行输出",
    "06_历史归档",
    "private_inputs",
    "local_runs",
    "output",
}

FORBIDDEN_BASENAMES = {
    ".env",
    "cookies.txt",
    "deletion_log.jsonl",
    "metadata.json",
    "payment_events.json",
    "run.log",
    "task_events.jsonl",
}

FORBIDDEN_SUFFIXES = {
    ".cer",
    ".crt",
    ".doc",
    ".docx",
    ".jks",
    ".key",
    ".log",
    ".p12",
    ".pdf",
    ".pem",
    ".pfx",
    ".pptx",
    ".xls",
    ".xlsx",
    ".zip",
}

TEXT_SUFFIXES = {
    "",
    ".bat",
    ".cfg",
    ".cmd",
    ".css",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".ps1",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}

FORBIDDEN_TEXT_PATTERNS = [
    re.compile(r"C:" + r"\\Users\\15138", re.IGNORECASE),
    re.compile(r"[A-Z]:" + r"\\codex", re.IGNORECASE),
    re.compile(r"\.codex" + r"-runtimes", re.IGNORECASE),
    re.compile(r"private_inputs[\\/]+trial_[0-9A-Za-z_-]{6,}", re.IGNORECASE),
    re.compile(r"local_runs[\\/]+order_[0-9A-Za-z_-]{6,}", re.IGNORECASE),
]


def _run_git(args: list[str]) -> list[str]:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError:
        return []
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _git_files() -> list[Path]:
    names = set(_run_git(["ls-files"]))
    names.update(_run_git(["diff", "--cached", "--name-only"]))
    return sorted((ROOT / name).resolve() for name in names)


def _fallback_files() -> list[Path]:
    files: list[Path] = []
    for name in PUBLIC_FILES:
        path = ROOT / name
        if path.exists():
            files.append(path.resolve())
    for name in PUBLIC_ROOTS:
        root = ROOT / name
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file():
                files.append(path.resolve())
    return sorted(files)


def _relative(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _should_skip(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    return any(part in SKIP_PARTS for part in rel.parts)


def _path_issues(path: Path) -> list[str]:
    rel = path.relative_to(ROOT)
    issues: list[str] = []
    parts = set(rel.parts)
    if parts & FORBIDDEN_DIRS:
        issues.append("private/generated directory is not public-safe")
    if any(part.startswith("local_runs_day") for part in rel.parts):
        issues.append("local run verification directory is not public-safe")
    if path.name in FORBIDDEN_BASENAMES:
        issues.append("local metadata/log/secret-like file is not public-safe")
    if path.suffix.lower() in FORBIDDEN_SUFFIXES:
        issues.append("document, archive, log, or credential suffix is not public-safe")
    return issues


def _text_issues(path: Path) -> list[str]:
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return []
    try:
        data = path.read_text(encoding="utf-8", errors="ignore")[:2_000_000]
    except OSError as exc:
        return [f"could not read text file: {exc}"]

    issues: list[str] = []
    for pattern in FORBIDDEN_TEXT_PATTERNS:
        if pattern.search(data):
            issues.append(f"contains local/private pattern: {pattern.pattern}")
    return issues


def main() -> int:
    files = _git_files()
    source = "git tracked/staged files"
    if not files:
        files = _fallback_files()
        source = "public fallback scan"

    findings: list[str] = []
    for path in files:
        if not path.exists() or not path.is_file():
            continue
        try:
            path.relative_to(ROOT)
        except ValueError:
            findings.append(f"{path}: file is outside repository root")
            continue
        if _should_skip(path):
            continue
        for issue in [*_path_issues(path), *_text_issues(path)]:
            findings.append(f"{_relative(path)}: {issue}")

    if findings:
        print("Repository safety check failed.")
        print(f"Scanned: {source}")
        for finding in findings:
            print(f"- {finding}")
        return 1

    print(f"Repository safety check passed. Scanned: {source}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
