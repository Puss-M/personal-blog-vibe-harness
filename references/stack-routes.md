# Stack Routes

## Contents
- [Decision table](#decision-table)
- [Route A: Astro + Markdown + Pages CMS](#route-a-astro--markdown--pages-cms)
- [Route B: Hugo](#route-b-hugo)
- [Route C: Existing blog + Pages CMS](#route-c-existing-blog--pages-cms)
- [Route D: TinaCMS or Keystatic](#route-d-tinacms-or-keystatic)
- [Maintenance status](#maintenance-status)
- [Selection heuristic](#selection-heuristic)

## Decision table

| Need | Route | Why |
|---|---|---|
| Personal essays, notes, fast iteration | **A: Astro** | Typed content, built-in images, zero JS by default |
| Academic CV + publications + talks | **B: Hugo** (or HugoBlox) | Content types for profile-heavy sites |
| Already have a Markdown blog | **C: keep + CMS** | Lower migration risk; keeps URLs |
| Team, structured editorial workflow | **D: Tina/Keystatic** | Schema-driven editing, at a setup cost |

## Route A: Astro + Markdown + Pages CMS

The default. Verified layout: `references/astro-reference-project.md`.

**Strengths.** Typed frontmatter via zod; `astro:assets` image optimization built
in; static HTML output with ~0 KB JS; one-line view transitions; Markdown/MDX is
easy for an agent to generate and edit; deploys cleanly to Pages, Cloudflare,
Netlify, Vercel.

**Risks.** The user needs a GitHub account for browser editing; `.pages.yml`
paths must match content paths exactly; some visual changes need code.

**Pin.** `typescript` at `~6.0.3`. `astro` at `^7.4.14`. See
`references/build-traps.md` §1 for why the TypeScript pin is not optional.

## Route B: Hugo

Single binary, sub-second builds, works without a Node toolchain. The right
answer when the machine cannot hold Node or build minutes matter.

**HugoBlox.** Keep only for the academic-CV case, and pin Hugo explicitly. As of
late 2026 the theme requires Hugo Modules + Go, and chains pnpm + Pagefind on
deploy — four toolchains for a personal blog. For a generic blog it is the wrong
value ratio. Hugo itself is 0.x, so breaking changes are routine.

## Route C: Existing blog + Pages CMS

Lowest migration risk. Keep existing URLs and design; add `.pages.yml` for
browser editing. Normalize frontmatter against the schema, and back up the
originals (`_originals/`) before rewriting anything.

**Risks.** Inconsistent old paths; frontmatter that predates the schema
(`date` vs `pubDate`, `#tag` prefixes, string dates).

## Route D: TinaCMS or Keystatic

Use only when the project already uses them, or the user needs a structured
editorial model and accepts the setup. Both add dependency surface and concepts a
non-coder must own. Keystatic is still 0.x after years of releases.

## Maintenance status

Checked late 2026. Treat this as perishable and re-verify before relying on it.

| Tool | Status | Verdict |
|---|---|---|
| Astro | Active, 7.x | **Primary** |
| Pages CMS | Active, 3.x, GitHub App auth | **Primary CMS** |
| Sveltia CMS | Active, Decap-compatible | Fallback CMS |
| Decap CMS | Active but needs an OAuth proxy | Only if already on Netlify |
| TinaCMS | Active, 2-user free tier | Drop for a solo blog |
| Keystatic | 0.x | Drop |
| Static CMS | No release since 2024 | **Dead — do not recommend** |
| Hugo | Active, 0.x | Keep as no-Node option |
| Jekyll | ~2 years without a release | Drop |
| Next.js + MDX | Active | Drop for a blog (JS weight) |
| Astro Starlight | 0.x, docs-shaped | Wrong tool for a blog |
| Docusaurus | Active, docs-shaped | Wrong tool for a blog |

## Selection heuristic

Pick the simplest route that supports the next six months of publishing. If two
routes are close, choose fewer accounts, fewer build steps, and fewer concepts the
user must remember.

**Avoid in any MVP:** a custom CMS, a custom static-site generator, an AI coding
platform, a database for a personal blog, or auth beyond what the host already
requires.
