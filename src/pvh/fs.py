"""Safe, deterministic filesystem access.

The auditor must never hang, never recurse into ``node_modules``/``dist``, never
follow a symlink loop, and never raise on a permission error partway through a
walk.

Windows traps this module exists to avoid:

* A **junction** reports ``is_dir(follow_symlinks=False) == True`` and
  ``is_symlink() == False``, so the obvious "skip symlinks" check still
  descends into it — and a self-referential junction is an infinite loop.
  The only reliable test is the reparse-point file attribute (or
  ``is_junction()`` on 3.12+).
* NTFS is case-insensitive: ``TARGET`` and ``target`` are the same file, so
  sets of paths must be keyed case-insensitively to avoid duplicate findings on
  Windows/macOS that never appear on Linux.
* ``read_text(encoding="utf-8")`` on a JSON file with a BOM raises
  ``JSONDecodeError``; JSON must be parsed from bytes or with ``utf-8-sig``.
"""

from __future__ import annotations

import os
import stat
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

#: Directory names that are never interesting for a structural audit and can be
#: enormous. Pruned at walk time, not filtered afterwards.
PRUNED_DIRS: frozenset[str] = frozenset(
    {
        "node_modules",
        ".git",
        ".svn",
        ".hg",
        "dist",
        "build",
        "public",  # Hugo/Astro build output in some layouts; see note below
        ".astro",
        ".next",
        ".nuxt",
        ".cache",
        ".turbo",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "vendor",
    }
)

#: ``public/`` is genuinely a *source* directory in Astro (static assets), so we
#: only prune it when it is acting as build output. Astro's is input; Hugo's is
#: output. Disambiguate by the presence of an Astro config.
_ASTRO_MARKERS = ("astro.config.mjs", "astro.config.ts", "astro.config.js")

_FILE_ATTRIBUTE_REPARSE_POINT = 0x400

_HAS_IS_JUNCTION = sys.version_info >= (3, 12)


def _is_reparse_point(entry: os.DirEntry[str]) -> bool:
    """True for symlinks, junctions, and any other Windows reparse point.

    On POSIX this is just a symlink check. On Windows the file-attribute test is
    the only one that catches junctions.
    """
    try:
        info = entry.stat(follow_symlinks=False)
    except OSError:
        return True  # cannot stat it; treat as unsafe to descend
    if os.name != "nt":
        return stat.S_ISLNK(info.st_mode)
    attrs = getattr(info, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _is_astro(root: Path) -> bool:
    return any((root / marker).is_file() for marker in _ASTRO_MARKERS)


def safe_iter_files(root: Path, *, max_depth: int = 12) -> Iterator[Path]:
    """Yield files under ``root`` deterministically, pruning noisy directories.

    - Directory symlinks and junctions are never descended into (no loops).
    - Permission errors and vanished files are swallowed, not raised.
    - Output order is sorted so reports are byte-for-byte reproducible.
    - Iterative, not recursive, so a pathological tree cannot blow the stack.
    """
    if not root.is_dir():
        return

    astro = _is_astro(root)

    def _entries(dirpath: Path) -> list[os.DirEntry[str]]:
        try:
            return sorted(os.scandir(dirpath), key=lambda e: e.name)
        except OSError:
            return []

    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        dirpath, depth = stack.pop()
        if depth > max_depth:
            continue
        subdirs: list[tuple[Path, int]] = []
        for entry in _entries(dirpath):
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if _is_reparse_point(entry):
                    continue
                name = entry.name
                if name in PRUNED_DIRS:
                    if name == "public" and astro:
                        subdirs.append((Path(entry.path), depth + 1))
                    continue
                subdirs.append((Path(entry.path), depth + 1))
            else:
                try:
                    if entry.is_file(follow_symlinks=False):
                        yield Path(entry.path)
                except OSError:
                    continue
        # Reverse so that popping yields ascending order.
        stack.extend(reversed(subdirs))


def read_text(path: Path, *, limit: int = 2_000_000) -> str:
    """Read a text file defensively.

    Returns ``""`` on any failure. A leading BOM is stripped (it otherwise makes
    the first frontmatter ``---`` fail to register). Binary files are rejected
    by a NUL-byte sniff rather than silenced with ``errors="ignore"``, which
    would let corrupt files pass validation.
    """
    try:
        with path.open("rb") as fh:
            raw = fh.read(limit)
    except OSError:
        return ""
    if b"\x00" in raw[:8192]:
        return ""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_bytes(path: Path, *, limit: int = 2_000_000) -> bytes:
    try:
        with path.open("rb") as fh:
            return fh.read(limit)
    except OSError:
        return b""


def path_key(path: Path) -> str:
    """A case-insensitive key for deduplicating paths across filesystems."""
    return os.path.normcase(str(path))


def rel(root: Path, path: Path) -> str:
    """Project-relative POSIX-style path, for stable cross-platform reports."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


@dataclass(frozen=True, slots=True)
class ProjectPaths:
    """Common paths in one project, computed once."""

    root: Path

    def has(self, *parts: str) -> bool:
        return self.root.joinpath(*parts).exists()

    def read(self, *parts: str) -> str:
        return read_text(self.root.joinpath(*parts))

    def files_with_suffix(self, suffix: str) -> list[Path]:
        return [p for p in safe_iter_files(self.root) if p.suffix == suffix]
