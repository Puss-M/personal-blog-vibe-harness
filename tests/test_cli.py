"""CLI tests: the exit-code contract and the ``--json`` guarantee.

The exit codes are a public API — CI scripts and the eval harness branch on
them. Each one is asserted explicitly.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pvh import REPORT_SCHEMA_VERSION, __version__
from pvh.cli import EXIT_FINDINGS, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE, main

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_usage_error_exit_2():
    with pytest.raises(SystemExit) as exc:
        main(["--nope"])
    assert exc.value.code == EXIT_USAGE


def test_missing_directory_exit_2(tmp_path: Path, capsys):
    code = main([str(tmp_path / "does-not-exist")])
    assert code == EXIT_USAGE
    assert "not a directory" in capsys.readouterr().err


def test_clean_project_exit_0(capsys):
    code = main([str(REPO_ROOT / "fixtures" / "astro-good")])
    assert code == EXIT_OK


def test_error_findings_exit_1(capsys):
    code = main([str(REPO_ROOT / "fixtures" / "broken-astro")])
    assert code == EXIT_FINDINGS


def test_fail_on_never_always_0(capsys):
    code = main([str(REPO_ROOT / "fixtures" / "broken-astro"), "--fail-on", "never"])
    assert code == EXIT_OK


def test_fail_on_warn(tmp_path: Path, capsys):
    # A project with only warnings (no .gitignore) and no errors.
    root = tmp_path / "warnonly"
    root.mkdir()
    (root / "content").mkdir()
    (root / "content" / "a.md").write_text("---\ntitle: A\ndate: 2026-01-01\n---\nx")
    assert main([str(root), "--fail-on", "error"]) == EXIT_OK
    assert main([str(root), "--fail-on", "warn"]) == EXIT_FINDINGS


def test_json_output_is_valid_and_versioned(capsys):
    code = main([str(REPO_ROOT / "fixtures" / "broken-astro"), "--json"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["schema_version"] == REPORT_SCHEMA_VERSION
    assert data["ok"] is False
    assert isinstance(data["findings"], list)
    assert code == EXIT_FINDINGS


def test_json_goes_to_stdout_only(capsys):
    main([str(REPO_ROOT / "fixtures" / "astro-good"), "--json"])
    captured = capsys.readouterr()
    assert captured.err == ""
    json.loads(captured.out)  # must parse cleanly with nothing prepended


def test_only_filter(capsys):
    main([str(REPO_ROOT / "fixtures" / "broken-astro"), "--json", "--only", "cms."])
    data = json.loads(capsys.readouterr().out)
    assert data["findings"]
    assert all(f["rule"].startswith("cms.") for f in data["findings"])


def test_ignore_filter(capsys):
    main([str(REPO_ROOT / "fixtures" / "broken-astro"), "--json", "--ignore", "cms."])
    data = json.loads(capsys.readouterr().out)
    assert not any(f["rule"].startswith("cms.") for f in data["findings"])


def test_markdown_output_mentions_hints(capsys):
    main([str(REPO_ROOT / "fixtures" / "broken-astro")])
    out = capsys.readouterr().out
    assert "fix:" in out
    assert "Detected stack:" in out


def test_internal_error_exit_3(tmp_path: Path, monkeypatch, capsys):
    import pvh.cli as cli_mod

    def boom(_root):
        raise RuntimeError("synthetic")

    monkeypatch.setattr(cli_mod, "audit", boom)
    code = main([str(tmp_path)])
    assert code == EXIT_INTERNAL
    assert "audit failed" in capsys.readouterr().err


def test_audit_errors_exit_3(tmp_path: Path, monkeypatch, capsys):
    """If a rule crashes, the CLI must report it as an internal failure, not
    silently claim the project is clean."""
    import pvh.cli as cli_mod
    from pvh.report import Report

    fake = Report(root=str(tmp_path))
    fake.audit_errors.append("check_x: boom")
    monkeypatch.setattr(cli_mod, "audit", lambda _r: fake)
    assert main([str(tmp_path)]) == EXIT_INTERNAL
