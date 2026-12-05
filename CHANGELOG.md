# Changelog

All notable changes to this project. Format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/); this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] — 0.2.0 (not yet tagged)

A verification layer, and the first honest measurement of whether any of this
works. Tagged 0.2.0 once a non-coder trial has run; until then this is the
unreleased state of main.

### Added

- `pvh`, a deterministic structural auditor, as an installable package with a
  `pvh` console script. Rules for package scripts, Astro content config location
  and `site`/`base`, post frontmatter (impossible dates, duplicate slugs, unknown
  keys, missing images), `.pages.yml` validity and drift, unpinned actions, and
  design-token hygiene.
- Stable JSON report with a published schema (`schemas/report-1.json`) and a four
  value exit-code contract (0/1/2/3), so a crashed rule can never read as clean.
- Test suite: 96 tests, 91% branch coverage, `mypy --strict` clean. Includes
  property-based fuzzing of the frontmatter parser and a Windows junction test.
- Eval harness: six cases, positive/negative trigger query sets, and a mechanical
  runner whose self-test asserts it scores a broken project as failing.
- `scripts/check_skill.py`, a stdlib-only validator for the Agent Skills
  contract, run in CI.
- CI (`validate.yml`): spec validation, a 3-OS × 3-Python test matrix, and
  fixture conformance, with every action pinned to a commit SHA.
- Three golden fixtures: one that builds, two that fail in specific ways.
- Reference project verified on Astro 7.4.14 (build passes; draft excluded; all
  internal links resolve).
- `references/build-traps.md`: ten failure modes reproduced on the fixtures.
- ADRs 0001–0004, SECURITY, CONTRIBUTING, issue and PR templates, dependabot.

### Changed

- `SKILL.md` rewritten against the skill spec: the trigger clause is now the
  first word of the description, a boundary clause was added, and the body was
  cut to 132 lines (~1.5k tokens).
- `references/stack-routes.md` and `references/cms-deployment.md` rewritten
  against verified late-2026 facts, including tools to stop recommending.

### Fixed

- The `7894b0a` commit claimed a CI workflow and badges that did not exist. The
  workflow and the badges now exist, so the claim is true rather than removed.

### Removed

- `scripts/audit_blog_project.py`, replaced by `pvh` behind `scripts/audit.py`.

## [0.1.0-alpha] - 2026-10-25

Initial skill: workflow guidance, stack routes, visual-style discovery,
maintenance playbooks, and a structural audit script. Suitable for self-use.
