"""Configuration readers: package.json, .pages.yml, astro config, theme tokens.

Each reader returns parsed data plus problems, and never raises. Callers decide
severity.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pvh.fs import read_text


@dataclass(slots=True)
class Parsed:
    data: Any = None
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def load_package_json(root: Path) -> Parsed:
    path = root / "package.json"
    if not path.is_file():
        return Parsed(problems=[])
    text = read_text(path)
    if not text.strip():
        return Parsed(problems=["package.json is empty"])
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return Parsed(problems=[f"package.json is not valid JSON: {exc.msg} at line {exc.lineno}"])
    if not isinstance(data, dict):
        return Parsed(problems=["package.json root is not an object"])
    return Parsed(data=data)


def package_scripts(package: Parsed) -> dict[str, str]:
    if not package.ok or not isinstance(package.data, dict):
        return {}
    scripts = package.data.get("scripts")
    if not isinstance(scripts, dict):
        return {}
    return {str(k): str(v) for k, v in scripts.items() if isinstance(v, str)}


def package_deps(package: Parsed) -> dict[str, str]:
    if not package.ok or not isinstance(package.data, dict):
        return {}
    deps: dict[str, str] = {}
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        block = package.data.get(key)
        if isinstance(block, dict):
            for name, version in block.items():
                if isinstance(name, str) and isinstance(version, str):
                    deps[name] = version
    return deps


def load_pages_cms(root: Path) -> Parsed:
    """Parse ``.pages.yml`` strictly (duplicate keys rejected)."""
    path = root / ".pages.yml"
    if not path.is_file():
        return Parsed()
    text = read_text(path)
    if not text.strip():
        return Parsed(problems=[".pages.yml is empty"])

    class _NoDupLoader(yaml.SafeLoader):
        pass

    def _construct(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict[Any, Any]:
        out: dict[Any, Any] = {}
        for k_node, v_node in node.value:
            k = loader.construct_object(k_node, deep=True)
            if k in out:
                raise yaml.constructor.ConstructorError(None, None, f"duplicate key {k!r}", k_node.start_mark)
            out[k] = loader.construct_object(v_node, deep=True)
        return out

    _NoDupLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct)
    try:
        data = yaml.load(text, Loader=_NoDupLoader)
    except yaml.YAMLError as exc:
        return Parsed(problems=[f".pages.yml is not valid YAML: {' '.join(str(exc).split())[:200]}"])
    if data is not None and not isinstance(data, dict):
        return Parsed(problems=[".pages.yml root is not a mapping"])
    return Parsed(data=data or {})


def load_astro_config(root: Path) -> Parsed:
    """Extract the ``site``/``base``/``integrations`` we care about.

    We do not execute the config (it is JS). We regex the literal string values,
    which is enough to catch the two mistakes that actually break deployments:
    a missing/placeholder ``site`` and a wrong ``base`` for a project page.
    """
    for name in ("astro.config.mjs", "astro.config.ts", "astro.config.js"):
        path = root / name
        if path.is_file():
            text = read_text(path)
            data: dict[str, Any] = {"_file": name}
            site = re.search(r"""\bsite\s*:\s*['"]([^'"]+)['"]""", text)
            if site:
                data["site"] = site.group(1)
            base = re.search(r"""\bbase\s*:\s*['"]([^'"]+)['"]""", text)
            if base:
                data["base"] = base.group(1)
            data["has_sitemap"] = "@astrojs/sitemap" in text
            return Parsed(data=data)
    return Parsed()


_PRUNE_CSS_COMMENTS = re.compile(r"/\*.*?\*/", re.DOTALL)


def extract_css_tokens(root: Path) -> set[str]:
    """Collect ``--custom-property`` names declared across project CSS."""
    tokens: set[str] = set()
    from pvh.fs import safe_iter_files

    for path in safe_iter_files(root):
        if path.suffix not in {".css", ".scss"}:
            continue
        text = _PRUNE_CSS_COMMENTS.sub("", read_text(path, limit=400_000))
        tokens.update(re.findall(r"(--[A-Za-z0-9-]+)\s*:", text))
    return tokens
