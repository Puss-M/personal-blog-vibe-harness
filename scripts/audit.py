#!/usr/bin/env python3
"""Run the ``pvh`` auditor from a checkout, without installing it.

This shim keeps `pvh .` runnable for someone who cloned the skill folder but did
not `pip install` anything. It adds ``src/`` to the front of ``sys.path`` and
delegates to the real entry point, so behaviour is identical to the installed
console script.

For normal use, prefer ``pipx run pvh`` or ``uvx --from <repo> pvh``.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir():
    sys.path.insert(0, str(_SRC))

from pvh.cli import main  # noqa: E402  (path set up above by design)

if __name__ == "__main__":
    raise SystemExit(main())
