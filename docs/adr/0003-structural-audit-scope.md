# ADR-0003: The auditor is structural only; it does not build or fetch

## Context

"Verify the blog works" could mean many things: run the build, crawl the live
site, check Lighthouse scores, validate HTML. Each is valuable and each costs
time, network access, or a browser.

## Options considered

1. **Full verification:** build, serve, crawl, audit accessibility and
   performance. Highest confidence, slowest, needs network and a browser.
2. **Structural audit only:** parse config, frontmatter, and workflow files;
   check paths and schema agreement. Fast, offline, deterministic.
3. **Advisory only:** no checks, rely on the agent's judgement.

## Decision

Option 2 for `pvh`, with the explicit instruction in `SKILL.md` that a structural
pass does **not** replace a real build. The reference project ships its own
post-build assertions (`scripts/verify-build.mjs`) for the parts that need a real
build.

## Consequences

- `pvh` misses classes of bug that only appear at build or runtime (wrong image
  optimization, hydration errors, broken CSS). This is stated in the README.
- It catches the failure modes that recur most often in generated projects, and
  it runs in about a second with no network.
- The two layers are complementary and the boundary is documented rather than
  blurred.
