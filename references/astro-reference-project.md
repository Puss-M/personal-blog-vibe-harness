# Astro Reference Project (verified)

This is the exact structure of `fixtures/astro-good`, which builds cleanly on
Astro 7 with zero errors and passes `pvh` with zero findings. Use it as the
target when generating a new blog.

## Contents
- [Verified versions](#verified-versions)
- [File layout](#file-layout)
- [The four files that matter](#the-four-files-that-matter)
- [Content model](#content-model)
- [What the build must prove](#what-the-build-must-prove)
- [Common breakages](#common-breakages)

## Verified versions

| Package | Version | Verified how |
|---|---|---|
| `astro` | 7.4.14 | `npm view astro version`, then a real build |
| `@astrojs/sitemap` | ^3.6.0 | built, `sitemap-index.xml` emitted |
| `@astrojs/rss` | ^4.0.12 | built, `/rss.xml` emitted |
| Node | >= 22.12 | `package.json` `engines`, matches Astro 7 |
| `@astrojs/check` | ^0.9.5 | `astro check` type-checks `.astro` files |

Do not hard-code versions in generated projects beyond the caret range above;
run `npm install` and let the lockfile pin the truth.

## File layout

```text
astro-good/
├── astro.config.mjs            # site, base, sitemap
├── package.json                # build/dev/preview/check scripts
├── tsconfig.json               # extends astro/tsconfigs/strict
├── .pages.yml                  # Pages CMS (browser editing)
├── .gitignore                  # dist/, .astro/, node_modules/, .env*
├── .github/workflows/pages.yml # deploy, actions pinned to SHA
├── public/
│   ├── favicon.svg
│   └── media/                  # content images; referenced as /media/x.jpg
├── scripts/
│   └── verify-build.mjs        # post-build assertions
└── src/
    ├── content.config.ts       # THE schema (note: not src/content/config.ts)
    ├── content/
    │   ├── blog/*.md
    │   └── site/site.yml
    ├── layouts/BaseLayout.astro
    ├── components/PostList.astro
    ├── pages/
    │   ├── index.astro
    │   ├── about.astro
    │   ├── 404.astro
    │   ├── rss.xml.ts
    │   └── blog/
    │       ├── index.astro     # archive; easy to forget, breaks /blog/ link
    │       └── [slug].astro
    └── styles/
        ├── tokens.css          # every color/font/space, and nowhere else
        └── global.css          # imports tokens, no literals
```

## The four files that matter

### 1. `src/content.config.ts`

On Astro 5+ this file lives at `src/content.config.ts`. The older
`src/content/config.ts` still "works" on some versions but collections come back
empty on others — a silent, build-passing failure. `pvh` flags it as
`astro.legacy-content-config` (error).

```ts
import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const blog = defineCollection({
  loader: glob({ pattern: '**/*.{md,mdx}', base: './src/content/blog' }),
  schema: z.object({
    title: z.string().min(1).max(120),
    description: z.string().max(300).default(''),
    pubDate: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    tags: z.array(z.string()).default([]),
    draft: z.boolean().default(false),
    heroImage: z.string().optional(),
    lang: z.string().default('en'),
  }),
});

export const collections = { blog };
```

`z.coerce.date()` is doing real work: it accepts both `2026-01-02` and a full
ISO timestamp, and it **fails the build** on an impossible date. Without
coercion, a string date passes validation and breaks sorting later.

### 2. `astro.config.mjs`

```js
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

export default defineConfig({
  site: 'https://your-real-domain.example',  // not example.com
  base: '/',                                  // '/repo-name' for project pages
  trailingSlash: 'always',
  build: { format: 'directory' },
  integrations: [sitemap()],
});
```

`site` is the single source of truth for canonical URLs, RSS item links, and the
sitemap. Leaving it as a placeholder is the most common production-only bug.

### 3. Filtering drafts, in one place

Every page that reads posts must drop drafts the same way:

```ts
const posts = (await getCollection('blog', ({ data }) => !data.draft))
  .sort((a, b) => b.data.pubDate.valueOf() - a.data.pubDate.valueOf());
```

Forgetting the filter on *one* page (usually `rss.xml.ts`) publishes a draft to
subscribers even though the page itself is hidden. `verify-build.mjs` asserts the
draft title is absent from `dist/`.

### 4. `src/styles/tokens.css`

All design decisions live here as custom properties. Component `<style>` blocks
reference `var(--color-ink)` and never a hex literal. This is what makes a
non-coder's "make it warmer" request a one-file change.

```css
:root {
  --color-paper: #fbf9f5;
  --color-ink: #1b1a17;
  --color-muted: #6b665c;
  --color-accent: #8a5a2b;
  --font-serif: 'Iowan Old Style', Palatino, Georgia, serif;
  --measure: 38rem;
  --step-0: 1.0625rem;
  --space-2: 1rem;
}
```

## Content model

The frontmatter keys, the zod schema, and `.pages.yml` must agree **exactly**.
`pvh` cross-checks declared CMS fields against the schema text
(`cms.field-drift`) and collection paths against the filesystem
(`cms.path-missing`).

| Key | Type | Required | Notes |
|---|---|---|---|
| `title` | string | yes | 1–120 chars |
| `description` | string | no | ≤300 chars; used for meta + RSS |
| `pubDate` | date | yes | real calendar date |
| `updatedDate` | date | no | omit rather than set to "" |
| `tags` | string[] | no | no `#` prefix |
| `draft` | boolean | no | excluded from build and RSS |
| `heroImage` | string | no | `/media/name.jpg`, file must exist |

## What the build must prove

A green `npm run build` is necessary but not sufficient. `verify-build.mjs`
asserts:

1. `dist/index.html` exists and is non-trivial.
2. `rss.xml` and `sitemap-index.xml` exist.
3. No draft title appears anywhere in `dist/`.
4. Every internal `href="/..."` resolves to a built file.

Check 4 is the one that catches real bugs (a missing `/blog/` archive page, a
missing favicon) that a successful build happily ships.

## Common breakages

| Symptom | Cause | Fix |
|---|---|---|
| Collections empty, build passes | `src/content/config.ts` | Move to `src/content.config.ts` |
| `/blog/` 404 in production only | `base` not set for project pages | Set `base: '/repo-name'` |
| All assets 404 in production | `site`/`base` mismatch | Fix `astro.config`, rebuild |
| RSS links broken | `site` is a placeholder | Set the real domain |
| Draft visible publicly | Filter missing on one page | Filter in every `getCollection` |
| Build fails on a date | `2026-13-45` | Use a real date; coerce with zod |
| Image 404 | `/media/x.jpg` not committed | Add the file under `public/media/` |
