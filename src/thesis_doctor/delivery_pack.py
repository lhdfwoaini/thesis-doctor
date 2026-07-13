from __future__ import annotations

import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


REQUIRED_REPORT_FILES = ("report.md", "report.html", "issues.xlsx", "summary.json")
OPTIONAL_REPORT_FILES = ("reference_profile.json", "reference_profile_audit.md")
CUSTOMER_DOC_FILES = (
    "customer_report_readme.md",
    "issue_code_dictionary.md",
    "privacy_delivery_checklist.md",
    "customer_faq_reference_compare.md",
    "v02_pretrial_checklist.md",
)
MANIFEST_NAME = "DELIVERY_PACKAGE_MANIFEST.md"


@dataclass(frozen=True)
class DeliveryPackageResult:
    output_path: Path
    mode: str
    included_files: tuple[str, ...]
    skipped_docx_files: tuple[str, ...]


class DeliveryPackageError(ValueError):
    pass


def create_delivery_package(
    report_dir: Path,
    output_path: Path,
    *,
    project_root: Path | None = None,
) -> DeliveryPackageResult:
    root = project_root or Path(__file__).resolve().parents[2]
    report_dir = report_dir.resolve()
    output_path = output_path.resolve()
    docs_dir = root / "docs"

    if not report_dir.exists():
        raise DeliveryPackageError(f"report directory does not exist: {report_dir}")
    if not report_dir.is_dir():
        raise DeliveryPackageError(f"report path is not a directory: {report_dir}")

    missing = [name for name in REQUIRED_REPORT_FILES if not (report_dir / name).is_file()]
    missing.extend(name for name in CUSTOMER_DOC_FILES if not (docs_dir / name).is_file())
    if missing:
        raise DeliveryPackageError("missing required delivery file(s): " + ", ".join(missing))

    entries: list[tuple[Path, str]] = []
    for name in REQUIRED_REPORT_FILES:
        entries.append((report_dir / name, name))
    for name in OPTIONAL_REPORT_FILES:
        if (report_dir / name).is_file():
            entries.append((report_dir / name, name))
    for name in CUSTOMER_DOC_FILES:
        entries.append((docs_dir / name, name))

    skipped_docx_files = tuple(sorted(path.name for path in report_dir.glob("*.docx")))
    included_names = tuple(archive_name for _source, archive_name in entries) + (MANIFEST_NAME,)
    manifest = _build_manifest(included_names, skipped_docx_files)

    if output_path.suffix.lower() == ".zip":
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as package:
            for source, archive_name in entries:
                package.write(source, archive_name)
            package.writestr(MANIFEST_NAME, manifest)
        mode = "zip"
    else:
        output_path.mkdir(parents=True, exist_ok=True)
        for source, archive_name in entries:
            shutil.copy2(source, output_path / archive_name)
        (output_path / MANIFEST_NAME).write_text(manifest, encoding="utf-8")
        mode = "directory"

    return DeliveryPackageResult(
        output_path=output_path,
        mode=mode,
        included_files=included_names,
        skipped_docx_files=skipped_docx_files,
    )


def _build_manifest(included_files: tuple[str, ...], skipped_docx_files: tuple[str, ...]) -> str:
    lines = [
        "# 交付包清单",
        "- original_docx_packaged=false",
        "- reference_docx_packaged=false",
        "- content_saved=false; privacy_mode=preview_only",
        "- Excluded by design: *.docx, task files, tests, temp cache, and developer-only notes.",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- 用途：本地论文格式体检报告交付包",
        "- 隐私边界：不包含客户原始 docx，不上传客户文档，不保存客户论文全文。",
        "- 合规边界：不代写、不降重、不润色正文、不伪原创、不伪造数据、不伪造参考文献、不承诺通过查重/盲审/发表。",
        "",
        "## 已包含文件",
        "",
    ]
    lines.extend(f"- `{name}`" for name in included_files if name != MANIFEST_NAME)
    lines.extend(["", "## 已跳过文件", ""])
    if skipped_docx_files:
        lines.extend(f"- `{name}`（原始 docx，不打包）" for name in skipped_docx_files)
    else:
        lines.append("- 未发现需要跳过的 `.docx` 文件。")
    lines.extend(
        [
            "",
            "## 验收提醒",
            "",
            "请优先查看 `report.html`，需要筛选问题时查看 `issues.xlsx`。",
            "所有 issue code 都是格式体检提示，不是学术结论，建议结合学校、导师或期刊模板人工复核。",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_manifest(included_files: tuple[str, ...], skipped_docx_files: tuple[str, ...]) -> str:
    customer_files = [
        name
        for name in included_files
        if name
        in {
            "report.html",
            "report.md",
            "issues.xlsx",
            "customer_report_readme.md",
            "privacy_delivery_checklist.md",
            "customer_faq_reference_compare.md",
            "v02_pretrial_checklist.md",
        }
    ]
    lines = [
        "# 交付包清单",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 推荐查看顺序",
        "",
        "1. 先打开 `report.html`，查看网页报告。",
        "2. 再打开 `issues.xlsx`，查看可筛选的问题清单。",
        "3. 如需复制到沟通记录，可查看 `report.md`。",
        "",
        "## 包内客户可读文件",
        "",
    ]
    lines.extend(f"- `{name}`" for name in customer_files)
    lines.extend(
        [
            "",
            "## 隐私与交付边界",
            "",
            "- 本交付包不包含客户原始论文 docx。",
            "- 本交付包不包含参考格式原文 docx。",
            "- 本工具只做格式体检、结构检查和一致性风险提示。",
            "- 本工具不代写、不润色正文、不降重、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。",
            "",
            "## 原始文档处理结果",
            "",
        ]
    )
    if skipped_docx_files:
        lines.append("- 检测到原始 docx，已跳过打包。")
    else:
        lines.append("- 未发现需要跳过打包的原始 docx。")
    lines.extend(
        [
            "",
            "## 复核提醒",
            "",
            "报告中的检查结果是提交前格式风险提示，最终仍以学校、学院、导师或期刊模板要求为准。",
        ]
    )
    return "\n".join(lines) + "\n"
