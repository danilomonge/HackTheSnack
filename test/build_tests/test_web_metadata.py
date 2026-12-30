"""The web build gets the description, short name and language from pyproject.toml.

``flet build web`` (0.28.3) leaves them empty; ``.github/scripts/web_metadata.py``
fills them in after the build (see deploy.yml).
"""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "web_metadata.py"
PYPROJECT = ROOT / "hts_lib" / "pyproject.toml"

_spec = importlib.util.spec_from_file_location("web_metadata", SCRIPT)
web_metadata = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(web_metadata)

# Shaped like what Flet 0.28.3 publishes today.
INDEX = """<!DOCTYPE html><html><head>
  <base href="/HackTheSnack/">
  <meta charset="UTF-8">
  <meta name="description" content="">
  <title>HackTheSnack</title>
</head><body></body></html>"""
MANIFEST = {"name": "HackTheSnack", "short_name": "hack_the_snack", "description": "", "start_url": "."}
WORKER = """const RESOURCES = {"index.html": "1a265cd385bb829d194969956c79262b",
"/": "1a265cd385bb829d194969956c79262b",
"manifest.json": "6bf2d7e0e6298b4cab38c7eec951ee1e",
"flutter.js": "76f08d47ff9f5715220992f993002504"};"""


def test_metadata_comes_from_pyproject():
    metadata = web_metadata.read_metadata(PYPROJECT)
    assert metadata["description"].startswith("HackTheSnack - estimate the recipe")
    assert metadata["name"] == "HackTheSnack"


def test_index_gets_description_and_language():
    patched = web_metadata.patch_index(INDEX, 'Recipes & "snacks" <test>')
    assert '<html lang="en"><head>' in patched
    assert '<meta name="description" content="Recipes &amp; &quot;snacks&quot; &lt;test&gt;">' in patched
    assert patched.count('name="description"') == 1


def test_index_without_description_tag_gets_one():
    patched = web_metadata.patch_index(INDEX.replace('  <meta name="description" content="">\n', ""), "Snacks")
    assert '<head>\n  <meta name="description" content="Snacks">' in patched


def test_existing_language_is_kept():
    assert '<html lang="de">' in web_metadata.patch_index(INDEX.replace("<html>", '<html lang="de">'), "x")


def test_index_gets_a_link_preview_once():
    metadata = {"name": "Snack & Co", "description": "Snacks", "url": "https://example.test/app/"}
    patched = web_metadata.add_link_preview(INDEX, metadata)
    head, body = patched.split("</head>")
    assert '<link rel="canonical" href="https://example.test/app/">' in head
    assert '<meta property="og:title" content="Snack &amp; Co">' in head
    assert '<meta property="og:image" content="https://example.test/app/icons/Icon-512.png">' in head
    assert body.startswith("<body>\n  <noscript><h1>Snack &amp; Co</h1>")
    assert web_metadata.add_link_preview(patched, metadata) == patched


def test_index_without_address_gets_no_link_preview():
    assert web_metadata.add_link_preview(INDEX, {"name": "x", "description": "y", "url": ""}) == INDEX


def test_manifest_gets_description_and_short_name():
    patched = web_metadata.patch_manifest(MANIFEST, "Snacks", "HackTheSnack")
    assert patched["description"] == "Snacks"
    assert patched["short_name"] == "HackTheSnack"
    assert patched["start_url"] == "."


def test_build_is_patched_and_service_worker_hashes_match(tmp_path):
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    (tmp_path / "flutter_service_worker.js").write_text(WORKER, encoding="utf-8")

    web_metadata.apply(PYPROJECT, tmp_path)

    index = (tmp_path / "index.html").read_bytes()
    manifest = (tmp_path / "manifest.json").read_bytes()
    worker = (tmp_path / "flutter_service_worker.js").read_text(encoding="utf-8")
    assert b'content="HackTheSnack - estimate the recipe' in index
    assert json.loads(manifest)["short_name"] == "HackTheSnack"
    index_md5, manifest_md5 = hashlib.md5(index).hexdigest(), hashlib.md5(manifest).hexdigest()
    assert f'"index.html": "{index_md5}"' in worker
    assert f'"/": "{index_md5}"' in worker
    assert f'"manifest.json": "{manifest_md5}"' in worker
    assert '"flutter.js": "76f08d47ff9f5715220992f993002504"' in worker


def test_empty_description_is_an_error(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "x"\ndescription = ""\n', encoding="utf-8")
    with pytest.raises(ValueError):
        web_metadata.read_metadata(pyproject)
