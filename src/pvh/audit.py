"""Audit rules.

Design constraints that make this testable and trustworthy:

- Every rule has a **stable string id** (``<area>.<check>``). Tests and
  allowlists match on ids, never on prose. Renaming an id is a breaking change.
- Rules are pure functions of a :class:`~pvh.audit.Context`; they do not touch
  the network, do not run subprocesses, and do not write files.
- A rule that cannot run (e.g. malformed config) reports an ``audit_error``
  rather than crashing or pretending the project is clean.
- Each finding carries a ``hint`` describing the concrete fix.

The rules below encode the failure modes that actually recur in generated blog
projects; see ``docs/adr/0003-audit-scope.md`` for what is deliberately
out of scope (full builds, network checks).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pvh.config import (
    Parsed,
    extract_css_tokens,
    load_astro_config,
    load_package_json,
    load_pages_cms,
    package_deps,
    package_scripts,
)
from pvh.frontmatter import coerce_date, parse_frontmatter
from pvh.fs import ProjectPaths, read_text, rel, safe_iter_files
from pvh.report import Finding, Report, Severity
from pvh.stacks import StackInfo

E = Severity.ERROR
W = Severity.WARN
INFO = Severity.INFO


@dataclass(slots=True)
class Context:
    """Everything a rule may read. Built once per audit."""

    root: Path
    paths: ProjectPaths
    stacks: StackInfo
    package: Parsed
    scripts: dict[str, str]
    deps: dict[str, str]
    pages_cms: Parsed
    astro: Parsed

    @property
    def primary(self) -> str | None:
        return self.stacks.primary


def build_context(root: Path) -> Context:
    package = load_package_json(root)
    from pvh.stacks import detect

    return Context(
        root=root,
        paths=ProjectPaths(root=root),
        stacks=detect(root, package),
        package=package,
        scripts=package_scripts(package),
        deps=package_deps(package),
        pages_cms=load_pages_cms(root),
        astro=load_astro_config(root),
    )


# --------------------------------------------------------------------------- #
# Rule implementations
# --------------------------------------------------------------------------- #


def check_package_json(ctx: Context, report: Report) -> None:
    pkg = ctx.package
    if pkg.problems:
        for problem in pkg.problems:
            report.add(
                Finding(
                    rule="package.invalid",
                    severity=E,
                    message=problem,
                    path="package.json",
                    hint="Fix the JSON syntax; a build cannot start without a valid manifest.",
                )
            )


def check_scripts(ctx: Context, report: Report) -> None:
    if ctx.primary not in {"astro", "next"}:
        return
    expected = {"build": E, "dev": W}
    for script, default_sev in expected.items():
        if script not in ctx.scripts:
            sev = W if ctx.primary == "next" and script == "build" else default_sev
            report.add(
                Finding(
                    rule=f"{ctx.primary}.{script}-script",
                    severity=sev,
                    message=f"{ctx.primary} project has no `{script}` script in package.json.",
                    path="package.json",
                    hint=f'Add `"scripts": {{"{script}": "...", ...}}` so contributors and CI can run it.',
                )
            )


def check_content_dirs(ctx: Context, report: Report) -> None:
    if ctx.primary == "astro":
        if not ctx.paths.has("src", "content"):
            report.add(
                Finding(
                    rule="astro.content-dir",
                    severity=W,
                    message="No src/content directory; posts have nowhere canonical to live.",
                    path="src/content",
                    hint="Create src/content/blog and describe it in src/content.config.ts.",
                )
            )
            return
        has_blog = ctx.paths.has("src", "content", "blog") or ctx.paths.has("src", "content", "posts")
        if not has_blog:
            report.add(
                Finding(
                    rule="astro.posts-dir",
                    severity=W,
                    message="No src/content/blog or src/content/posts collection found.",
                    path="src/content",
                    hint="Create src/content/blog and load it with the glob() loader.",
                )
            )
    elif ctx.primary == "hugo" and not ctx.paths.has("content"):
        report.add(
            Finding(
                rule="hugo.content-dir",
                severity=W,
                message="No Hugo content/ directory.",
                path="content",
                hint="Create content/posts and add Markdown posts there.",
            )
        )


def check_content_config(ctx: Context, report: Report) -> None:
    """Astro 5+ moved the collection config to src/content.config.ts.

    A leftover src/content/config.ts is a *silent* failure mode: builds pass on
    some versions and collections come back empty on others.
    """
    if ctx.primary != "astro":
        return
    new_path = ctx.paths.has("src", "content.config.ts") or ctx.paths.has("src", "content.config.mjs")
    old_path = ctx.paths.has("src", "content", "config.ts") or ctx.paths.has("src", "content", "config.js")
    if old_path and not new_path:
        report.add(
            Finding(
                rule="astro.legacy-content-config",
                severity=E,
                message=(
                    "Found src/content/config.ts but not src/content.config.ts; "
                    "Astro 5+ ignores the old location."
                ),
                path="src/content/config.ts",
                hint="Move the file to src/content.config.ts and add the glob() loader.",
            )
        )
    elif not new_path and ctx.paths.has("src", "content"):
        report.add(
            Finding(
                rule="astro.missing-content-config",
                severity=W,
                message="src/content exists but no content.config.ts defines its schema.",
                path="src/content.config.ts",
                hint="Add src/content.config.ts with defineCollection + a zod schema.",
            )
        )


def check_posts(ctx: Context, report: Report) -> None:
    """Validate every Markdown post's frontmatter: required keys, real dates,
    duplicate slugs, empty bodies, draft/draft-date contradictions."""
    post_dirs: list[str] = []
    if ctx.primary == "astro":
        post_dirs = ["src/content/blog", "src/content/posts"]
    elif ctx.primary == "hugo":
        post_dirs = ["content/posts", "content"]

    md_files = [
        p
        for p in safe_iter_files(ctx.root)
        if p.suffix in {".md", ".mdx"} and any(rel(ctx.root, p).startswith(d + "/") for d in post_dirs)
    ]
    if not md_files:
        return

    slugs: dict[str, str] = {}
    for path in sorted(md_files):
        rp = rel(ctx.root, path)
        fm = parse_frontmatter(read_text(path))
        if fm.missing:
            report.add(
                Finding(
                    rule="post.no-frontmatter",
                    severity=E,
                    message="Markdown file in a posts directory has no frontmatter block.",
                    path=rp,
                    hint="Start the file with ---, then title/date fields, then ---.",
                )
            )
            continue
        for problem in fm.problems:
            hint = (
                "Use a real calendar date (e.g. 2026-03-01), or quote the value."
                if "impossible date" in problem
                else "Frontmatter must be a valid YAML mapping between two --- lines."
            )
            report.add(Finding(rule="post.frontmatter", severity=E, message=problem, path=rp, hint=hint))

        # If parsing failed outright, do not pile on derived "missing title/date"
        # noise — the root cause is already reported.
        if fm.problems and not fm.data:
            continue

        data = fm.data
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            report.add(
                Finding(
                    rule="post.missing-title",
                    severity=E,
                    message="Post has no non-empty `title`.",
                    path=rp,
                    hint='Add `title: "..."` to the frontmatter.',
                )
            )

        date_key = "pubDate" if ctx.primary == "astro" else "date"
        raw_date = data.get(date_key, data.get("pubDate") if date_key != "pubDate" else data.get("date"))
        if raw_date is None:
            report.add(
                Finding(
                    rule="post.missing-date",
                    severity=W,
                    message=f"Post has no `{date_key}` field.",
                    path=rp,
                    hint=f"Add `{date_key}: YYYY-MM-DD`.",
                )
            )
        elif coerce_date(raw_date) is None:
            report.add(
                Finding(
                    rule="post.invalid-date",
                    severity=E,
                    message=f"Post date {raw_date!r} is not a real calendar date.",
                    path=rp,
                    hint="Use a real date such as 2026-03-01; impossible days break sorting and builds.",
                )
            )

        allowed = _KNOWN_KEYS.get(ctx.primary or "", set())
        unknown = [k for k in data if isinstance(k, str) and allowed and k not in allowed]
        if unknown:
            report.add(
                Finding(
                    rule="post.unknown-key",
                    severity=W,
                    message="Unknown frontmatter key(s): " + ", ".join(sorted(unknown)),
                    path=rp,
                    hint="A typo here is silently ignored by the schema; check the field name.",
                )
            )

        raw_slug = data.get("slug")
        slug: str = raw_slug if isinstance(raw_slug, str) and raw_slug else path.stem
        if slug in slugs:
            report.add(
                Finding(
                    rule="post.duplicate-slug",
                    severity=E,
                    message=f"Slug {slug!r} is already used by {slugs[slug]}.",
                    path=rp,
                    hint="Rename one file or give it a unique `slug`.",
                )
            )
        else:
            slugs[slug] = rp

        if not fm.body.strip() and not data.get("draft"):
            report.add(
                Finding(
                    rule="post.empty-body",
                    severity=W,
                    message="Published post has an empty body.",
                    path=rp,
                    hint="Write the body, or set `draft: true` until it is ready.",
                )
            )

        if data.get("draft") is True:
            future = coerce_date(raw_date) if raw_date is not None else None
            if future is not None and future.year >= 2999:
                report.add(
                    Finding(
                        rule="post.placeholder-date",
                        severity=INFO,
                        message="Draft uses a placeholder far-future date.",
                        path=rp,
                        hint="Fine for drafts; set a real date before publishing.",
                    )
                )


#: Recognized frontmatter keys per stack. Anything else is likely a typo.
_KNOWN_KEYS: dict[str, set[str]] = {
    "astro": {
        "title",
        "description",
        "pubDate",
        "updatedDate",
        "tags",
        "draft",
        "heroImage",
        "lang",
        "slug",
        "cover",
        "image",
        "author",
        "canonical",
        "ogImage",
        "series",
        "category",
        "featured",
        "toc",
        "layout",
    },
    "hugo": {
        "title",
        "description",
        "date",
        "lastmod",
        "publishDate",
        "expiryDate",
        "draft",
        "tags",
        "categories",
        "slug",
        "url",
        "aliases",
        "weight",
        "author",
        "cover",
        "image",
        "summary",
        "type",
        "layout",
        "menu",
        "keywords",
        "series",
        "featured",
        "toc",
    },
}


def check_images(ctx: Context, report: Report) -> None:
    """Every local image referenced from a post must exist.

    The check is deliberately independent of whether a media directory exists:
    a post that references ``/media/x.jpg`` and ships no media directory has the
    same bug as one whose file was deleted, and the earlier "no media dir, skip"
    shortcut hid exactly that case.
    """
    media_dirs = [
        d
        for d in ("public/media", "public/images", "static/media", "src/assets", "assets")
        if ctx.paths.has(*d.split("/"))
    ]

    root = ctx.root
    for path in safe_iter_files(root):
        if path.suffix not in {".md", ".mdx"}:
            continue
        text = read_text(path)
        refs = _iter_local_images(text)
        # Frontmatter image fields are just as easy to break as Markdown images,
        # and a missing cover image usually 404s only on the deployed site.
        fm = parse_frontmatter(text)
        for key in ("heroImage", "cover", "image", "ogImage"):
            value = fm.data.get(key)
            if isinstance(value, str) and value.startswith("/"):
                refs.append(value)
        for match in refs:
            target = match.lstrip("/")
            # Try each media root, then the public root.
            candidates = [root / d / target.split("/media/", 1)[-1] for d in media_dirs]
            candidates += [root / "public" / target, root / "static" / target]
            if not any(c.is_file() for c in candidates):
                report.add(
                    Finding(
                        rule="post.missing-image",
                        severity=W,
                        message=f"Referenced image {match!r} does not exist on disk.",
                        path=rel(root, path),
                        hint="Add the file under public/media, or fix the path.",
                    )
                )


def _iter_local_images(text: str) -> list[str]:
    found = re.findall(r"!\[[^\]]*\]\(([^)\s]+)", text)
    found += re.findall(r"""src=['"](/[^'"]+)['"]""", text)
    out = []
    for ref in found:
        if ref.startswith(("http://", "https://", "data:", "//")):
            continue
        if ref.startswith("/"):
            out.append(ref)
    return out


def check_pages_cms(ctx: Context, report: Report) -> None:
    cfg = ctx.pages_cms
    if cfg.problems:
        for problem in cfg.problems:
            report.add(
                Finding(
                    rule="cms.invalid",
                    severity=E,
                    message=problem,
                    path=".pages.yml",
                    hint=".pages.yml must be a valid YAML mapping.",
                )
            )
        return
    data = cfg.data
    if not data:
        if "pages-cms" in ctx.stacks.stacks:
            report.add(
                Finding(
                    rule="cms.empty",
                    severity=E,
                    message=".pages.yml exists but defines no media/content.",
                    path=".pages.yml",
                    hint="Add a media: block and at least one content: entry.",
                )
            )
        return

    if "media" not in data:
        report.add(
            Finding(
                rule="cms.media",
                severity=E,
                message=".pages.yml has no media: section.",
                path=".pages.yml",
                hint="Add media: {input: public/media, output: /media}.",
            )
        )
    if "content" not in data or not isinstance(data.get("content"), list):
        report.add(
            Finding(
                rule="cms.content",
                severity=E,
                message=".pages.yml has no content: list.",
                path=".pages.yml",
                hint="Add a content: list with at least one collection.",
            )
        )

    # Cross-check: every collection path must exist; every declared field must
    # appear in the corresponding schema file.
    schema_text = ""
    for candidate in ("src/content.config.ts", "src/content/config.ts"):
        if ctx.paths.has(*candidate.split("/")):
            schema_text = ctx.paths.read(*candidate.split("/"))
            break

    for entry in data.get("content") or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("type") == "collection":
            cpath = entry.get("path")
            if isinstance(cpath, str) and not ctx.paths.has(*cpath.split("/")):
                report.add(
                    Finding(
                        rule="cms.path-missing",
                        severity=E,
                        message=f".pages.yml collection path {cpath!r} does not exist.",
                        path=".pages.yml",
                        hint="Point it at the real content folder, e.g. src/content/blog.",
                    )
                )
            fields = entry.get("fields")
            if isinstance(fields, list) and schema_text:
                # `body` is Pages CMS's reserved rich-text field, not frontmatter.
                names = {
                    f.get("name") for f in fields if isinstance(f, dict) and f.get("name") not in {"body"}
                }
                missing = [n for n in names if isinstance(n, str) and n and n not in schema_text]
                if missing:
                    drift_msg = ".pages.yml declares fields absent from the content schema: " + ", ".join(
                        sorted(missing)
                    )
                    report.add(
                        Finding(
                            rule="cms.field-drift",
                            severity=W,
                            message=drift_msg,
                            path=".pages.yml",
                            hint=(
                                "Keep field names identical across .pages.yml, "
                                "content.config.ts, and frontmatter."
                            ),
                        )
                    )


def check_astro_config(ctx: Context, report: Report) -> None:
    if ctx.primary != "astro":
        return
    cfg = ctx.astro
    data = cfg.data
    if not data:
        if not any(ctx.paths.has(f) for f in ("astro.config.mjs", "astro.config.ts", "astro.config.js")):
            report.add(
                Finding(
                    rule="astro.no-config",
                    severity=E,
                    message="Astro project has no astro.config.* file.",
                    hint="Run `npm create astro` or add astro.config.mjs.",
                )
            )
        return
    site = data.get("site")
    if not site:
        report.add(
            Finding(
                rule="astro.site",
                severity=W,
                message=("astro.config has no `site`; RSS and sitemap will emit relative/broken URLs."),
                path=str(data.get("_file")),
                hint="Add site: 'https://your-domain.example'.",
            )
        )
    elif isinstance(site, str) and ("example.com" in site or "localhost" in site):
        report.add(
            Finding(
                rule="astro.site-placeholder",
                severity=W,
                message=f"astro.config `site` is still a placeholder ({site}).",
                path=str(data.get("_file")),
                hint="Set it to the real deployment URL before publishing.",
            )
        )
    elif isinstance(site, str) and not site.startswith("https://"):
        report.add(
            Finding(
                rule="astro.site-https",
                severity=INFO,
                message=f"astro.config `site` is not https ({site}).",
                path=str(data.get("_file")),
                hint="Use https for canonical URLs.",
            )
        )


def check_toolchain_pins(ctx: Context, report: Report) -> None:
    """Catch dependency pins that are known to break the build.

    Verified by execution on 2026-12-06: with ``typescript@7.0.2`` installed,
    ``astro check`` aborts with "astro check does not currently support
    TypeScript 7.0". ``@astrojs/check`` declares a peer range of
    ``^5.0.0 || ^6.0.0``, but a direct ``npm i -D typescript`` ignores that and
    installs 7 — so this has to be caught as a pin, not relied on from peers.
    """
    if ctx.primary != "astro":
        return

    ts = ctx.deps.get("typescript")
    ts_major = _major(ts) if ts is not None else None
    if ts_major is not None and ts_major >= 7:
        report.add(
            Finding(
                rule="astro.typescript-v7",
                severity=E,
                message=f"typescript@{ts} breaks `astro check` (supports 5.x and 6.x only).",
                path="package.json",
                hint="Pin typescript to ~6.0.3 until Astro adds TypeScript 7 support.",
            )
        )

    # Astro's CLI refuses these too, on the same grounds. This check is
    # independent of TypeScript: an Astro 3 project with no typescript
    # dependency still predates the content-layer API.
    version = ctx.deps.get("astro")
    astro_major = _major(version) if version is not None else None
    if astro_major is not None and astro_major < 5:
        report.add(
            Finding(
                rule="astro.old-major",
                severity=W,
                message=f"astro@{version} predates the content-layer API used by this harness.",
                path="package.json",
                hint="Upgrade to Astro 7 and use src/content.config.ts.",
            )
        )


def _major(spec: str) -> int | None:
    """Major version from a semver spec, or ``None`` when it cannot be known.

    Handles the shapes that actually appear in ``package.json``: ``^7.4.14``,
    ``~6.0.3``, ``>=5.0.0``, ``6``, ``v6.2.0``, ``>=5 <6``. Floating
    specifiers (``latest``, ``*``, ``next``, ``workspace:*``) are deliberately
    *not* guessed: reporting a major version for them produced false positives
    (``astro:latest`` was read as major 0 and flagged as outdated).
    """

    if not spec:
        return None
    text = spec.strip().strip("\"'")
    if text in {"latest", "next", "beta", "canary", "*", "x", ""} or text.startswith("workspace:"):
        return None
    match = re.match(r"(?:[~^]|>=|>|<=|<|=|v)?\s*(\d+)", text)
    if match is None:
        return None
    return int(match.group(1))


def check_workflows(ctx: Context, report: Report) -> None:
    wf_dir = ctx.paths.root / ".github" / "workflows"
    if not wf_dir.is_dir():
        report.add(
            Finding(
                rule="deploy.no-workflow",
                severity=INFO,
                message="No GitHub Actions workflow; publishing is manual.",
                hint="Add .github/workflows/pages.yml for automatic deploys.",
            )
        )
        return
    workflows = [p for p in safe_iter_files(wf_dir) if p.suffix in {".yml", ".yaml"}]
    if not workflows:
        report.add(
            Finding(
                rule="deploy.empty-workflows",
                severity=W,
                message=".github/workflows exists but contains no YAML files.",
                path=".github/workflows",
                hint="Add pages.yml, or remove the empty directory.",
            )
        )
        return
    for path in workflows:
        text = read_text(path)
        rp = rel(ctx.paths.root, path)
        # Unpinned major-version action refs are a supply-chain risk.
        uses = re.findall(r"uses:\s*([^\s#]+)", text)
        unpinned = [u for u in uses if "@" in u and not re.search(r"@[0-9a-f]{40}$", u)]
        if unpinned:
            report.add(
                Finding(
                    rule="deploy.unpinned-action",
                    severity=W,
                    message=f"{len(unpinned)} action(s) pinned to a tag, not a commit SHA: "
                    + ", ".join(sorted({u.split("@")[0] for u in unpinned})),
                    path=rp,
                    hint="Pin third-party actions to a full 40-char commit SHA.",
                )
            )


def check_design_tokens(ctx: Context, report: Report) -> None:
    """Design tokens should be centralized, not scattered as literals."""
    tokens = extract_css_tokens(ctx.paths.root)
    if not tokens:
        has_css = any(p.suffix == ".css" for p in safe_iter_files(ctx.paths.root))
        if has_css:
            report.add(
                Finding(
                    rule="design.no-tokens",
                    severity=INFO,
                    message="CSS found but no `--custom-property` design tokens.",
                    hint=("Extract colors/fonts/spacing into a tokens.css so the look is restyleable."),
                )
            )
        return
    # Flag hex literals that bypass tokens in component/page styles.
    hardcoded = 0
    for path in safe_iter_files(ctx.paths.root):
        if path.suffix != ".astro":
            continue
        text = read_text(path, limit=200_000)
        style = text.split("<style", 1)
        if len(style) < 2:
            continue
        body = style[1]
        hardcoded += len(re.findall(r"#[0-9a-fA-F]{3,8}\b", body))
    if hardcoded > 10:
        report.add(
            Finding(
                rule="design.hardcoded-colors",
                severity=INFO,
                message=f"{hardcoded} hex color literals inside component <style> blocks.",
                hint="Move them into tokens.css and reference var(--color-*).",
            )
        )


def check_hygiene(ctx: Context, report: Report) -> None:
    if not ctx.paths.has(".gitignore"):
        report.add(
            Finding(
                rule="hygiene.gitignore",
                severity=W,
                message="No .gitignore.",
                hint="Ignore node_modules/, dist/, .astro/, and .env* to keep the repo clean.",
            )
        )
        return
    text = ctx.paths.read(".gitignore")
    for needed in ("node_modules", "dist"):
        if needed not in text:
            report.add(
                Finding(
                    rule="hygiene.gitignore-partial",
                    severity=INFO,
                    message=f".gitignore does not mention {needed}/.",
                    path=".gitignore",
                    hint=f"Add {needed}/.",
                )
            )
    # Committed secrets check.
    for suspicious in (".env", "id_rsa", "credentials.json"):
        if ctx.paths.has(suspicious) and suspicious not in text:
            report.add(
                Finding(
                    rule="hygiene.secret-file",
                    severity=W,
                    message=f"{suspicious} exists and is not gitignored.",
                    path=suspicious,
                    hint="Never commit secrets; add it to .gitignore.",
                )
            )


RULES = (
    check_package_json,
    check_scripts,
    check_content_dirs,
    check_content_config,
    check_posts,
    check_images,
    check_pages_cms,
    check_astro_config,
    check_toolchain_pins,
    check_workflows,
    check_design_tokens,
    check_hygiene,
)


def audit(root: Path) -> Report:
    """Run every rule against ``root`` and return a :class:`Report`."""
    report = Report(root=str(root))
    ctx = build_context(root)
    report.stacks = list(ctx.stacks.stacks)
    for rule in RULES:
        try:
            rule(ctx, report)
        except Exception as exc:
            report.audit_errors.append(f"{rule.__name__}: {type(exc).__name__}: {exc}")
    if not report.findings and not report.audit_errors:
        report.add(
            Finding(rule="project.clean", severity=Severity.OK, message="No structural issues detected.")
        )
    return report
