---
name: personal-blog-vibe-harness
description: Use when someone asks to vibe-code, build, launch, restyle, repair, or migrate a personal blog, essay site, notes site, writing archive, or portfolio blog — especially a non-coder who wants to publish without touching Git, Node, frontmatter, or build logs. Also use when making an existing Markdown blog editable in a browser (Pages CMS), when a generated Astro or Hugo project has a broken build, or when a blog needs deployment to GitHub Pages or Cloudflare Pages. Ships a deterministic `pvh` auditor to verify the result. Do not use for full-stack web apps, e-commerce, authenticated dashboards, documentation sites with versioned APIs, or marketing landing pages.
license: LicenseRef-Puss-M-No-Claude-1.0
compatibility: Requires Python 3.11+ for the bundled auditor and Node.js 22+ / npm for local site builds. Network access is needed for npm install, GitHub, Cloudflare, and Pages CMS sign-in; account actions are always completed by the user.
---

# Personal Blog Vibe Harness

A harness for turning a vague "I want a blog" into a site the person can still
maintain in six months, without teaching them Git, Node, or design vocabulary.

## Operating contract

1. **Compose, don't build.** Never write a blog framework, CMS, or hosting layer.
   Use Astro (or HugoBlox for academic/profile sites), Pages CMS, and GitHub or
   Cloudflare Pages. If you feel like writing page-routing or admin code, stop.
2. **Verify, don't assert.** Run `pvh` after any structural change and report its
   actual output. A claim that "it should work" is not a handoff.
3. **Discover style, don't impose it.** For a new site, produce a Style Brief the
   user confirms before the first visual build. Label any shortcut as provisional.
4. **Stay inside the user's ability.** Every artifact you leave must be editable
   by someone who does not read code — one obvious post template, one obvious
   settings file, one obvious tokens file.
5. **Never handle credentials.** Do not ask for API keys or tokens. Send the user
   to the official UI or a local CLI sign-in flow.

## Workflow

### 1. Classify

Pick one: `new-blog`, `repair-blog`, `migration`, `cms-setup`, `deployment`,
`harness-work`. If the request needs no files (e.g. "which stack should I use?"),
answer directly and stop. If it needs files, build them — do not stop at advice.

### 2. Ask at most three blocking questions

Ask only what changes the build:

1. What is it for: essays, technical notes, research profile, portfolio, or mixed?
2. What already exists: posts, images, a domain, a GitHub account, reference sites?
3. Simplest route, visually polished route, or research/profile route?

Default when unanswered: Astro + Markdown + Pages CMS + GitHub Pages. Mark gaps
as placeholders rather than blocking.

### 3. Style discovery (new and restyle tasks)

Read `references/visual-style-discovery.md`. Ask one focused question at a time;
offer two or three *contrasting* directions when the user lacks vocabulary; ask
what to **avoid**, not only what they like. Write a Style Brief and get a
yes/correction before building. If the user wants speed, ship a provisional style
and say so plainly.

### 4. Build brief

Write a short brief (purpose, stack, content model, style, editing workflow,
deployment, assumptions, risks) into the project or the conversation. It is a
working contract, not a strategy memo. Template: `assets/build-brief.md`.

### 5. Build or repair

- Scaffold from a maintained starter; do not hand-write routing.
- Content lives in Markdown/MDX with a **zod schema** for every frontmatter field.
- Put design tokens in one `tokens.css`; nothing else declares raw colors.
- Add `.pages.yml` only after content paths are stable.
- Keep `astro.config` `site` real and `base` correct for project pages.

Exact file layout and config: `references/astro-reference-project.md`.

### 6. Verify

Run, in order, and paste the real output:

```bash
pvh .                                   # structural audit; exit 1 on errors
npm ci && npm run build                 # real build must pass
node scripts/verify-build.mjs           # no dead links, no leaked drafts
```

`pvh` checks structure (fast, offline, CI-safe) — it does **not** replace the
build. Treat every ERROR as blocking and every WARN as an action item you either
fix or explain in the handoff.

### 7. Handoff

State: what was created, where to open it, how to preview, how to write the next
post, which style decisions were made and how to change them, and which account
actions remain (GitHub connect, Pages enable, Pages CMS install, DNS). Never say
an account action is done unless you did it.

## Decision rules

| Situation | Choose |
|---|---|
| Simple blog, essays, notes, fast iteration | **Astro + Markdown** |
| Researcher, academic, consultant, CV + publications | **HugoBlox** |
| Non-coder needs a browser editor | **Pages CMS** on a repo-backed Markdown site |
| GitHub-native free hosting | **GitHub Pages** (Actions artifact flow) |
| Custom domain soon, previews wanted | **Cloudflare Pages** |
| Already on Tina/Keystatic/Decap | Keep it; do not migrate for its own sake |

Full matrix and rejected options: `references/stack-routes.md`.

## Failure modes to pre-empt

These are the ones that actually break generated blogs. `pvh` encodes each, and
every one below was reproduced on a fixture — see `references/build-traps.md`.

- `typescript@7` installed: `astro check` aborts outright. Pin `~6.0.3`.
- `src/content/config.ts` instead of `src/content.config.ts` on Astro 5+ — silently empty collections.
- A date like `2026-13-45`: valid YAML syntax, invalid calendar, breaks sorting and RSS.
- Duplicate frontmatter keys from copy-paste — silently last-wins in most parsers.
- `.pages.yml` paths drifting from the real content folder; saving then deletes unmodeled keys.
- `site`/`base` wrong for a project page, so every asset 404s in production only.
- Unpinned GitHub Actions, images referenced but never committed, drafts leaking into a build.

Maintenance instructions for the non-coder: `references/maintenance-playbooks.md`.

## Bundled resources

| Path | Purpose |
|---|---|
| `scripts/audit.py` | Thin shim that runs the `pvh` auditor from a checkout |
| `references/astro-reference-project.md` | Verified file layout + config for the reference site |
| `references/build-traps.md` | Ten reproduced failure modes and their fixes |
| `references/stack-routes.md` | Stack matrix, maintenance status, rejected options |
| `references/cms-deployment.md` | Pages CMS schema + GitHub/Cloudflare deployment |
| `references/visual-style-discovery.md` | Interview script, direction cards, Style Brief |
| `references/maintenance-playbooks.md` | Non-coder tasks: new post, edit home, fix a failed build |
| `assets/build-brief.md` | Build brief template |
| `assets/first-post.md` | Post template matching the schema |
| `assets/pages-cms.yml` | Starter `.pages.yml` |
| `assets/pages-workflow.yml` | GitHub Pages workflow with pinned action SHAs |

## Scope boundaries

This harness is for **static personal publishing**. It is the wrong tool for:
apps with auth or a database, e-commerce, docs sites with versioned API
references, or marketing funnels. Say so and stop rather than stretching it.
