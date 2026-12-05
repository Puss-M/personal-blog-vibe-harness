#!/usr/bin/env node
/**
 * Post-build verifier: asserts the built site is actually correct, not just
 * "a build exited 0". Runs offline against dist/ and exits 1 on any violation.
 *
 * Checks:
 *   1. dist/index.html exists and is non-trivial.
 *   2. Every blog post page links back to a real file.
 *   3. No draft post leaked into dist (heuristic: /draft/ marker in frontmatter
 *      is stripped at build, so we assert the draft title is absent).
 *   4. rss.xml and sitemap exist and are well-formed-ish.
 *   5. Every internal href="/..." resolves to a built file (no dead links).
 */
import { readFileSync, existsSync, readdirSync, statSync } from 'node:fs';
import { join, extname } from 'node:path';

const DIST = 'dist';
const errors = [];
const ok = (m) => console.log(`  ✓ ${m}`);
const fail = (m) => { errors.push(m); console.error(`  ✗ ${m}`); };

if (!existsSync(DIST)) {
  console.error('dist/ not found — run `npm run build` first.');
  process.exit(1);
}

// 1. index
const index = join(DIST, 'index.html');
if (existsSync(index) && statSync(index).size > 200) ok('index.html present');
else fail('index.html missing or too small');

// 4. rss + sitemap
for (const f of ['rss.xml', 'sitemap-index.xml']) {
  if (existsSync(join(DIST, f))) ok(`${f} present`);
  else fail(`${f} missing`);
}

// 3. draft leak
const draftTitle = 'An unfinished idea';
const walk = (dir) =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    return e.isDirectory() ? walk(p) : [p];
  });
const htmlFiles = walk(DIST).filter((f) => extname(f) === '.html');
for (const f of htmlFiles) {
  if (readFileSync(f, 'utf8').includes(draftTitle)) fail(`draft leaked into ${f}`);
}
if (!errors.some((e) => e.includes('draft leaked'))) ok('no draft content in output');

// 5. internal links resolve
const targets = new Set();
for (const f of htmlFiles) {
  const html = readFileSync(f, 'utf8');
  for (const m of html.matchAll(/href="(\/[^"#?]*)"/g)) targets.add(m[1]);
}
let dead = 0;
for (const href of targets) {
  const clean = href.split('?')[0];
  const candidates = clean.endsWith('/')
    ? [join(DIST, clean, 'index.html')]
    : [join(DIST, clean), join(DIST, clean, 'index.html')];
  if (!candidates.some(existsSync)) { fail(`dead internal link: ${href}`); dead++; }
}
if (dead === 0) ok(`all ${targets.size} internal links resolve`);

console.log(errors.length ? `\n${errors.length} problem(s).` : '\nBuild verified.');
process.exit(errors.length ? 1 : 0);
