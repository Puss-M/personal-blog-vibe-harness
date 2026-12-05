# Security Policy

## What is in scope

- Arbitrary code execution or file writes triggered by auditing a malicious
  project (e.g. a crafted filename or frontmatter escaping its directory).
- Denial of service against the auditor (unbounded recursion, memory exhaustion)
  from a hostile directory tree.
- Secrets committed to this repository.

## What is not in scope

- The content of a blog the harness generates. That is the user's content.
- Vulnerabilities in Astro, Pages CMS, npm packages, or GitHub Actions. Report
  those upstream; we will pin or document around them.
- Issues that require an attacker to already control the project being audited.

## Reporting

Open a private security advisory at
`https://github.com/Puss-M/personal-blog-vibe-harness/security/advisories/new`.
Do not open a public issue for a vulnerability. Expect an initial response within
a week.

## Design notes

The auditor never executes project code, never fetches URLs, and never follows
symlinks or junctions out of the tree it was given. These are deliberate
constraints; a change that relaxes them needs an ADR.
