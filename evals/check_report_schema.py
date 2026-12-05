#!/usr/bin/env python3
"""Validate a project's audit report against the published JSON schema.

Extracted from the workflow so the shell step stays readable and this can be run
locally. Stdlib + jsonschema only.

Usage: python -I evals/check_report_schema.py <project-dir>
Exit: 0 valid, 1 invalid, 2 usage.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCHEMA = REPO / "schemas" / "report-1.json"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: check_report_schema.py <project-dir>", file=sys.stderr)
        return 2

    project = Path(args[0])
    if not project.is_dir():
        print(f"not a directory: {project}", file=sys.stderr)
        return 2

    proc = subprocess.run(
        [sys.executable, "-m", "pvh.cli", str(project), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",  # never let the host locale decide; JSON is UTF-8
        errors="replace",
    )
    # Exit 1 is expected for a broken project; only 2/3 indicate a real failure.
    if proc.returncode in (2, 3):
        print(f"pvh failed ({proc.returncode}): {proc.stderr}", file=sys.stderr)
        return 1

    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        print(f"pvh did not emit valid JSON: {exc}", file=sys.stderr)
        return 1

    import jsonschema

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(report, schema)
    except jsonschema.ValidationError as exc:
        print(f"report does not match {SCHEMA.name}: {exc.message}", file=sys.stderr)
        return 1

    print(f"report validates: {len(report['findings'])} findings, ok={report['ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
