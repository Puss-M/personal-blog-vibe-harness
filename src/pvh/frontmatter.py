"""Strict frontmatter and YAML parsing.

Real generated blog projects break here far more than anywhere else:

- a title containing an unquoted ``: `` truncates the YAML scalar;
- duplicate keys silently override each other in most parsers;
- ``date: 2026-13-45`` parses as a *string* in YAML, not a date, so the schema
  never catches it until build time;
- a BOM makes the first ``---`` fail to register.

This module parses frontmatter and surfaces each of those as a structured
problem instead of raising.
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Any

import yaml

_DELIM = re.compile(r"^---[ \t]*$", re.MULTILINE)
_BOM = "\ufeff"


@dataclass(slots=True)
class Frontmatter:
    """Parsed frontmatter plus any problems encountered while parsing it."""

    data: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    problems: list[str] = field(default_factory=list)
    #: True when the file had no frontmatter block at all.
    missing: bool = False

    @property
    def has_problems(self) -> bool:
        return bool(self.problems)


class _UniqueKeyLoader(yaml.SafeLoader):
    """A SafeLoader that rejects duplicate mapping keys instead of silently
    keeping the last one. Duplicate keys are almost always a copy-paste bug in
    a post header, and silent last-wins is how they reach production."""


def _construct_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in mapping:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        mapping[key] = loader.construct_object(value_node, deep=True)
    return mapping


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def parse_frontmatter(text: str) -> Frontmatter:
    """Split ``---`` frontmatter from ``text`` and parse it strictly.

    Never raises. All failure modes are reported in ``.problems``.
    """
    result = Frontmatter()

    if text.startswith(_BOM):
        return Frontmatter(problems=["file starts with a UTF-8 BOM; frontmatter may not parse"])

    # Normalize newlines so this function is correct even when called directly
    # on raw file content (read_text() also normalizes; this must stand alone).
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    stripped = text.lstrip("\n ")
    if not stripped.startswith("---"):
        result.missing = True
        result.body = text
        return result

    # Find the closing delimiter after the opening one.
    first_nl = stripped.find("\n")
    if first_nl == -1:
        result.missing = True
        result.body = text
        return result

    rest = stripped[first_nl + 1 :]
    close = _DELIM.search(rest)
    if close is None:
        result.problems.append("unterminated frontmatter block (missing closing '---')")
        result.body = text
        return result

    raw_yaml = rest[: close.start()]
    result.body = rest[close.end() :].lstrip("\n")

    if not raw_yaml.strip():
        return result

    try:
        loaded = yaml.load(raw_yaml, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as exc:
        result.problems.append(f"invalid YAML in frontmatter: {_short(exc)}")
        return result
    except ValueError as exc:
        # PyYAML's implicit timestamp resolver raises plain ValueError for a
        # syntactically valid but calendar-invalid date (e.g. 2026-13-45).
        result.problems.append(
            f"frontmatter contains an impossible date: {_short(exc)}. "
            "Quote the value or use a real calendar date."
        )
        return result

    if loaded is None:
        return result
    if not isinstance(loaded, dict):
        result.problems.append(f"frontmatter is {type(loaded).__name__}, expected a mapping")
        return result

    result.data = loaded
    return result


def _short(exc: BaseException, limit: int = 220) -> str:
    text = " ".join(str(exc).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def coerce_date(value: Any) -> _dt.date | None:
    """Return a real ``date`` or ``None``.

    YAML's implicit resolver turns ``2026-01-02`` into ``datetime.date`` but
    leaves ``2026-13-45`` as the string ``"2026-13-45"``. We accept the former,
    explicitly validate the latter, and also accept ``YYYY-MM-DD HH:MM``.
    """
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        candidate = value.strip()
        m = _DATE_RE.match(candidate[:10])
        if m:
            try:
                return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                # e.g. 2026-13-45: syntactically a date, calendar-invalid.
                return None
        # Try an ISO datetime prefix.
        try:
            return _dt.datetime.fromisoformat(candidate.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None
