"""pvh — deterministic structural auditor for personal blog projects."""

from __future__ import annotations

__version__ = "0.2.0"

#: Bumped whenever the JSON report shape changes in a breaking way.
#: Consumers (CI, editors, the eval harness) pin against this.
REPORT_SCHEMA_VERSION = 1

__all__ = ["REPORT_SCHEMA_VERSION", "__version__"]
