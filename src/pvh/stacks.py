"""Stack detection.

Detection is evidence-based and ordered: we report every stack whose markers
are present rather than guessing one. A project can legitimately be
``["astro", "pages-cms", "github-actions"]``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pvh.config import Parsed, package_deps

_ASTRO_CONFIGS = ("astro.config.mjs", "astro.config.ts", "astro.config.js")
_HUGO_CONFIGS = ("hugo.toml", "hugo.yaml", "hugo.yml", "config.toml", "config.yaml")
_NEXT_CONFIGS = ("next.config.js", "next.config.mjs", "next.config.ts")


@dataclass(frozen=True, slots=True)
class StackInfo:
    stacks: list[str]
    #: The primary generator, or ``None`` if we cannot tell.
    primary: str | None


def detect(root: Path, package: Parsed) -> StackInfo:
    stacks: list[str] = []
    deps = package_deps(package)

    is_astro = "astro" in deps or any((root / c).is_file() for c in _ASTRO_CONFIGS)
    if is_astro:
        stacks.append("astro")

    is_hugo = any((root / c).is_file() for c in _HUGO_CONFIGS) or (root / "config" / "_default").is_dir()
    if is_hugo:
        stacks.append("hugo")

    is_next = "next" in deps or any((root / c).is_file() for c in _NEXT_CONFIGS)
    if is_next:
        stacks.append("next")

    if (root / ".pages.yml").is_file():
        stacks.append("pages-cms")
    if (root / ".github" / "workflows").is_dir():
        stacks.append("github-actions")
    if (root / "netlify.toml").is_file():
        stacks.append("netlify")
    if (root / "wrangler.toml").is_file() or (root / "wrangler.jsonc").is_file():
        stacks.append("cloudflare-pages")

    primary: str | None = None
    for candidate in ("astro", "hugo", "next"):
        if candidate in stacks:
            primary = candidate
            break

    return StackInfo(stacks=stacks, primary=primary)
