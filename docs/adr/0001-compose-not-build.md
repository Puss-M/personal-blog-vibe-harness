# ADR-0001: Compose existing tools; never build a blog framework or CMS

## Context

A harness that helps people build blogs will constantly tempt its author to write
"just a little" routing, "just a little" admin UI, "just a little" build logic.
Each increment is individually reasonable and collectively creates a framework
that nobody maintains.

## Options considered

1. **Build a bespoke minimal blog generator and admin panel.** Full control,
   no dependency churn.
2. **Compose Astro/Hugo + a Git-based CMS + a static host.** Accept their
   constraints, inherit their maintenance.
3. **Hosted SaaS platform.** Least control, most lock-in.

## Decision

Option 2. The harness configures and orchestrates mature tools. It does not
implement content routing, editing UI, or build tooling.

## Consequences

- We inherit upstream bugs and breaking changes (see `references/build-traps.md`),
  so version pins and a stack-status table are mandatory maintenance.
- The skill is small: its value is judgement and verification, not code volume.
- If Astro or Pages CMS dies, the harness needs a new route, not a rewrite.
