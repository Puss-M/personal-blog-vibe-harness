"""Contract tests: the JSON output must validate against the shipped schema.

If this fails, either the schema or the report shape changed — and a consumer
(CI, editor, eval harness) is about to break. Bump REPORT_SCHEMA_VERSION when
the change is intentional.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from pvh.audit import audit

REPO_ROOT = Path(__file__).resolve().parents[1]

SCHEMA_PATH = REPO_ROOT / "schemas" / "report-1.json"


@pytest.fixture(scope="module")
def validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


@pytest.mark.parametrize("fixture", ["astro-good", "broken-astro", "broken-hugo"])
def test_fixture_reports_validate(fixture: str, validator):
    report = audit(REPO_ROOT / "fixtures" / fixture)
    errors = sorted(validator.iter_errors(report.to_dict()), key=lambda e: list(e.path))
    assert not errors, "\n".join(str(e.message) for e in errors)


def test_empty_project_report_validates(tmp_path: Path, validator):
    report = audit(tmp_path)
    assert not list(validator.iter_errors(report.to_dict()))


def test_schema_rejects_unknown_field(validator):
    bad = {
        "schema_version": 1,
        "root": "x",
        "stacks": [],
        "summary": {"error": 0, "warn": 0, "info": 0, "ok": 0},
        "ok": True,
        "findings": [{"rule": "a.b", "severity": "error", "message": "m", "bogus": 1}],
        "audit_errors": [],
    }
    assert list(validator.iter_errors(bad))


def test_schema_rejects_bad_severity(validator):
    bad = {
        "schema_version": 1,
        "root": "x",
        "stacks": [],
        "summary": {"error": 0, "warn": 0, "info": 0, "ok": 0},
        "ok": True,
        "findings": [{"rule": "a.b", "severity": "fatal", "message": "m"}],
        "audit_errors": [],
    }
    assert list(validator.iter_errors(bad))


def test_rule_ids_are_namespaced(validator):
    """Every emitted rule id must match the documented pattern."""
    import re

    pattern = re.compile(r"^[a-z][a-z0-9-]*(\.[a-z0-9-]+)+$")
    for fixture in ("astro-good", "broken-astro", "broken-hugo"):
        for finding in audit(REPO_ROOT / "fixtures" / fixture).findings:
            assert pattern.match(finding.rule), finding.rule


def test_report_is_deterministic():
    """Two audits of the same tree must serialize identically."""
    a = json.dumps(audit(REPO_ROOT / "fixtures" / "broken-astro").to_dict(), sort_keys=True)
    b = json.dumps(audit(REPO_ROOT / "fixtures" / "broken-astro").to_dict(), sort_keys=True)
    assert a == b
