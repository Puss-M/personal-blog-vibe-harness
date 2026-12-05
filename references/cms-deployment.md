# CMS and Deployment

## Contents
- [Pages CMS](#pages-cms)
- [Deployment: GitHub Pages](#deployment-github-pages)
- [Deployment: Cloudflare](#deployment-cloudflare)
- [What the user still has to do](#what-the-user-still-has-to-do)

## Pages CMS

Active, GitHub App auth, no database, no content store — it commits straight to
Git. Hosted free; the right default for a non-coder who wants browser editing.

### Minimal correct `.pages.yml`

```yaml
media:
  input: public/media      # repo folder
  output: /media           # prefix written into frontmatter

settings:
  content:
    merge: true            # else unmodeled keys are DELETED on save

content:
  - name: posts
    label: Posts
    type: collection
    path: src/content/blog
    filename: '{primary}.md'
    view:
      fields: [pubDate, draft]
      primary: title
      default: { sort: pubDate, order: desc }
    fields:
      - { name: title, type: string, required: true }
      - { name: description, type: text }
      - { name: pubDate, type: date, required: true }
      - { name: updatedDate, type: date }
      - { name: heroImage, type: image }
      - { name: tags, type: string, list: true }
      - { name: draft, type: boolean }
      - { name: body, type: rich-text }

  - name: site
    label: Site settings
    type: file
    path: src/content/site/site.yml
    fields:
      - { name: title, type: string, required: true }
      - { name: description, type: text }
      - { name: url, type: string }
```

Top-level keys: `media`, `content`, `settings`. Content entries are
`collection` | `file` | `group`.

Field types: `string`, `text`, `rich-text`, `code`, `number`, `boolean`, `date`,
`select`, `reference`, `image`, `file`, `object`, `block`, `uuid`.

Field keys: `name`, `type`, `component`, `label`, `description`, `required`,
`default`, `readonly`, `hidden`, `list`, `pattern`, `localized`, `options`.

### Rules that prevent silent damage

1. **`path` is repo-relative**, not Astro-relative. `src/content/blog`, not
   `./src/content/blog`.
2. **Field names must equal frontmatter keys exactly.** A mismatch means the CMS
   writes a key the schema ignores, or drops one it needs. `pvh` reports
   `cms.field-drift`.
3. **Set `settings.content.merge: true`.** Without it, saving a post rewrites the
   file from only the modeled fields and deletes the rest.
4. **`body` is reserved** — it means "everything below the frontmatter". Do not
   declare it as a normal frontmatter field.
5. **Do not expose** `package.json`, lockfiles, workflows, or build output.

## Deployment: GitHub Pages

### Shortest correct workflow

`withastro/action` handles install, build, and artifact upload. Pin actions to
full commit SHAs.

```yaml
name: Deploy to GitHub Pages
on:
  push: { branches: [main] }
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<sha>        # v7.0.1
      - uses: withastro/action@<sha>        # v6.1.4
        with: { node-version: 24 }
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@<sha>    # v5.0.1
```

### Base-path rules — the #1 Pages breakage

| Hosting shape | `site` | `base` |
|---|---|---|
| `user.github.io` (user page) | `https://user.github.io` | omit |
| `user.github.io/repo` (project page) | `https://user.github.io` | `/repo` |
| Custom domain | `https://domain.example` | omit |

`base` does **not** rewrite hardcoded `/blog/...` links. Prefix internal links
with `import.meta.env.BASE_URL`, which has a trailing slash only when
`trailingSlash: 'always'` is set.

Custom domain: add `public/CNAME`, keep `base` unset.

If you publish a manual artifact, `upload-pages-artifact` excludes dotfiles
unless `include-hidden-files: true`. `withastro/action` sets it for you.

## Deployment: Cloudflare

Prefer **Workers Static Assets** for new static sites; Cloudflare's own guidance
now points new projects there rather than Pages.

```jsonc
{
  "name": "my-blog",
  "compatibility_date": "2026-12-05",
  "assets": { "directory": "./dist", "not_found_handling": "404-page" }
}
```

Deploy with `npx wrangler deploy`. Keep `wrangler.toml` gitignored unless the
project genuinely needs it committed.

## What the user still has to do

State these as **their** actions; never imply you completed them.

- Install the Pages CMS GitHub App on the repository, then sign in at the CMS URL.
- Enable GitHub Pages → Source: GitHub Actions.
- Add a custom domain and wait for DNS plus certificate issuance.
- If using Cloudflare: create the project, connect the repo, set build command
  and output directory.
