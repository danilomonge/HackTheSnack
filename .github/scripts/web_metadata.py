"""Fills in the page metadata that ``flet build web`` leaves empty.

Flet 0.28.3 passes the project description to its build template as
``description``, but the template reads ``project_description``. The published
``index.html`` therefore has an empty ``<meta name="description">`` (what search
engines and link previews show) and ``manifest.json`` an empty description.
The manifest's ``short_name`` (the label under the installed app icon) is the
package slug ``hack_the_snack``, and ``<html>`` has no ``lang`` attribute.

This script takes the values from ``hts_lib/pyproject.toml`` (single source of
truth) and writes them into the build. The Flutter service worker keeps an MD5
hash per file to know what changed between deploys, so the hashes of the two
edited files are updated too; otherwise installed copies could keep the old ones.

Usage (from the repository root, after ``flet build web``)::

    python .github/scripts/web_metadata.py hts_lib/pyproject.toml hts_lib/build/web
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import tomllib
from pathlib import Path

LANG = "en"

_META_DESCRIPTION = re.compile(r'<meta\s+name="description"\s+content="[^"]*"\s*/?>', re.IGNORECASE)
_HTML_WITHOUT_LANG = re.compile(r"<html(?![^>]*\blang=)", re.IGNORECASE)


def read_metadata(pyproject_path: Path) -> dict[str, str]:
    """``{"description", "name"}`` from pyproject.toml (``tool.flet.product`` is the display name)."""
    data = tomllib.loads(Path(pyproject_path).read_text(encoding="utf-8"))
    project = data.get("project", {})
    description = str(project.get("description") or "").strip()
    if not description:
        raise ValueError(f"{pyproject_path}: project.description is empty")
    name = str(data.get("tool", {}).get("flet", {}).get("product") or project.get("name") or "").strip()
    return {"description": description, "name": name}


def patch_index(text: str, description: str, lang: str = LANG) -> str:
    """Sets the meta description (adds it if missing) and the page language."""
    tag = f'<meta name="description" content="{html.escape(description, quote=True)}">'
    patched, count = _META_DESCRIPTION.subn(lambda _: tag, text, count=1)
    if count == 0:
        if "<head>" not in patched:
            raise ValueError("index.html has no <head>")
        patched = patched.replace("<head>", f"<head>\n  {tag}", 1)
    return _HTML_WITHOUT_LANG.sub(lambda _: f'<html lang="{lang}"', patched, count=1)


def patch_manifest(manifest: dict, description: str, name: str) -> dict:
    """Description and the short name shown under the installed app icon."""
    patched = dict(manifest)
    patched["description"] = description
    if name:
        patched["short_name"] = name
    return patched


def update_service_worker(text: str, hashes: dict[str, str]) -> str:
    """Replaces the MD5 of each listed file in the service worker's RESOURCES map."""
    for key, digest in hashes.items():
        text = re.sub(
            rf'("{re.escape(key)}":\s*")[0-9a-f]{{32}}(")',
            lambda match: f"{match.group(1)}{digest}{match.group(2)}",
            text,
        )
    return text


def _md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def apply(pyproject_path: Path, web_dir: Path) -> None:
    metadata = read_metadata(pyproject_path)
    web_dir = Path(web_dir)

    index_path = web_dir / "index.html"
    index = patch_index(index_path.read_text(encoding="utf-8"), metadata["description"]).encode("utf-8")
    index_path.write_bytes(index)
    hashes = {"index.html": _md5(index), "/": _md5(index)}

    manifest_path = web_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        patched = patch_manifest(manifest, metadata["description"], metadata["name"])
        data = (json.dumps(patched, indent=4, ensure_ascii=False) + "\n").encode("utf-8")
        manifest_path.write_bytes(data)
        hashes["manifest.json"] = _md5(data)

    worker_path = web_dir / "flutter_service_worker.js"
    if worker_path.exists():
        worker_path.write_text(update_service_worker(worker_path.read_text(encoding="utf-8"), hashes), encoding="utf-8")

    print(f"Page metadata: description={metadata['description']!r}, short_name={metadata['name']!r}, lang={LANG!r}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"usage: {sys.argv[0]} PYPROJECT_TOML WEB_BUILD_DIR")
    apply(Path(sys.argv[1]), Path(sys.argv[2]))
