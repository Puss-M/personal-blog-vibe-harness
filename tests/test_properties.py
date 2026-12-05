"""Property-based tests.

These assert invariants that must hold for *arbitrary* input, which is the
class of bug unit tests miss: the parser must never raise on any byte sequence,
and the report must always be JSON-serializable and schema-shaped.
"""

from __future__ import annotations

import json
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pvh.audit import audit
from pvh.frontmatter import coerce_date, parse_frontmatter

_PARSER_SETTINGS = settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


@_PARSER_SETTINGS
@given(st.text(max_size=4000))
def test_parse_frontmatter_never_raises(text: str):
    fm = parse_frontmatter(text)
    # If it claims to have parsed data, that data must be a dict.
    assert isinstance(fm.data, dict)
    assert isinstance(fm.body, str)


@_PARSER_SETTINGS
@given(st.text())
def test_coerce_date_never_raises(value: str):
    result = coerce_date(value)
    assert result is None or hasattr(result, "year")


@_PARSER_SETTINGS
@given(st.text())
def test_coerce_date_never_returns_out_of_range(value: str):
    result = coerce_date(value)
    if result is not None:
        assert 1 <= result.month <= 12
        assert 1 <= result.day <= 31


_FRONTMATTER_STRATEGY = st.fixed_dictionaries(
    {},
    optional={
        "title": st.text(min_size=0, max_size=50),
        "description": st.text(max_size=100),
        "pubDate": st.one_of(
            st.just("2026-01-01"),
            st.just("2026-13-45"),
            st.just("not-a-date"),
            st.integers(),
        ),
        "draft": st.booleans(),
        "tags": st.lists(st.text(max_size=10), max_size=4),
    },
)


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(frontmatter=_FRONTMATTER_STRATEGY)
def test_audit_never_crashes_on_arbitrary_frontmatter(make_project, frontmatter: dict):
    import yaml

    body = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False)
    root = make_project(
        {
            "package.json": '{"scripts":{"build":"b","dev":"d"}}',
            "astro.config.mjs": "export default {site:'https://x.dev'}",
            "src/content.config.ts": "const x = 1",
            "src/content/blog/a.md": f"---\n{body}---\nbody text\n",
            ".gitignore": "node_modules/\ndist/\n",
        }
    )
    report = audit(root)
    # Invariant: a rule crash is reported, and the report still serializes.
    data = report.to_dict()
    json.dumps(data)  # must not raise
    assert isinstance(data["summary"], dict)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(paths=st.lists(st.text(min_size=1, max_size=20), max_size=8))
def test_audit_survives_arbitrary_filenames(tmp_path: Path, paths: list[str]):
    # Filter out names that cannot be used on the host filesystem.
    safe = []
    for name in paths:
        if any(c in name for c in '<>:"/\\|?*') or name in {".", ".."}:
            continue
        # Reject control characters, and names Windows cannot store: leading
        # dots are allowed by NTFS but are reserved-ish here; trailing dots and
        # spaces are silently stripped by Win32, which raised ValueError in
        # pathlib before the write could be caught as OSError.
        if any(ord(c) < 32 for c in name) or name.rstrip(". ") != name or name.startswith("."):
            continue
        try:
            (tmp_path / (name + ".md")).write_text("---\ntitle: x\n---\n", encoding="utf-8")
            safe.append(name)
        except OSError:
            continue
    report = audit(tmp_path)
    assert report.audit_errors == []
