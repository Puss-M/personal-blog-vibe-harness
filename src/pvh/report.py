"""Report model: the stable contract between the auditor and its consumers.

Every consumer (the CLI's ``--json`` mode, CI, the eval harness, editors) reads
this shape. ``REPORT_SCHEMA_VERSION`` in ``pvh/__init__`` is bumped when a
breaking change lands here. Add fields freely; never repurpose one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    """Ordered by urgency. ``str`` mixin keeps JSON serialization trivial."""

    ERROR = "error"
    WARN = "warn"
    INFO = "info"
    OK = "ok"


#: Severity ordering used when deciding an overall exit code.
_SEVERITY_RANK = {Severity.INFO: 0, Severity.OK: 0, Severity.WARN: 1, Severity.ERROR: 2}


@dataclass(frozen=True, slots=True)
class Finding:
    """A single audit observation.

    ``rule`` is a stable machine identifier (e.g. ``astro.build-script``); it is
    the part tests and allowlists match on. ``message`` is human prose and may
    change. ``path`` is project-relative when it refers to a file.
    """

    rule: str
    severity: Severity
    message: str
    path: str | None = None
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "rule": self.rule,
            "severity": self.severity.value,
            "message": self.message,
        }
        if self.path is not None:
            data["path"] = self.path
        if self.hint is not None:
            data["hint"] = self.hint
        return data


@dataclass(slots=True)
class Report:
    """The result of auditing one project."""

    root: str
    stacks: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    #: Non-fatal problems that prevented part of the audit from running.
    audit_errors: list[str] = field(default_factory=list)

    def add(self, finding: Finding) -> None:
        self.findings.append(finding)

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity is severity)

    @property
    def worst_severity(self) -> Severity:
        if not self.findings:
            return Severity.OK
        return max(self.findings, key=lambda f: _SEVERITY_RANK[f.severity]).severity

    @property
    def ok(self) -> bool:
        """True when nothing at ERROR level was found."""
        return self.count(Severity.ERROR) == 0

    def to_dict(self) -> dict[str, Any]:
        from pvh import REPORT_SCHEMA_VERSION

        return {
            "schema_version": REPORT_SCHEMA_VERSION,
            "root": self.root,
            "stacks": self.stacks,
            "summary": {
                "error": self.count(Severity.ERROR),
                "warn": self.count(Severity.WARN),
                "info": self.count(Severity.INFO),
                "ok": self.count(Severity.OK),
            },
            "ok": self.ok,
            "findings": [f.to_dict() for f in self.findings],
            "audit_errors": self.audit_errors,
        }
