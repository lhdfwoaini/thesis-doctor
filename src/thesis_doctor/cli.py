from __future__ import annotations

import argparse
import sys
from pathlib import Path

from thesis_doctor.demo_data import create_demo_docx
from thesis_doctor.delivery_pack import DeliveryPackageError, create_delivery_package
from thesis_doctor.docx_reader import DocxReadError, read_docx_snapshot
from thesis_doctor.docx_role_detector import DocxRolePrecheckError, ensure_docx_roles
from thesis_doctor.format_comparator import compare_to_reference_profile
from thesis_doctor.local_web import LOCAL_WEB_HOST, LOCAL_WEB_PORT, run_local_web
from thesis_doctor.reference_case_generator import generate_reference_cases
from thesis_doctor.reference_rule_extractor import build_reference_profile
from thesis_doctor.report_writer import write_reference_compare_report, write_report
from thesis_doctor.rule_engine import run_checks
from thesis_doctor.selfcheck import run_selfcheck
from thesis_doctor.style_extractor import extract_docx_style_profile
from thesis_doctor.trial_run import run_trial_run


DESCRIPTION = "论文格式体检助手：只做格式、结构和一致性检查。"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m thesis_doctor",
        description=DESCRIPTION,
    )
    subparsers = parser.add_subparsers(dest="command")

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="分析 docx 并输出体检报告",
        description="分析 docx 并输出体检报告。本地读取 docx 结构，只保存短定位片段。",
    )
    analyze_parser.add_argument("input_docx", type=Path)
    analyze_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/report"),
        help="输出目录，默认：output/report",
    )
    analyze_parser.set_defaults(handler=handle_analyze)

    compare_parser = subparsers.add_parser(
        "compare",
        help="按参考格式 docx 对照审查论文格式",
        description="读取客户论文 docx 和参考格式 docx，生成参考格式驱动审查报告。",
    )
    compare_parser.add_argument("--thesis", type=Path, required=True, help="客户论文 .docx")
    compare_parser.add_argument("--reference-format", type=Path, required=True, help="参考格式 .docx")
    compare_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/reference_report"),
        help="输出目录，默认：output/reference_report",
    )
    compare_parser.add_argument(
        "--reference-source-type",
        choices=("specification", "normative_spec", "sample_template", "template_sample", "mixed", "unknown", "auto"),
        default="auto",
        help="参考格式类型，默认 auto",
    )
    compare_parser.set_defaults(handler=handle_compare)

    demo_parser = subparsers.add_parser("demo", help="生成虚构 demo 文档并运行体检")
    demo_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/demo_report"),
        help="demo 输出目录，默认：output/demo_report",
    )
    demo_parser.set_defaults(handler=handle_demo)

    package_parser = subparsers.add_parser(
        "package",
        help="打包试单交付文件，不包含原始 docx",
        description="把已生成的四件套报告和客户说明文档打包成 zip 或目录。",
    )
    package_parser.add_argument("report_dir", type=Path)
    package_parser.add_argument(
        "--out",
        dest="output_path",
        type=Path,
        required=True,
        help="输出 zip 文件或目录；以 .zip 结尾时生成 zip",
    )
    package_parser.set_defaults(handler=handle_package)

    cases_parser = subparsers.add_parser(
        "reference-cases",
        help="生成虚构 reference compare 验收 case",
        description="生成完全虚构的 reference compare 验收 docx，不包含真实论文内容。",
    )
    cases_parser.add_argument("--reference-format", type=Path, required=False, help="真实参考格式 docx，用于记录验收来源")
    cases_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/day11_reference_cases"),
        help="case 输出目录，默认：output/day11_reference_cases",
    )
    cases_parser.set_defaults(handler=handle_reference_cases)

    selfcheck_parser = subparsers.add_parser(
        "selfcheck",
        help="run v0.2 delivery selfcheck",
        description="Check environment, reference format, report outputs, summary privacy fields, and delivery-pack docx exclusion.",
    )
    selfcheck_parser.add_argument("--reference-format", type=Path, required=False, help="reference-format .docx")
    selfcheck_parser.add_argument("--report-dir", type=Path, required=False, help="compare/analyze output directory")
    selfcheck_parser.add_argument("--delivery-pack", type=Path, required=False, help="delivery package zip")
    selfcheck_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/selfcheck"),
        help="selfcheck output directory; default: output/selfcheck",
    )
    selfcheck_parser.add_argument("--strict", action="store_true", help="return non-zero when any failed check exists")
    selfcheck_parser.set_defaults(handler=handle_selfcheck)

    trial_run_parser = subparsers.add_parser(
        "trial-run",
        help="run compare, package, and strict selfcheck for final trial delivery",
        description="Small local workflow command for v0.2 trial delivery rehearsal. It does not package original docx files.",
    )
    trial_run_parser.add_argument("--thesis", type=Path, required=True, help="customer thesis .docx")
    trial_run_parser.add_argument("--reference-format", type=Path, required=True, help="reference-format .docx")
    trial_run_parser.add_argument(
        "--out",
        dest="out_dir",
        type=Path,
        default=Path("output/trial_run"),
        help="trial-run output directory; default: output/trial_run",
    )
    strict_group = trial_run_parser.add_mutually_exclusive_group()
    strict_group.add_argument("--strict", dest="strict", action="store_true", default=True, help="fail when selfcheck has failed items")
    strict_group.add_argument("--no-strict", dest="strict", action="store_false", help="write outputs even when selfcheck has failed items")
    trial_run_parser.add_argument(
        "--precheck-roles",
        action="store_true",
        help="运行前预检 thesis/reference-format 文件角色，默认关闭以兼容历史命令",
    )
    trial_run_parser.set_defaults(handler=handle_trial_run)

    local_web_parser = subparsers.add_parser(
        "local-web",
        help="启动本机网页上传版",
        description="启动仅监听 127.0.0.1 的本地网页上传版，不接公网、不接支付。",
    )
    local_web_parser.add_argument("--host", default=LOCAL_WEB_HOST, help="监听地址，默认 127.0.0.1")
    local_web_parser.add_argument("--port", type=int, default=LOCAL_WEB_PORT, help="监听端口，默认 7860")
    local_web_parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path("local_runs"),
        help="本地运行记录目录，默认 local_runs",
    )
    local_web_parser.set_defaults(handler=handle_local_web)

    return parser


def handle_analyze(args: argparse.Namespace) -> int:
    input_docx: Path = args.input_docx
    out_dir: Path = args.out_dir

    if not input_docx.exists():
        print(f"输入文件不存在：{input_docx}", file=sys.stderr)
        return 2
    if not input_docx.is_file():
        print(f"输入路径不是文件：{input_docx}", file=sys.stderr)
        return 2
    if input_docx.suffix.lower() != ".docx":
        print(f"仅支持 .docx 文件：{input_docx}", file=sys.stderr)
        return 2

    try:
        snapshot = read_docx_snapshot(input_docx)
    except DocxReadError as exc:
        print(f"解析 docx 失败：{exc}", file=sys.stderr)
        return 3

    issues = run_checks(snapshot)
    write_report(out_dir, snapshot, issues)
    print("分析完成：")
    print(f"- report.md: {out_dir / 'report.md'}")
    print(f"- report.html: {out_dir / 'report.html'}")
    print(f"- issues.xlsx: {out_dir / 'issues.xlsx'}")
    print(f"- summary.json: {out_dir / 'summary.json'}")
    return 0


def handle_compare(args: argparse.Namespace) -> int:
    thesis_path: Path = args.thesis
    reference_path: Path = args.reference_format
    out_dir: Path = args.out_dir

    validation_error = _validate_docx_input(thesis_path, "thesis") or _validate_docx_input(
        reference_path,
        "reference format",
    )
    if validation_error:
        print(validation_error, file=sys.stderr)
        return 2

    try:
        thesis_snapshot = read_docx_snapshot(thesis_path)
    except DocxReadError as exc:
        print(f"failed to parse thesis docx: {exc}", file=sys.stderr)
        return 3

    try:
        reference_profile = build_reference_profile(reference_path, source_type=args.reference_source_type)
    except DocxReadError as exc:
        print(f"failed to parse reference format docx: {exc}", file=sys.stderr)
        return 3

    thesis_style = extract_docx_style_profile(thesis_path)
    base_issues = run_checks(thesis_snapshot)
    reference_issues, reference_stats = compare_to_reference_profile(
        thesis_snapshot,
        thesis_style,
        reference_profile,
    )
    write_reference_compare_report(
        out_dir,
        thesis_snapshot,
        base_issues + reference_issues,
        reference_profile,
        reference_stats,
    )

    print("reference format compare completed:")
    print(f"- report.md: {out_dir / 'report.md'}")
    print(f"- report.html: {out_dir / 'report.html'}")
    print(f"- issues.xlsx: {out_dir / 'issues.xlsx'}")
    print(f"- summary.json: {out_dir / 'summary.json'}")
    print(f"- reference_profile.json: {out_dir / 'reference_profile.json'}")
    print(f"- reference_profile_audit.md: {out_dir / 'reference_profile_audit.md'}")
    print("privacy note: thesis content is kept as short preview only; original docx files are not modified.")
    return 0


def handle_demo(args: argparse.Namespace) -> int:
    out_dir: Path = args.out_dir
    demo_docx = create_demo_docx(out_dir / "demo_input.docx")
    try:
        snapshot = read_docx_snapshot(demo_docx)
    except DocxReadError as exc:
        print(f"生成的 demo docx 解析失败：{exc}", file=sys.stderr)
        return 3

    issues = run_checks(snapshot)
    write_report(out_dir, snapshot, issues)
    print("demo 分析完成：")
    print(f"- demo_input.docx: {demo_docx}")
    print(f"- report.md: {out_dir / 'report.md'}")
    print(f"- report.html: {out_dir / 'report.html'}")
    print(f"- issues.xlsx: {out_dir / 'issues.xlsx'}")
    print(f"- summary.json: {out_dir / 'summary.json'}")
    print("demo 文档为完全虚构内容，仅用于演示格式体检流程。")
    return 0


def _validate_docx_input(path: Path, label: str) -> str | None:
    if not path.exists():
        return f"{label} file does not exist: {path}"
    if not path.is_file():
        return f"{label} path is not a file: {path}"
    if path.suffix.lower() != ".docx":
        return f"{label} must be a .docx file: {path}"
    return None


def handle_package(args: argparse.Namespace) -> int:
    try:
        result = create_delivery_package(args.report_dir, args.output_path)
    except DeliveryPackageError as exc:
        print(f"delivery package failed: {exc}", file=sys.stderr)
        return 2

    print(f"delivery package created: {result.output_path}")
    print(f"- mode: {result.mode}")
    for name in result.included_files:
        print(f"- included: {name}")
    if result.skipped_docx_files:
        print("- skipped original docx: " + ", ".join(result.skipped_docx_files))
    else:
        print("- skipped original docx: none found")
    print("privacy note: original .docx files are never included in the delivery package.")
    return 0


def handle_reference_cases(args: argparse.Namespace) -> int:
    reference_format: Path | None = args.reference_format
    if reference_format is not None and not reference_format.exists():
        print(f"reference format file does not exist: {reference_format}", file=sys.stderr)
        return 2
    generated = generate_reference_cases(args.out_dir)
    print("reference compare cases generated:")
    if reference_format is not None:
        print(f"- reference-format: {reference_format}")
    for path in generated:
        print(f"- {path}")
    print("privacy note: generated cases are fictional and do not contain real thesis content.")
    return 0


def handle_selfcheck(args: argparse.Namespace) -> int:
    summary = run_selfcheck(
        reference_format=args.reference_format,
        report_dir=args.report_dir,
        delivery_pack=args.delivery_pack,
        out_dir=args.out_dir,
        strict=args.strict,
    )
    print("selfcheck completed:")
    print(f"- selfcheck_report.md: {args.out_dir / 'selfcheck_report.md'}")
    print(f"- selfcheck_summary.json: {args.out_dir / 'selfcheck_summary.json'}")
    print(f"- passed: {summary['passed_count']}")
    print(f"- warnings: {summary['warning_count']}")
    print(f"- failed: {summary['failed_count']}")
    print(f"- docx_in_delivery_pack_count: {summary['docx_in_delivery_pack_count']}")
    print("privacy note: selfcheck does not save full thesis or reference-format text.")
    if args.strict and summary["failed_count"]:
        return 4
    return 0


def handle_trial_run(args: argparse.Namespace) -> int:
    validation_error = _validate_docx_input(args.thesis, "thesis") or _validate_docx_input(
        args.reference_format,
        "reference format",
    )
    if validation_error:
        print(validation_error, file=sys.stderr)
        return 2
    if getattr(args, "precheck_roles", False):
        try:
            ensure_docx_roles(args.thesis, args.reference_format)
        except DocxRolePrecheckError as exc:
            print(f"role precheck failed: {exc}", file=sys.stderr)
            return 2

    try:
        summary = run_trial_run(
            thesis_path=args.thesis,
            reference_format_path=args.reference_format,
            out_dir=args.out_dir,
            strict=args.strict,
        )
    except (DocxReadError, DeliveryPackageError, ValueError) as exc:
        print(f"trial-run failed: {exc}", file=sys.stderr)
        return 3

    print("trial-run completed:")
    print(f"- compare_report: {args.out_dir / 'compare_report'}")
    print(f"- delivery_pack.zip: {args.out_dir / 'delivery_pack.zip'}")
    print(f"- selfcheck: {args.out_dir / 'selfcheck'}")
    print(f"- TRIAL_RUN_SUMMARY.md: {args.out_dir / 'TRIAL_RUN_SUMMARY.md'}")
    print(f"- trial_run_summary.json: {args.out_dir / 'trial_run_summary.json'}")
    print(f"- docx_in_delivery_pack_count: {summary['docx_in_delivery_pack_count']}")
    print(f"- ready_for_trial_delivery: {summary['ready_for_trial_delivery']}")
    print("privacy note: original thesis and reference-format docx files are not packaged.")
    if args.strict and not summary["strict_passed"]:
        return 4
    return 0


def handle_local_web(args: argparse.Namespace) -> int:
    try:
        run_local_web(host=args.host, port=args.port, base_dir=args.base_dir)
    except KeyboardInterrupt:
        print("\nlocal-web stopped.")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 0
    return args.handler(args)
