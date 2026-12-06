"""Rule tests.

Assertions match on **rule ids**, never on prose, so wording can change without
breaking tests — and a rule silently disappearing *does* break them.
"""

from __future__ import annotations

from pathlib import Path

from pvh.audit import audit
from pvh.report import Severity


def rules(report) -> set[str]:
    return {f.rule for f in report.findings}


def by_rule(report, rule: str):
    return [f for f in report.findings if f.rule == rule]


class TestGoodFixture:
    def test_clean_project_has_no_errors(self, astro_good: Path):
        report = audit(astro_good)
        assert report.ok, [f.rule for f in report.findings]
        assert report.count(Severity.ERROR) == 0

    def test_stack_detection(self, astro_good: Path):
        report = audit(astro_good)
        assert "astro" in report.stacks
        assert "pages-cms" in report.stacks
        assert "github-actions" in report.stacks

    def test_no_audit_errors(self, astro_good: Path):
        assert audit(astro_good).audit_errors == []


class TestBrokenAstro:
    def test_flags_missing_build_script(self, broken_astro: Path):
        assert "astro.build-script" in rules(audit(broken_astro))

    def test_flags_missing_dev_script(self, broken_astro: Path):
        assert "astro.dev-script" in rules(audit(broken_astro))

    def test_flags_cms_path_mismatch(self, broken_astro: Path):
        assert "cms.path-missing" in rules(audit(broken_astro))

    def test_flags_impossible_date(self, broken_astro: Path):
        findings = by_rule(audit(broken_astro), "post.frontmatter")
        assert any("impossible date" in f.message for f in findings)

    def test_no_cascade_noise_after_parse_failure(self, broken_astro: Path):
        # A parse failure must not also produce missing-title/missing-date noise.
        report = audit(broken_astro)
        assert not by_rule(report, "post.missing-title")

    def test_missing_image_detected(self, broken_astro: Path):
        assert "post.missing-image" in rules(audit(broken_astro))

    def test_exit_semantics(self, broken_astro: Path):
        assert not audit(broken_astro).ok


class TestBrokenHugo:
    def test_flags_unknown_frontmatter_key(self, broken_hugo: Path):
        findings = by_rule(audit(broken_hugo), "post.unknown-key")
        assert any("bogus_key" in f.message for f in findings)

    def test_hugo_stack_detected(self, broken_hugo: Path):
        assert "hugo" in audit(broken_hugo).stacks


class TestLegacyContentConfig:
    def test_old_config_location_is_an_error(self, make_project):
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"astro build","dev":"astro dev"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
                "src/content/config.ts": "export const collections = {};",
                "src/content/blog/a.md": "---\ntitle: A\npubDate: 2026-01-01\n---\nx",
            }
        )
        report = audit(root)
        assert "astro.legacy-content-config" in rules(report)


class TestPostRules:
    def _proj(self, make_project, post: str):
        return make_project(
            {
                "package.json": '{"scripts":{"build":"astro build","dev":"astro dev"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
                "src/content.config.ts": "const blog = { title: true }",
                "src/content/blog/a.md": post,
                ".gitignore": "node_modules/\ndist/\n",
            }
        )

    def test_duplicate_slug(self, make_project, write_file):
        root = self._proj(make_project, "---\ntitle: A\npubDate: 2026-01-01\n---\nbody")
        write_file(
            root / "src/content/blog/a.md",
            "---\ntitle: A\nslug: dup\npubDate: 2026-01-01\n---\nbody",
        )
        write_file(
            root / "src/content/blog/b.md",
            "---\ntitle: B\nslug: dup\npubDate: 2026-01-02\n---\nbody",
        )
        assert "post.duplicate-slug" in rules(audit(root))

    def test_empty_published_body(self, make_project):
        root = self._proj(make_project, "---\ntitle: A\npubDate: 2026-01-01\n---\n   ")
        assert "post.empty-body" in rules(audit(root))

    def test_empty_draft_body_is_fine(self, make_project):
        root = self._proj(make_project, "---\ntitle: A\npubDate: 2026-01-01\ndraft: true\n---\n")
        assert "post.empty-body" not in rules(audit(root))

    def test_missing_frontmatter_in_posts_dir(self, make_project):
        root = self._proj(make_project, "# no frontmatter\n")
        assert "post.no-frontmatter" in rules(audit(root))

    def test_missing_title(self, make_project):
        root = self._proj(make_project, "---\npubDate: 2026-01-01\n---\nbody")
        assert "post.missing-title" in rules(audit(root))


class TestCmsRules:
    def test_invalid_pages_yaml(self, make_project):
        root = make_project({".pages.yml": "media: [unclosed\n"})
        assert "cms.invalid" in rules(audit(root))

    def test_missing_media_section(self, make_project):
        root = make_project({".pages.yml": "content:\n  - name: posts\n    type: collection\n    path: x\n"})
        assert "cms.media" in rules(audit(root))

    def test_body_field_is_not_drift(self, make_project):
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
                "src/content.config.ts": "const blog = { title: true }",
                "src/content/blog/a.md": "---\ntitle: A\npubDate: 2026-01-01\n---\nbody",
                ".pages.yml": (
                    "media:\n  input: public/media\n"
                    "content:\n  - name: posts\n    type: collection\n"
                    "    path: src/content/blog\n    fields:\n"
                    "      - name: title\n      - name: body\n"
                ),
            }
        )
        assert "cms.field-drift" not in rules(audit(root))


class TestAstroConfigRules:
    def test_missing_site(self, make_project):
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"}}',
                "astro.config.mjs": "export default {}",
            }
        )
        assert "astro.site" in rules(audit(root))

    def test_placeholder_site(self, make_project):
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"}}',
                "astro.config.mjs": "export default {site:'https://example.com'}",
            }
        )
        assert "astro.site-placeholder" in rules(audit(root))


class TestWorkflowRules:
    def test_unpinned_action(self, make_project):
        root = make_project(
            {
                ".github/workflows/pages.yml": (
                    "jobs:\n  b:\n    steps:\n"
                    "      - uses: actions/checkout@v4\n"
                    "      - uses: actions/deploy-pages@abc1234  # short sha\n"
                )
            }
        )
        assert "deploy.unpinned-action" in rules(audit(root))

    def test_fully_pinned_action_is_clean(self, make_project):
        sha = "a" * 40
        root = make_project(
            {".github/workflows/pages.yml": f"jobs:\n  b:\n    steps:\n      - uses: a/b@{sha}\n"}
        )
        assert "deploy.unpinned-action" not in rules(audit(root))


class TestRobustness:
    def test_empty_project_does_not_crash(self, tmp_path: Path):
        report = audit(tmp_path)
        assert report.audit_errors == []

    def test_invalid_package_json(self, make_project):
        root = make_project({"package.json": "{not json"})
        assert "package.invalid" in rules(audit(root))

    def test_rule_exception_becomes_audit_error_not_crash(self, tmp_path: Path, monkeypatch):
        from pvh import audit as audit_mod

        def boom(ctx, report):
            raise RuntimeError("synthetic")

        monkeypatch.setattr(audit_mod, "RULES", (boom,))
        report = audit_mod.audit(tmp_path)
        assert report.audit_errors and "synthetic" in report.audit_errors[0]


class TestToolchainPins:
    def test_typescript_v7_is_an_error(self, make_project):
        root = make_project(
            {
                "package.json": (
                    '{"scripts":{"build":"b","dev":"d"},"devDependencies":{"typescript":"^7.0.2"}}'
                ),
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        report = audit(root)
        findings = by_rule(report, "astro.typescript-v7")
        assert findings and findings[0].severity == Severity.ERROR

    def test_typescript_v6_is_fine(self, make_project):
        root = make_project(
            {
                "package.json": (
                    '{"scripts":{"build":"b","dev":"d"},"devDependencies":{"typescript":"~6.0.3"}}'
                ),
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        assert "astro.typescript-v7" not in rules(audit(root))

    def test_old_astro_without_typescript_still_warns(self, make_project):
        """The old-major check must not be gated behind a typescript pin.

        Regression: an Astro 3 project with no ``typescript`` dependency was
        silently skipped, because the whole rule returned early when
        typescript was absent.
        """
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"},"dependencies":{"astro":"^3.0.0"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        findings = by_rule(audit(root), "astro.old-major")
        assert findings, "astro@3 must be flagged even with no typescript dependency"
        assert findings[0].severity == Severity.WARN

    def test_floating_astro_spec_is_not_flagged(self, make_project):
        """``astro: latest`` has no knowable major; do not guess it as 0."""
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"},"dependencies":{"astro":"latest"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        assert "astro.old-major" not in rules(audit(root))

    def test_floating_typescript_spec_is_not_flagged(self, make_project):
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"},"devDependencies":{"typescript":"*"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        assert "astro.typescript-v7" not in rules(audit(root))

    def test_astro_range_with_one_major_warns(self, make_project):
        """``>=4 <5`` is major 4: the lower bound decides."""
        root = make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"},"dependencies":{"astro":">=4.0.0"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
            }
        )
        assert by_rule(audit(root), "astro.old-major")


class TestImageReferences:
    def _proj(self, make_project, frontmatter: str, body: str = "x"):
        return make_project(
            {
                "package.json": '{"scripts":{"build":"b","dev":"d"}}',
                "astro.config.mjs": "export default {site:'https://x.dev'}",
                "src/content.config.ts": "const x = 1",
                "src/content/blog/a.md": f"---\n{frontmatter}---\n{body}\n",
                ".gitignore": "node_modules/\ndist/\n",
            }
        )

    def test_missing_hero_image_is_reported(self, make_project):
        root = self._proj(make_project, "title: A\npubDate: 2026-01-01\nheroImage: /media/nope.png\n")
        assert "post.missing-image" in rules(audit(root))

    def test_existing_hero_image_is_clean(self, make_project):
        root = self._proj(make_project, "title: A\npubDate: 2026-01-01\nheroImage: /media/ok.png\n")
        write_file = root / "public/media/ok.png"
        write_file.parent.mkdir(parents=True)
        write_file.write_bytes(b"\x89PNG")
        assert "post.missing-image" not in rules(audit(root))

    def test_missing_image_reported_without_media_dir(self, make_project):
        """No media dir at all must still report a dangling reference."""
        root = self._proj(make_project, "title: A\npubDate: 2026-01-01\n", "![x](/media/gone.png)")
        assert "post.missing-image" in rules(audit(root))
