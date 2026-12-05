# Contributing

## Setup

```bash
uv venv && uv pip install -e ".[dev]"
```

## Before opening a PR

```bash
ruff check . && ruff format --check .
mypy
pytest -q
python -I scripts/check_skill.py .
python -I evals/run.py --self-test
```

CI runs the same commands on Linux, macOS, and Windows. Do not skip the Windows
run — it is the only place a junction-walking bug shows up.

## Changing a rule

- Rule ids are a public contract. Renaming one is a breaking change; bump the
  minor version and note it in `CHANGELOG.md`.
- Add a test that asserts the id, and a fixture that triggers it.
- If the report shape changes, update `schemas/report-1.json` and
  `REPORT_SCHEMA_VERSION` in the same commit.

## Changing `SKILL.md`

- Keep the trigger clause at the start of the description.
- Keep the body under 500 lines and about 5k tokens; `check_skill.py` enforces it.
- Verify every `references/…` path you mention exists.

## Recording decisions

If your change rejects an alternative that a reader might reasonably expect, add
an ADR in `docs/adr/`. The record of *why not* is often more valuable than the
record of *what*.

## Use of AI

AI-assisted contributions are welcome. You are responsible for understanding and
being able to defend every line you submit, including its tests. Say so in the PR
if a substantial part was generated.
