"""Shared fixtures.

Fixture projects are copied (never mutated in place) so tests can write into a
scratch tree without touching the versions checked into git.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def astro_good(tmp_path: Path) -> Path:
    dest = tmp_path / "astro-good"
    shutil.copytree(
        FIXTURES / "astro-good",
        dest,
        ignore=shutil.ignore_patterns("node_modules", "dist", ".astro", "package-lock.json"),
    )
    return dest


@pytest.fixture
def broken_astro(tmp_path: Path) -> Path:
    dest = tmp_path / "broken-astro"
    shutil.copytree(FIXTURES / "broken-astro", dest)
    return dest


@pytest.fixture
def broken_hugo(tmp_path: Path) -> Path:
    dest = tmp_path / "broken-hugo"
    shutil.copytree(FIXTURES / "broken-hugo", dest)
    return dest


def write(path: Path, text: str) -> Path:
    """Write ``text`` to ``path``, creating parents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def write_file():
    """Fixture form of :func:`write`, so test modules need no cross-import."""
    return write


@pytest.fixture
def make_project(tmp_path: Path):
    """Factory for minimal ad-hoc projects.

    ``make_project({"package.json": "...", "astro.config.mjs": "..."})``
    """
    counter = {"n": 0}

    def _make(files: dict[str, str], name: str | None = None) -> Path:
        counter["n"] += 1
        root = tmp_path / (name or f"proj{counter['n']}")
        root.mkdir(parents=True, exist_ok=True)
        for relpath, content in files.items():
            write(root / relpath, content)
        return root

    return _make
