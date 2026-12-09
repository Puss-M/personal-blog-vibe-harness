# Personal Blog Vibe Harness

[![validate](https://github.com/Puss-M/personal-blog-vibe-harness/actions/workflows/validate.yml/badge.svg)](https://github.com/Puss-M/personal-blog-vibe-harness/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

An agent skill that builds personal blogs from a vague request — and a `pvh`
auditor that verifies the result instead of asserting it.

**Status: `v0.2.0`.** The reference project builds and passes every check below on
Astro 7.4.14 / Node 24 / Python 3.12. It has not yet been tested against a new
user with no technical background end to end; that trial is the top item on the
roadmap, and this README will say so until it happens.

## Three-minute demo: can the auditor tell a broken blog from a working one?

From a checkout with Python 3.11+ and PyYAML installed:

```sh
python -I scripts/audit.py fixtures/astro-good
python -I scripts/audit.py fixtures/broken-astro
python -I evals/run.py --self-test
python -I evals/run.py --check-triggers
```

The second command **should exit 1**: the broken example is missing a build
script, has an invalid CMS path, and includes a post with invalid frontmatter.
The self-test contrasts both fixtures. Build-dependent checks can be skipped
when dependencies or build output are missing; this is not a deployment test.
The last command checks labels, balance, and train/validation overlap, not model accuracy.

## What this is

Two halves that check each other.

1. **A skill** (`SKILL.md` + `references/`) that guides an agent through building
   a maintainable static blog by composing existing tools — Astro, Pages CMS,
   GitHub Pages — rather than writing a new framework.
2. **A deterministic auditor** (`pvh`) that reads a produced project and reports
   structural problems with stable rule ids, a JSON schema, and CI-gates exit
   codes.

The point of the second half is that the first half's claims are checkable. A
skill that says "the blog works" is worth nothing; a skill whose output passes a
named set of checks is worth something.

## Evidence

Everything below was run on this repo. Commands are reproducible.

| Check | Result | Command |
|---|---|---|
| Test suite | Regression and property tests | `pytest -q` |
| Branch coverage | **91%** | `pytest --cov=pvh` |
| Type check (strict) | **0 issues** | `mypy` |
| Lint | **clean** | `ruff check .` |
| Skill spec | **valid** | `python -I scripts/check_skill.py .` |
| Reference site build | **passes** | `npm run build` in `fixtures/astro-good` |
| Post-build assertions | **7/7 links resolve, no draft leak** | `node scripts/verify-build.mjs` |
| Auditor on clean fixture | **0 errors, exit 0** | `pvh fixtures/astro-good` |
| Auditor on broken fixture | **3 errors, exit 1** | `pvh fixtures/broken-astro` |
| Eval runner self-test | **distinguishes clean from broken** | `python -I evals/run.py --self-test` |

The eval runner's self-test is not decoration: it asserts that the evaluator
scores the broken fixture as failing. A harness that scores crashes as passes is
worse than no harness, and that failure mode is common enough to deserve a test.

One demonstration that the gate is load-bearing rather than decorative:
dependabot proposed bumping `typescript` to `7.0.2`, and CI rejected the PR with

```text
- **ERROR** `astro.typescript-v7` `package.json`: typescript@~7.0.2 breaks
  `astro check` (supports 5.x and 6.x only).
```

That rule exists because the failure was reproduced first (see
[`references/build-traps.md`](references/build-traps.md) §1), not inferred.

## Install

Run the auditor without installing it:

```bash
uvx --from git+https://github.com/Puss-M/personal-blog-vibe-harness pvh --version
```

Or from a checkout:

```bash
pip install -e .
pvh path/to/blog
```

Use the skill by copying this folder into your agent's skills directory:

```bash
git clone https://github.com/Puss-M/personal-blog-vibe-harness.git \
  ~/.claude/skills/personal-blog-vibe-harness
```

Then start a new session so the skill metadata is discovered.

## Quickstart

```bash
$ pvh fixtures/broken-astro
# Blog project audit

Root: `fixtures/broken-astro`
Detected stack: astro, pages-cms

3 error(s), 5 warning(s), 1 info, 0 ok

- **ERROR** `astro.build-script` `package.json`: astro project has no `build` script …
  - fix: Add `"scripts": {"build": "...", ...}` …
- **ERROR** `post.frontmatter` `src/content/blog/bad.md`: frontmatter contains an
  impossible date: month must be in 1..12 …
  - fix: Use a real calendar date (e.g. 2026-03-01), or quote the value.
```

## CLI

```text
pvh [PROJECT_ROOT] [--json] [--fail-on error|warn|never]
                   [--only PREFIX] [--ignore PREFIX] [--version]
```

| Exit | Meaning |
|---|---|
| 0 | no finding at or above `--fail-on` |
| 1 | findings at or above `--fail-on` |
| 2 | usage error |
| 3 | the audit itself failed (rule crash, unreadable tree) |

Exit 3 exists so that a crashed rule can never be mistaken for a clean project.
`--json` emits one object matching [`schemas/report-1.json`](schemas/report-1.json).

### What it checks

Rules are grouped by area; each has a stable id. The full list is in
[`src/pvh/audit.py`](src/pvh/audit.py).

| Area | Examples |
|---|---|
| `package.*`, `astro.*` | build/dev scripts, content config location, `site`/`base`, **TypeScript 7 breaks `astro check`** |
| `post.*` | impossible dates, duplicate slugs, unknown keys, missing images, draft leaks |
| `cms.*` | `.pages.yml` schema validity, path existence, field drift from the content schema |
| `deploy.*` | actions pinned to commit SHAs, empty workflow dir |
| `design.*`, `hygiene.*` | design tokens exist, no scattered hex literals, `.gitignore`, committed secrets |

### What it deliberately does not do

It does not build the site, fetch URLs, or run `npm`. Those belong in a real
build. `pvh` is the fast, offline, CI-safe half. See
[ADR-0003](docs/adr/0003-structural-audit-scope.md).

## Repository layout

```text
personal-blog-vibe-harness/
├── SKILL.md                 # the skill (132 lines, ~1.5k tokens)
├── references/              # read on demand
│   ├── astro-reference-project.md
│   ├── build-traps.md       # ten reproduced failure modes
│   ├── cms-deployment.md
│   ├── stack-routes.md
│   ├── visual-style-discovery.md
│   └── maintenance-playbooks.md
├── assets/                  # templates copied into a user's project
├── src/pvh/                 # the auditor
├── tests/                   # 96 tests
├── fixtures/                # 3 golden projects (1 clean, 2 broken)
├── evals/                   # eval cases + mechanical runner
├── scripts/check_skill.py   # spec validator (stdlib only)
├── schemas/report-1.json    # the JSON contract
└── docs/adr/                # four decisions, including rejected options
```

## Development

```bash
uv venv && uv pip install -e ".[dev]"
ruff check . && ruff format --check .
mypy
pytest -q
python -I scripts/check_skill.py .
python -I evals/run.py --self-test
```

CI runs all of the above on three operating systems and three Python versions.
The Windows job is load-bearing: a self-referential **junction** looks like a
directory and is not a symlink, so a naive file walker loops forever — a bug that
cannot reproduce on Linux. [`tests/test_fs.py`](tests/test_fs.py) guards it.

## Status and limits

- **Proven:** the reference project builds; the auditor is tested, typed, and
  runs on three OSes; every check in the table above passes.
- **Not proven:** that a non-coder, given only the skill, produces a site that
  passes. That requires a real trial, which has not happened.
- **Perishable:** the stack table in `references/stack-routes.md` reflects late
  2026 and will rot. Re-verify versions before trusting them.
- **Out of scope:** apps with auth or a database, e-commerce, docs sites with
  versioned API references.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
Decisions and rejected options are recorded in [docs/adr/](docs/adr/).

## License

MIT — see [LICENSE](LICENSE).
