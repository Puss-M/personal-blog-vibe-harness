"""Command-line interface.

Exit codes (stable contract, relied on by CI and the eval harness):

===== =======================================================================
code  meaning
===== =======================================================================
0     audit completed, no ERROR findings
1     audit completed, at least one ERROR finding
2     usage error (bad arguments); argparse's own convention
3     the audit itself failed (project missing, internal crash)
===== =======================================================================

``--json`` emits a single object matching ``REPORT_SCHEMA_VERSION``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pvh import __version__
from pvh.audit import audit
from pvh.report import Report, Severity

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_INTERNAL = 3

_SEV_MARK = {
    Severity.ERROR: "ERROR",
    Severity.WARN: "WARN ",
    Severity.INFO: "INFO ",
    Severity.OK: "OK   ",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pvh",
        description="Audit a personal blog project's structure without building it.",
        epilog="Exit codes: 0 clean, 1 error findings, 2 usage error, 3 audit failure.",
    )
    parser.add_argument("project_root", nargs="?", default=".", help="project directory (default: .)")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable JSON report")
    parser.add_argument(
        "--fail-on",
        choices=("error", "warn", "never"),
        default="error",
        help="lowest severity that makes the exit code non-zero (default: error)",
    )
    parser.add_argument(
        "--only",
        action="append",
        metavar="PREFIX",
        help="only show rules whose id starts with PREFIX (repeatable)",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        metavar="PREFIX",
        help="hide rules whose id starts with PREFIX (repeatable)",
    )
    parser.add_argument("--version", action="version", version=f"pvh {__version__}")
    return parser


def _filtered(report: Report, only: list[str] | None, ignore: list[str] | None) -> Report:
    if not only and not ignore:
        return report
    kept = []
    for f in report.findings:
        if only and not any(f.rule.startswith(p) for p in only):
            continue
        if ignore and any(f.rule.startswith(p) for p in ignore):
            continue
        kept.append(f)
    report.findings = kept
    return report


def _print_markdown(report: Report) -> None:
    print("# Blog project audit\n")
    print(f"Root: `{report.root}`")
    print(f"Detected stack: {', '.join(report.stacks) if report.stacks else 'unknown'}")
    summary = report.to_dict()["summary"]
    print(
        f"\n{summary['error']} error(s), {summary['warn']} warning(s), "
        f"{summary['info']} info, {summary['ok']} ok\n"
    )
    for finding in report.findings:
        mark = _SEV_MARK[finding.severity]
        location = f" `{finding.path}`" if finding.path else ""
        print(f"- **{mark}** `{finding.rule}`{location}: {finding.message}")
        if finding.hint:
            print(f"  - fix: {finding.hint}")
    for err in report.audit_errors:
        print(f"- **AUDIT** {err}")
    print()


def _exit_code(report: Report, fail_on: str) -> int:
    if report.audit_errors:
        return EXIT_INTERNAL
    if fail_on == "never":
        return EXIT_OK
    if fail_on == "warn":
        return EXIT_OK if report.count(Severity.ERROR) + report.count(Severity.WARN) == 0 else EXIT_FINDINGS
    return EXIT_OK if report.ok else EXIT_FINDINGS


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = Path(args.project_root)
    if not root.is_dir():
        print(f"pvh: not a directory: {root}", file=sys.stderr)
        return EXIT_USAGE

    try:
        report = audit(root.resolve())
    except Exception as exc:
        print(f"pvh: audit failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_INTERNAL

    _filtered(report, args.only, args.ignore)

    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False, sort_keys=False))
    else:
        _print_markdown(report)

    return _exit_code(report, args.fail_on)


if __name__ == "__main__":
    raise SystemExit(main())
