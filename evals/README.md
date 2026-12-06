# Evals

Two different things live here, and conflating them is how eval harnesses lie.

## 1. Mechanical assertions (`evals.json`, scored by `run.py`)

Deterministic checks against a produced project: the auditor's exit code, file
existence, build artifacts, CMS path agreement. They cost nothing, run in CI,
and are scored:

```bash
python -I evals/run.py --project fixtures/astro-good --case new-astro-blog
python -I evals/run.py --self-test   # proves the runner can tell clean from broken
```

`--self-test` is the guard that matters: it asserts the runner *fails* the
broken fixture, so a harness that scores crashes as passes cannot ship.

## 2. Behavior assertions (needs a model — **not** scored by `run.py`)

"How many questions did it ask?", "did it produce a Style Brief?" require an
agent in the loop. `run.py` does not score these and does not pretend to. Run
them by hand against a real session and record the results in the PR that
changes the skill.

## 3. Trigger dataset (`evals/trigger/*.json`)

`train.json` and `validation.json` hold labelled should-trigger / should-not
queries (realistic phrasing, typos, near-misses that share vocabulary but need
a different capability).

What is automated: **structure only.**

```bash
python -I evals/run.py --check-triggers
```

This verifies both splits parse, every query has a valid label, positives and
negatives both appear and are roughly balanced, there are no duplicates, and
each split has enough samples to be meaningful. Before this existed the split
was broken in a way nothing caught: `train.json` was 100% positive and
`validation.json` was 100% negative, so neither split could compute a
precision or a recall. A dataset nothing reads is a dataset that silently rots.

What is **not** automated: the model's actual trigger rate. That needs a model
in the loop. Protocol:

- 3 runs per query.
- A positive query passes if it triggers in > 50% of runs.
- A negative query passes if it triggers in < 50% of runs.
- Record per-split pass counts in the PR. Do not report a single aggregate
  number that hides a split failing.
