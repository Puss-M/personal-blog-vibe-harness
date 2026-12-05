"""Tests for the filesystem walker.

The junction test is the point of this file: a self-referential Windows junction
looks like a directory and is not a symlink, so a naive walker loops forever.
This cannot be caught on Linux CI, which is exactly why it is tested here.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from pvh.fs import PRUNED_DIRS, read_text, rel, safe_iter_files


def test_walks_files_deterministically(tmp_path: Path):
    (tmp_path / "b.md").write_text("b")
    (tmp_path / "a.md").write_text("a")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.md").write_text("c")

    names = [p.name for p in safe_iter_files(tmp_path)]
    assert names == ["a.md", "b.md", "c.md"]


def test_prunes_node_modules(tmp_path: Path):
    (tmp_path / "keep.md").write_text("x")
    nm = tmp_path / "node_modules" / "pkg"
    nm.mkdir(parents=True)
    (nm / "index.js").write_text("x")

    names = [p.name for p in safe_iter_files(tmp_path)]
    assert names == ["keep.md"]


def test_astro_public_is_source_not_pruned(tmp_path: Path):
    (tmp_path / "astro.config.mjs").write_text("export default {}")
    media = tmp_path / "public" / "media"
    media.mkdir(parents=True)
    (media / "pic.jpg").write_text("x")

    names = [p.name for p in safe_iter_files(tmp_path)]
    assert "pic.jpg" in names


def test_hugo_public_is_pruned(tmp_path: Path):
    (tmp_path / "hugo.toml").write_text("title = 'x'")
    pub = tmp_path / "public"
    pub.mkdir()
    (pub / "index.html").write_text("x")
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "a.md").write_text("x")

    names = [p.name for p in safe_iter_files(tmp_path)]
    assert "index.html" not in names
    assert "a.md" in names


def test_max_depth_bound(tmp_path: Path):
    deep = tmp_path
    for i in range(6):
        deep = deep / f"d{i}"
    deep.mkdir(parents=True)
    (deep / "deep.md").write_text("x")

    names = [p.name for p in safe_iter_files(tmp_path, max_depth=2)]
    assert "deep.md" not in names


def test_missing_root_yields_nothing(tmp_path: Path):
    assert list(safe_iter_files(tmp_path / "nope")) == []


def test_pruned_dirs_are_documented_set():
    # Guard against accidental removal of the noisy-dir list.
    assert "node_modules" in PRUNED_DIRS
    assert ".git" in PRUNED_DIRS


class TestJunctionLoop:
    """Windows junction self-reference must not cause an infinite walk."""

    @pytest.mark.skipif(sys.platform != "win32", reason="junction is Windows-only")
    def test_self_referential_junction_pruned(self, tmp_path: Path):
        real = tmp_path / "real"
        real.mkdir()
        (real / "a.md").write_text("x")
        loop = real / "loop"

        result = subprocess.run(
            f'cmd /c mklink /J "{loop}" "{real}"',
            shell=True,
            capture_output=True,
        )
        if result.returncode != 0 or not loop.exists():
            pytest.skip("cannot create junction in this environment")

        files = [p.name for p in safe_iter_files(tmp_path)]
        assert files == ["a.md"], f"junction was descended into: {files}"


class TestReadText:
    def test_bom_stripped(self, tmp_path: Path):
        p = tmp_path / "bom.md"
        p.write_bytes(b"\xef\xbb\xbfhello")
        assert read_text(p) == "hello"

    def test_binary_rejected(self, tmp_path: Path):
        p = tmp_path / "bin.dat"
        p.write_bytes(b"\x00\x01\x02binary")
        assert read_text(p) == ""

    def test_nonexistent_returns_empty(self, tmp_path: Path):
        assert read_text(tmp_path / "nope") == ""

    def test_crlf_normalized(self, tmp_path: Path):
        p = tmp_path / "crlf.md"
        p.write_bytes(b"a\r\nb\r\n")
        assert read_text(p) == "a\nb\n"


def test_rel_is_posix(tmp_path: Path):
    p = tmp_path / "a" / "b.md"
    p.parent.mkdir()
    p.write_text("x")
    assert rel(tmp_path, p) == "a/b.md"
    assert os.sep not in rel(tmp_path, p) or os.sep == "/"
