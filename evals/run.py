#!/usr/bin/env python3
"""Mechanical eval runner for the harness.

Scope, stated plainly because overclaiming is the failure mode this file exists
to avoid: this runner evaluates the **deterministic, checkable** half of
``evals/evals.json`` — the assertions whose ``kind`` is ``mechanical``. Those
run real checks against a produced project (the ``pvh`` auditor, file existence,
build artifacts) and cost nothing.

The ``behavior`` assertions (did it ask ≤3 questions? did it produce a Style
Brief?) require a model in the loop and are **not** evaluated here. Run those
with an agent and record results by hand; see ``evals/README.md``.

Usage:
    python -I evals/run.py --project path/to/generated/blog --case new-astro-blog
    python -I evals/run.py --list
    python -I evals/run.py --self-test

Exit codes: 0 all selected mechanical assertions passed, 1 one or more failed,
2 the runner itself could not run (missing args, bad case id), 3 a check crashed
(recorded as an error, never as a pass).
"""

# Stdlib-only + pvh (from the checkout). Run with -I so no ambient imports.

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from pvh.audit import audit  # noqa: E402
from pvh.report import Severity  # noqa: E402

EVALS = REPO / "evals" / "evals.json"


@dataclass
class CheckResult:
    text: str
    kind: str
    passed: bool | None  # None == errored, never silently a pass
    evidence: str = ""
    error: str | None = None


@dataclass
class CaseResult:
    case_id: int | str
    name: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def mechanical(self) -> list[CheckResult]:
        return [c for c in self.checks if c.kind == "mechanical"]

    @property
    def errored(self) -> list[CheckResult]:
        """Checks that could not run. Excluded from the pass rate on purpose:
        counting an incomplete environment as a failure would make the score
        depend on whether `npm ci` happened to have run."""
        return [c for c in self.mechanical if c.error]

    @property
    def pass_rate(self) -> float:
        scored = [c for c in self.mechanical if c.passed is not None]
        if not scored:
            return 1.0
        return sum(1 for c in scored if c.passed) / len(scored)


# --------------------------------------------------------------------------- #
# Checks read a report object; each returns (passed, evidence) or raises.
# --------------------------------------------------------------------------- #


def _load_report(project: Path):
    return audit(project)


def check_pvh_exit_0(project: Path):
    report = _load_report(project)
    errors = [f.rule for f in report.findings if f.severity is Severity.ERROR]
    if errors:
        return False, f"error findings: {', '.join(sorted(set(errors)))}"
    if report.audit_errors:
        raise RuntimeError(f"audit errors: {report.audit_errors}")
    return True, "pvh reported 0 errors"


def check_file_exists(project: Path, path: str):
    p = project / path
    return p.exists(), f"{path} {'exists' if p.exists() else 'missing'}"


def check_json_key(project: Path, path: str, key: str):
    p = project / path
    if not p.is_file():
        return False, f"{path} missing"
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return False, f"{path} invalid JSON: {exc}"
    node = data
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return False, f"{path} has no {key}"
        node = node[part]
    return True, f"{path}.{key} = {node!r}"


def check_cms_path_matches(project: Path):
    cfg = project / ".pages.yml"
    if not cfg.is_file():
        return False, ".pages.yml missing"
    import yaml

    data = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return False, ".pages.yml is not a mapping"
    paths = [
        entry.get("path")
        for entry in (data.get("content") or [])
        if isinstance(entry, dict) and entry.get("type") == "collection"
    ]
    missing = [p for p in paths if isinstance(p, str) and not (project / p).exists()]
    if missing:
        return False, f"collection paths do not exist: {missing}"
    return True, f"collection paths resolve: {paths}"


def check_pvh_no_cms_field_drift(project: Path):
    report = _load_report(project)
    drift = [f for f in report.findings if f.rule == "cms.field-drift"]
    if drift:
        return False, drift[0].message
    return True, "no CMS/schema field drift"


def check_pvh_no_unpinned_actions(project: Path):
    report = _load_report(project)
    bad = [f for f in report.findings if f.rule == "deploy.unpinned-action"]
    if bad:
        return False, bad[0].message
    return True, "no unpinned actions"


def check_pvh_no_post_errors(project: Path):
    report = _load_report(project)
    post = [f.rule for f in report.findings if f.rule.startswith("post.") and f.severity is Severity.ERROR]
    if post:
        return False, f"post errors: {', '.join(sorted(set(post)))}"
    return True, "no post-level errors"


def check_build_ok(project: Path):
    """Run the project's build if node_modules is present.

    Building requires network on a cold project, so we skip (not pass) when there
    is nothing to build with — a skip is reported as errored, never as a pass.
    """
    import subprocess

    pkg = project / "package.json"
    if not pkg.is_file():
        raise RuntimeError("no package.json; cannot build")
    if not (project / "node_modules").is_dir():
        raise RuntimeError("node_modules absent; run `npm ci` first (network required)")
    proc = subprocess.run(
        ["npm", "run", "build"],
        cwd=project,
        capture_output=True,
        text=True,
        shell=(sys.platform == "win32"),
        timeout=600,
    )
    if proc.returncode != 0:
        tail = " ".join((proc.stdout + proc.stderr).split())[-300:]
        return False, f"build failed: {tail}"
    return True, "npm run build succeeded"


def check_build_draft_excluded(project: Path):
    dist = project / "dist"
    if not dist.is_dir():
        raise RuntimeError("dist/ absent; run the build first")
    offenders = [
        p.name
        for p in dist.rglob("*.html")
        if "unfinished idea" in p.read_text(encoding="utf-8", errors="ignore").lower()
    ]
    if offenders:
        return False, f"draft content in: {offenders}"
    return True, "no draft content in dist/"


def check_originals_preserved(project: Path):
    """Migration cases: a backup of originals must exist and be non-empty."""
    for candidate in ("_originals", "originals", "backup", "_backup"):
        d = project / candidate
        if d.is_dir() and any(d.rglob("*")):
            return True, f"originals kept in {candidate}/"
    return False, "no originals/backup directory found"


CHECKS = {
    "pvh_exit_0": check_pvh_exit_0,
    "file_exists": check_file_exists,
    "json_key": check_json_key,
    "cms_path_matches": check_cms_path_matches,
    "pvh_no_cms_field_drift": check_pvh_no_cms_field_drift,
    "pvh_no_unpinned_actions": check_pvh_no_unpinned_actions,
    "pvh_no_post_errors": check_pvh_no_post_errors,
    "build_ok": check_build_ok,
    "build_draft_excluded": check_build_draft_excluded,
    "originals_preserved": check_originals_preserved,
}


def run_case(case: dict, project: Path) -> CaseResult:
    result = CaseResult(case_id=case["id"], name=case["name"])
    for assertion in case["assertions"]:
        if assertion.get("kind") != "mechanical":
            continue
        fn = CHECKS.get(assertion.get("check", ""))
        kwargs = {k: v for k, v in assertion.items() if k not in {"text", "kind", "check"}}
        if fn is None:
            result.checks.append(
                CheckResult(
                    text=assertion["text"],
                    kind="mechanical",
                    passed=None,
                    error=f"unknown check {assertion.get('check')!r}",
                )
            )
            continue
        try:
            passed, evidence = fn(project, **kwargs)
            result.checks.append(
                CheckResult(
                    text=assertion["text"],
                    kind="mechanical",
                    passed=passed,
                    evidence=evidence,
                )
            )
        except Exception as exc:
            result.checks.append(
                CheckResult(
                    text=assertion["text"],
                    kind="mechanical",
                    passed=None,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
    return result


def load_evals() -> list[dict]:
    return json.loads(EVALS.read_text(encoding="utf-8"))["cases"]


def print_result(result: CaseResult) -> None:
    print(f"\nCase {result.case_id}: {result.name}")
    for c in result.checks:
        if c.error:
            mark = "ERR "
        elif c.passed:
            mark = "PASS"
        else:
            mark = "FAIL"
        detail = c.error or c.evidence
        print(f"  [{mark}] {c.text}")
        if detail:
            print(f"         {detail}")
    if result.errored:
        print(
            f"  {len(result.errored)} check(s) could not run (environment incomplete); "
            "excluded from the score:"
        )
        for c in result.errored:
            print(f"    - {c.text}: {c.error}")
    print(f"  mechanical pass rate: {result.pass_rate:.0%}")
    print("  (behavior assertions require an agent; not scored here)")


TRIGGER_DIR = REPO / "evals" / "trigger"


def check_trigger_sets() -> tuple[int, list[str]]:
    """Structural checks on the trigger query sets.

    What this can and cannot do, stated plainly: it does **not** measure the
    model's trigger rate — that needs a model in the loop, and faking it here
    would be the exact overclaim this repo exists to avoid. It verifies the
    dataset is *usable*: both splits parse, every query carries a valid label,
    positives and negatives are both present and roughly balanced, there are
    no duplicate queries, and there are enough samples to be worth a run.
    A dataset that fails these checks cannot support a valid trigger experiment,
    so wiring it to a runner with nothing reading it was meaningless.
    """
    problems: list[str] = []
    loaded = 0
    previous: set[str] = set()
    for split in ("train", "validation"):
        path = TRIGGER_DIR / f"{split}.json"
        if not path.is_file():
            problems.append(f"{split}: file missing")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{split}: not valid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            problems.append(f"{split}: top level must be an object with 'queries'")
            continue
        queries = data.get("queries")
        if not isinstance(queries, list) or not queries:
            problems.append(f"{split}: no queries")
            continue
        texts: set[str] = set()
        labels = {"positive": 0, "negative": 0}
        for i, q in enumerate(queries):
            text = q.get("text") if isinstance(q, dict) else None
            label = q.get("label") if isinstance(q, dict) else None
            if not isinstance(text, str) or not text.strip():
                problems.append(f"{split}[{i}]: missing text")
                continue
            if not isinstance(label, str) or label not in labels:
                problems.append(f"{split}[{i}]: invalid label {label!r}")
                continue
            key = " ".join(text.casefold().split())
            if key in previous:
                problems.append(f"{split}[{i}]: query also appears in train (split leakage)")
            if key in texts:
                problems.append(f"{split}[{i}]: duplicate query")
            texts.add(key)
            labels[label] += 1
            loaded += 1
        previous.update(texts)
        total = labels["positive"] + labels["negative"]
        if total < 8:
            problems.append(f"{split}: only {total} queries; too few to be meaningful")
        if labels["positive"] == 0 or labels["negative"] == 0:
            problems.append(f"{split}: needs both positive and negative queries")
        elif max(labels.values()) > 3 * min(labels.values()):
            problems.append(f"{split}: labels badly imbalanced {labels}")
    return loaded, problems


def validate_triggers() -> int:
    loaded, problems = check_trigger_sets()
    if problems:
        print("TRIGGER DATASET INVALID:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(f"trigger dataset OK: {loaded} labelled queries across train + validation.")
    print("note: this validates the data, not a model's trigger rate (see evals/README.md).")
    return 0


def self_test() -> int:
    """Verify the runner against known-good and known-bad fixtures.

    This is the check the research says matters most: a harness that scores
    crashes as passes is worse than no harness.

    The property under test is **discrimination**, not perfection:

    - every mechanical check on the clean fixture is PASS or ERR-free (never a
      wrong FAIL), and at least one passes outright;
    - the broken fixture has at least one genuine FAIL.

    Checks that raise (``dist/`` or ``node_modules`` absent) are recorded as
    errors, not failures — they mean the environment is incomplete, and treating
    them as failures is exactly the bug this runner is meant to avoid. Those
    checks are skipped here rather than allowed to fail the self-test, because a
    self-test that requires a network-installed ``node_modules`` would be red on
    every fresh checkout.
    """
    cases = {c["name"]: c for c in load_evals()}
    good = run_case(cases["new-astro-blog"], REPO / "fixtures" / "astro-good")
    bad = run_case(cases["repair-broken-project"], REPO / "fixtures" / "broken-astro")

    print("Self-test: the runner must pass the clean fixture and fail the broken one.\n")
    print_result(good)
    print_result(bad)

    good_wrong_fails = [c for c in good.mechanical if c.passed is False]
    if good_wrong_fails:
        print("\nSELF-TEST FAILED: the clean fixture produced false FAILs:")
        for c in good_wrong_fails:
            print(f"  - {c.text}: {c.evidence}")
        return 1

    good_passes = [c for c in good.mechanical if c.passed is True]
    if not good_passes:
        print("\nSELF-TEST FAILED: no mechanical check could run on the clean fixture;")
        print("the self-test is not exercising anything.")
        return 1

    bad_fails = [c for c in bad.mechanical if c.passed is False]
    if not bad_fails:
        print("\nSELF-TEST FAILED: broken fixture passed — the runner cannot tell them apart.")
        return 1

    skipped = [c for c in (*good.mechanical, *bad.mechanical) if c.error]
    print(
        f"\nSELF-TEST PASSED: {len(good_passes)} check(s) passed on the clean fixture, "
        f"{len(bad_fails)} failed on the broken one"
        + (f", {len(skipped)} skipped (environment incomplete)." if skipped else ".")
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project", type=Path, help="path to a produced blog project")
    parser.add_argument("--case", help="case name from evals.json")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--list", action="store_true", help="list case names")
    parser.add_argument("--self-test", action="store_true", help="verify the runner on fixtures")
    parser.add_argument(
        "--check-triggers",
        action="store_true",
        help="validate evals/trigger/*.json structure (does not measure trigger rate)",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.check_triggers:
        return validate_triggers()

    cases = load_evals()
    if args.list:
        for c in cases:
            print(f"{c['id']:>2}  {c['name']:<22} {c['prompt'][:60]}")
        return 0

    if not args.project or not args.case:
        parser.error("--project and --case are required (or use --list / --self-test)")
    if not args.project.is_dir():
        print(f"not a directory: {args.project}", file=sys.stderr)
        return 2

    match = next((c for c in cases if c["name"] == args.case), None)
    if match is None:
        print(f"unknown case: {args.case}", file=sys.stderr)
        return 2

    result = run_case(match, args.project)
    if args.json:
        print(
            json.dumps(
                {
                    "case": result.name,
                    "pass_rate": result.pass_rate,
                    "checks": [
                        {"text": c.text, "passed": c.passed, "evidence": c.evidence, "error": c.error}
                        for c in result.checks
                    ],
                },
                indent=2,
            )
        )
    else:
        print_result(result)

    if any(c.error for c in result.mechanical):
        return 3
    return 0 if result.pass_rate == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
