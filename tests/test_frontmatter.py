"""Tests for frontmatter parsing — the highest-risk parser in the tool."""

from __future__ import annotations

import datetime as dt

import pytest

from pvh.frontmatter import coerce_date, parse_frontmatter


class TestFrontmatterBasics:
    def test_simple_block(self):
        fm = parse_frontmatter("---\ntitle: Hello\ntags:\n  - a\n  - b\n---\nBody text\n")
        assert fm.data == {"title": "Hello", "tags": ["a", "b"]}
        assert fm.body == "Body text\n"
        assert not fm.problems
        assert not fm.missing

    def test_no_frontmatter_is_flagged(self):
        fm = parse_frontmatter("# Just markdown\n")
        assert fm.missing
        assert fm.data == {}

    def test_empty_frontmatter_is_valid(self):
        fm = parse_frontmatter("---\n---\nBody\n")
        assert fm.data == {}
        assert not fm.problems

    def test_crlf_line_endings(self):
        fm = parse_frontmatter("---\r\ntitle: Hi\r\n---\r\nBody\r\n")
        assert fm.data == {"title": "Hi"}

    def test_bom_is_reported(self):
        fm = parse_frontmatter("\ufeff---\ntitle: Hi\n---\n")
        assert fm.problems
        assert "BOM" in fm.problems[0]


class TestFrontmatterErrors:
    def test_duplicate_keys_rejected(self):
        fm = parse_frontmatter("---\ntitle: A\ntitle: B\n---\n")
        assert fm.problems
        assert "duplicate key" in fm.problems[0].lower()

    def test_unterminated_block(self):
        fm = parse_frontmatter("---\ntitle: Hi\n")
        assert fm.problems
        assert "unterminated" in fm.problems[0]

    def test_impossible_date_reported_not_raised(self):
        # PyYAML raises a bare ValueError here, not a YAMLError.
        fm = parse_frontmatter("---\ntitle: X\npubDate: 2026-13-45\n---\n")
        assert fm.problems
        assert "impossible date" in fm.problems[0]

    def test_unquoted_colon_truncation_is_caught(self):
        # `title: A: B` is invalid YAML; must be a problem, not a silent truncation.
        fm = parse_frontmatter("---\ntitle: A: B\n---\n")
        assert fm.problems

    def test_non_mapping_frontmatter(self):
        fm = parse_frontmatter("---\n- just\n- a\n- list\n---\n")
        assert fm.problems
        assert "expected a mapping" in fm.problems[0]

    def test_tab_indentation_rejected(self):
        fm = parse_frontmatter("---\ntitle: X\n\ttags: [a]\n---\n")
        assert fm.problems


class TestCoerceDate:
    @pytest.mark.parametrize(
        "value,expected",
        [
            (dt.date(2026, 1, 2), dt.date(2026, 1, 2)),
            (dt.datetime(2026, 1, 2, 10, 30), dt.date(2026, 1, 2)),
            ("2026-01-02", dt.date(2026, 1, 2)),
            ("2026-01-02T10:30:00", dt.date(2026, 1, 2)),
            ("  2026-01-02  ", dt.date(2026, 1, 2)),
        ],
    )
    def test_valid(self, value, expected):
        assert coerce_date(value) == expected

    @pytest.mark.parametrize(
        "value",
        ["2026-13-45", "2026-02-30", "not a date", "", None, 12, ["2026-01-01"]],
    )
    def test_invalid(self, value):
        assert coerce_date(value) is None
