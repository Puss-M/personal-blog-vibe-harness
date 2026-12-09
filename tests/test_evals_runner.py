"""Tests for the gatekeeping scripts themselves.

The rest of the suite tests the product. This file tests the *judges*: the
skill-spec checker and the eval runner. A verification layer nobody verifies is
how "green" becomes a lie.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load_run_py():
    """Import `evals/run.py` by path — it is a script, not an installed module."""
    path = REPO / "evals" / "run.py"
    sys.path.insert(0, str(REPO / "src"))
    spec = importlib.util.spec_from_file_location("_eval_run", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves annotations via sys.modules[cls.__module__]; the
    # module has to be registered before exec_module or the decorator explodes.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runpy = _load_run_py()


def _write_sets(tmp_path: Path, train: list[dict], validation: list[dict]) -> None:
    (tmp_path / "train.json").write_text(
        json.dumps({"skill": "x", "split": "train", "queries": train}), encoding="utf-8"
    )
    (tmp_path / "validation.json").write_text(
        json.dumps({"skill": "x", "split": "validation", "queries": validation}), encoding="utf-8"
    )


@pytest.fixture
def trigger_dir(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(runpy, "TRIGGER_DIR", tmp_path)
    return tmp_path


def _balanced(n: int = 10, prefix: str = "train") -> list[dict]:
    out = []
    for i in range(n):
        out.append({"text": f"{prefix} positive query number {i}", "label": "positive"})
        out.append({"text": f"{prefix} negative query number {i}", "label": "negative"})
    return out


class TestTriggerDatasetChecks:
    def test_balanced_sets_pass(self, trigger_dir: Path):
        _write_sets(trigger_dir, _balanced(), _balanced(8, "validation"))
        _, problems = runpy.check_trigger_sets()
        assert problems == []

    def test_single_label_split_is_rejected(self, trigger_dir: Path):
        """The exact bug this check was written for: a 100%-positive split
        cannot produce a precision, so it must not be accepted."""
        only_pos = [{"text": f"p{i}", "label": "positive"} for i in range(10)]
        _write_sets(trigger_dir, only_pos, _balanced())
        _, problems = runpy.check_trigger_sets()
        assert any("both positive and negative" in p for p in problems)

    def test_duplicate_queries_are_rejected(self, trigger_dir: Path):
        rows = _balanced()
        rows.append({"text": rows[0]["text"], "label": "positive"})
        _write_sets(trigger_dir, rows, _balanced())
        _, problems = runpy.check_trigger_sets()
        assert any("duplicate" in p for p in problems)

    def test_invalid_label_is_rejected(self, trigger_dir: Path):
        rows = _balanced()
        rows[0] = {"text": "something", "label": "maybe"}
        _write_sets(trigger_dir, rows, _balanced())
        _, problems = runpy.check_trigger_sets()
        assert any("invalid label" in p for p in problems)

    def test_too_few_samples_are_rejected(self, trigger_dir: Path):
        _write_sets(trigger_dir, _balanced(2), _balanced(2))
        _, problems = runpy.check_trigger_sets()
        assert any("too few" in p for p in problems)

    def test_malformed_json_is_reported_not_raised(self, trigger_dir: Path):
        (trigger_dir / "train.json").write_text("{not json", encoding="utf-8")
        (trigger_dir / "validation.json").write_text("[]", encoding="utf-8")
        _, problems = runpy.check_trigger_sets()
        assert any("not valid JSON" in p for p in problems)

    def test_shipped_dataset_is_valid(self):
        """The real dataset in the repo must satisfy the checks."""
        _, problems = runpy.check_trigger_sets()
        assert problems == []

    def test_cli_exit_codes(self, trigger_dir: Path, capsys):
        _write_sets(trigger_dir, _balanced(), _balanced(prefix="validation"))
        assert runpy.main(["--check-triggers"]) == 0
        _write_sets(trigger_dir, _balanced(2), _balanced(2))
        assert runpy.main(["--check-triggers"]) == 1

    def test_split_leakage_ignores_case_and_whitespace(self, trigger_dir: Path):
        train = _balanced()
        validation = _balanced(prefix="validation")
        validation[0]["text"] = "   ".join(train[0]["text"].upper().split())
        _write_sets(trigger_dir, train, validation)
        assert any("split leakage" in p for p in runpy.check_trigger_sets()[1])

    def test_non_string_label_is_reported(self, trigger_dir: Path):
        rows = _balanced()
        rows[0]["label"] = ["positive"]
        _write_sets(trigger_dir, rows, _balanced(prefix="validation"))
        assert any("invalid label" in p for p in runpy.check_trigger_sets()[1])
