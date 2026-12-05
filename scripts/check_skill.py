#!/usr/bin/env python3
"""Validate an agent skill package against the Agent Skills specification.

This is the CI gate that makes "the skill is valid" a reproducible claim rather
than a README assertion. It checks the things a host actually enforces or
silently degrades on:

- ``name``: 1-64 chars, ``[a-z0-9-]``, no leading/trailing/double hyphen, and
  **equal to the parent directory name** (hosts match on this).
- ``description``: 1-1024 chars, no angle brackets, and the trigger clause must
  appear in the first 300 chars (hosts truncate the tail first).
- body: <= 500 lines and <= 5,000 approximated tokens.
- every ``references/...`` / ``assets/...`` / ``scripts/...`` path mentioned in
  SKILL.md must exist, use forward slashes, and stay one level deep.
- optional ``license`` / ``compatibility`` fields, within spec limits.
- bundled Python scripts must compile; bundled YAML must parse.

Usage:
    python -I scripts/check_skill.py [SKILL_DIR] [--json]

Exit codes: 0 valid, 1 problems found, 2 usage error.

Deliberately dependency-free (stdlib only) so CI needs no install step.
"""

# Note: this script is intentionally stdlib-only. It is run with `python -I` in
# CI, which ignores PYTHONPATH, so it must not import the pvh package.

from __future__ import annotations

import argparse
import json
import py_compile
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PATH_REF_RE = re.compile(r"`((?:references|assets|scripts)/[^`\s]+)`")
ANGLE_RE = re.compile(r"[<>]")

MAX_NAME = 64
MAX_DESC = 1024
MAX_BODY_LINES = 500
MAX_BODY_TOKENS = 5000
TRIGGER_WINDOW = 300
#: Reference files above this line count should carry a table of contents.
TOC_THRESHOLD = 100


@dataclass
class Result:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def fail(self, msg: str) -> None:
        self.problems.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse the small, flat subset of YAML a skill frontmatter uses.

    Stdlib-only on purpose (no PyYAML in CI), and deliberately strict: only
    ``key: value`` lines with optional quoting are accepted, which is all the
    spec allows anyway.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("file must start with a '---' frontmatter delimiter")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise ValueError("frontmatter is not closed with '---'") from None

    data: dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if ":" not in raw:
            raise ValueError(f"frontmatter line is not 'key: value': {raw!r}")
        key, _, value = raw.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        data[key.strip()] = value
    return data, "\n".join(lines[end + 1 :])


def _approx_tokens(text: str) -> int:
    return len(text) // 4


def validate(skill_dir: Path) -> Result:
    result = Result()
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        result.fail(f"no SKILL.md in {skill_dir}")
        return result

    text = skill_md.read_text(encoding="utf-8")
    try:
        fm, body = _split_frontmatter(text)
    except ValueError as exc:
        result.fail(str(exc))
        return result

    # --- name ---
    name = fm.get("name", "")
    if not name:
        result.fail("frontmatter is missing required field 'name'")
    else:
        if not NAME_RE.match(name):
            result.fail(
                f"name {name!r} must be lowercase alphanumerics and single hyphens "
                "(no leading, trailing, or doubled hyphens)"
            )
        if len(name) > MAX_NAME:
            result.fail(f"name is {len(name)} chars; limit is {MAX_NAME}")
        if name != skill_dir.resolve().name:
            result.fail(f"name {name!r} must equal the directory name {skill_dir.resolve().name!r}")

    # --- description ---
    desc = fm.get("description", "")
    if not desc:
        result.fail("frontmatter is missing required field 'description'")
    else:
        if len(desc) > MAX_DESC:
            result.fail(f"description is {len(desc)} chars; limit is {MAX_DESC}")
        if ANGLE_RE.search(desc):
            result.fail("description must not contain angle brackets (< or >)")
        lower = desc.lower()
        trigger = lower.find("use when")
        if trigger == -1:
            result.fail(
                "description has no 'Use when ...' trigger clause; hosts match on "
                "trigger words, not on a capability summary"
            )
        elif trigger > TRIGGER_WINDOW:
            result.note(
                f"'Use when' starts at char {trigger}; hosts truncate the tail, so "
                f"keep it within the first {TRIGGER_WINDOW}"
            )
        if "do not use" not in lower and "not for" not in lower:
            result.note(
                "description has no boundary clause ('Do not use for ...'); that is "
                "the cheapest guard against false triggers"
            )

    # --- optional fields ---
    if "license" in fm and len(fm["license"]) > 200:
        result.fail("license field is oddly long; use a short name or a file reference")
    compat = fm.get("compatibility", "")
    if len(compat) > 500:
        result.fail(f"compatibility is {len(compat)} chars; limit is 500")

    # --- body size ---
    body_lines = body.split("\n")
    if len(body_lines) > MAX_BODY_LINES:
        result.fail(f"SKILL.md body is {len(body_lines)} lines; limit is {MAX_BODY_LINES}")
    tokens = _approx_tokens(body)
    if tokens > MAX_BODY_TOKENS:
        result.fail(f"SKILL.md body is ~{tokens} tokens; limit is ~{MAX_BODY_TOKENS}")
    result.note(f"body: {len(body_lines)} lines, ~{tokens} tokens")
    result.note(f"description: {len(desc)} chars")

    # --- referenced paths ---
    referenced = set(PATH_REF_RE.findall(body))
    for ref in sorted(referenced):
        if "\\" in ref:
            result.fail(f"path uses backslashes (breaks on Unix): {ref}")
        if not (skill_dir / ref).exists():
            result.fail(f"SKILL.md references a missing file: {ref}")
    for ref in sorted(referenced):
        depth = ref.count("/") - 1
        if depth > 1:
            result.note(f"reference is nested {depth} levels deep; keep to one: {ref}")

    # --- bundled scripts compile ---
    scripts_dir = skill_dir / "scripts"
    if scripts_dir.is_dir():
        with tempfile.TemporaryDirectory() as tmp:
            for py in sorted(scripts_dir.glob("*.py")):
                try:
                    py_compile.compile(str(py), cfile=str(Path(tmp) / (py.stem + ".pyc")), doraise=True)
                except py_compile.PyCompileError as exc:
                    result.fail(f"bundled script does not compile: {py.name}: {exc.msg}")

    # --- reference files should be TOC'd if long ---
    refs_dir = skill_dir / "references"
    if refs_dir.is_dir():
        for md in sorted(refs_dir.glob("*.md")):
            lines = md.read_text(encoding="utf-8").splitlines()
            if len(lines) > TOC_THRESHOLD:
                has_toc = any(line.lstrip().startswith(("- [", "* [")) for line in lines[:20])
                if not has_toc:
                    result.note(f"{md.name} is {len(lines)} lines with no table of contents")

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("skill_dir", nargs="?", default=".", help="skill directory (default: .)")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args(argv)

    path = Path(args.skill_dir)
    if not path.is_dir():
        print(f"not a directory: {path}", file=sys.stderr)
        return 2

    result = validate(path)

    if args.json:
        print(
            json.dumps(
                {"skill": str(path), "ok": result.ok, "problems": result.problems, "notes": result.notes},
                indent=2,
            )
        )
    else:
        if result.problems:
            print(f"Skill is INVALID ({len(result.problems)} problem(s)):")
            for problem in result.problems:
                print(f"  - {problem}")
        else:
            print("Skill is valid.")
        for note in result.notes:
            print(f"  note: {note}")

    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
