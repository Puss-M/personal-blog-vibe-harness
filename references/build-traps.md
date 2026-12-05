# Build Traps, Verified

Each entry below was reproduced on this repo's fixtures, not copied from a blog
post. They are ordered by how often they bite a generated project.

## Contents
- [1. TypeScript 7 breaks `astro check`](#1-typescript-7-breaks-astro-check)
- [2. `src/content/config.ts` is silently ignored](#2-srccontentconfigts-is-silently-ignored)
- [3. `entry.slug` no longer exists](#3-entryslug-no-longer-exists)
- [4. Impossible dates pass YAML, fail later](#4-impossible-dates-pass-yaml-fail-later)
- [5. Duplicate frontmatter keys are last-wins](#5-duplicate-frontmatter-keys-are-last-wins)
- [6. Drafts leak through one forgotten filter](#6-drafts-leak-through-one-forgotten-filter)
- [7. Base path 404s only in production](#7-base-path-404s-only-in-production)
- [8. CMS media paths vs `image()` schema](#8-cms-media-paths-vs-image-schema)
- [9. CMS deletes unmodeled keys on save](#9-cms-deletes-unmodeled-keys-on-save)
- [10. `upload-pages-artifact` drops dotfiles](#10-upload-pages-artifact-drops-dotfiles)

## 1. TypeScript 7 breaks `astro check`

**Reproduced.** With `typescript@7.0.2` installed:

```text
[ERROR] [check] astro check does not currently support TypeScript 7.0.
        To continue using astro check, install TypeScript 6 instead.
```

`@astrojs/check` declares `peerDependencies: { "typescript": "^5.0.0 || ^6.0.0" }`,
but `npm i -D typescript` installs `latest` (7.0.2) anyway and prints only a
warning. The type-check gate then dies.

**Fix:** pin `"typescript": "~6.0.3"`. `pvh` reports this as
`astro.typescript-v7` (error).

## 2. `src/content/config.ts` is silently ignored

Astro 5+ moved the collection definition to `src/content.config.ts`. A leftover
`src/content/config.ts` does not always fail the build — collections simply come
back empty, so the site builds with no posts. Reported as
`astro.legacy-content-config` (error).

**Fix:** move the file, and add the `glob()` loader:

```ts
loader: glob({ pattern: '**/*.{md,mdx}', base: './src/content/blog' }),
```

## 3. `entry.slug` no longer exists

With `glob()`, an entry's identifier is `entry.id`, already slugified from the
filename. Any generated code using `post.slug` produces `undefined` in every URL,
which renders as `/blog/undefined/`.

**Fix:** `params: { slug: post.id }` and `link: /blog/${post.id}/`.

## 4. Impossible dates pass YAML, fail later

`pubDate: 2026-13-45` is *syntactically* valid YAML. PyYAML's implicit timestamp
resolver raises a bare `ValueError` ("month must be in 1..12") during load — not
a `YAMLError`, so a `except yaml.YAMLError` handler misses it and the whole audit
crashes. `pvh` catches both and reports `post.frontmatter`.

**Fix:** use a real date; validate with `z.coerce.date()` in the schema so the
build fails honestly rather than sorting by a string.

## 5. Duplicate frontmatter keys are last-wins

```yaml
title: First draft title
title: Final title
```

`yaml.safe_load` returns only the second, silently. Copy-pasted headers do this
constantly. `pvh` parses with a loader that rejects duplicate keys, and reports
`post.frontmatter`.

**Fix:** delete the stale line. The parser tells you which key and line.

## 6. Drafts leak through one forgotten filter

Filtering must happen on **every** `getCollection` call. The common miss is
`rss.xml.ts`: the page is hidden but the draft ships to subscribers.

**Fix:** filter in each call site, and assert it in `scripts/verify-build.mjs` by
checking the draft title is absent from `dist/`.

## 7. Base path 404s only in production

For a project page at `user.github.io/repo`, `base: '/repo'` does **not** rewrite
hardcoded `/blog/...` links. Local dev looks perfect; production 404s.

**Fix:** set `site` and `base` together, and prefix internal links with
`import.meta.env.BASE_URL`. Reported as `astro.site` when `site` is missing.

## 8. CMS media paths vs `image()` schema

A `zod` schema using `image()` resolves paths relative to the content file inside
`src/`. Pages CMS's `media.output` convention writes `/uploads/x.jpg`, an absolute
public path the schema rejects.

**Fix for non-coders:** type the field as `z.string()` and render a plain `<img>`,
accepting the loss of optimization. Document the trade rather than fighting it.

## 9. CMS deletes unmodeled keys on save

Pages CMS merges by default **off**: saving a form rewrites the file from only
the fields declared in `.pages.yml`. Any extra frontmatter is destroyed.

**Fix:** set `settings: { content: { merge: true } }`, and keep `.pages.yml`
fields identical to the schema. `pvh` reports drift as `cms.field-drift`.

## 10. `upload-pages-artifact` drops dotfiles

If you publish a manual artifact (rather than `withastro/action`), dotfiles such
as `.nojekyll` or `_headers` are excluded unless `include-hidden-files: true`.

**Fix:** set that input, or use `withastro/action@v6`, which sets it internally.
