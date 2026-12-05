# ADR-0002: Follow the Agent Skills folder + frontmatter contract exactly

## Context

Hosts load a skill by reading its `name` and `description` first, then the
`SKILL.md` body on trigger. They truncate descriptions, cap the body, and may
reject unknown frontmatter keys outright. A skill that violates these rules fails
*silently*: it loads, but never auto-triggers, or loses half its instructions
after a context compaction.

## Options considered

1. **Free-form prompt document.** Simplest to write, invisible to hosts.
2. **Exact spec compliance, validated in CI.** More constraints, portable.
3. **Spec plus custom fields** for extra metadata. Risk: some hosts hard-fail on
   unknown keys.

## Decision

Option 2, with only the six spec fields (`name`, `description`, `license`,
`compatibility`, `metadata`, `allowed-tools`). The trigger clause is the first
word of the description; a boundary clause ("Do not use for …") immediately
follows. `scripts/check_skill.py` enforces every rule in CI, so the claim "the
skill is valid" is reproducible.

## Consequences

- The description must stay short enough to survive truncation, which forces
  discipline about what the skill *is*.
- Any new field requires checking host support first.
- The validator is stdlib-only so CI needs no install step.
