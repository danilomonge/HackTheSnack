"""The published build starts with compiled modules and a loading screen (``.github/scripts/web_startup.py``)."""

import hashlib
import importlib.util
import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "web_startup.py"
_spec = importlib.util.spec_from_file_location("web_startup", SCRIPT)
web_startup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(web_startup)

# The parts of Flet 0.28.3's files that the script changes.
WORKER = '''importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

self.initPyodide = async function () {
    self.pyodide = await loadPyodide();
    flet_js.documentUrl = documentUrl;
    await self.pyodide.runPythonAsync(`
    import sys, runpy, traceback
    from pyodide.http import pyfetch
    response = await pyfetch("assets/app/app.zip")
    await response.unpack_archive()
    sys.path.append("__pypackages__")
  `);
    self.postMessage("initialized");
};'''
INDEX = "<!DOCTYPE html><html><head>\n</head>\n\n<body>\n  <script src=\"flutter_bootstrap.js\"></script>\n</body></html>"


def _app() -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("main.py", 'from backend import thing\nimport numpy\nprint(thing.NAME, numpy.__doc__)\n')
        archive.writestr("backend/thing.py", '"""Kept."""\nNAME = "ok"\n')
        archive.writestr("pyproject.toml", "[project]\n")
        archive.writestr("__pypackages__/numpy/__init__.py", '"""Needed."""\n')
        archive.writestr("__pypackages__/numpy/f2py/__init__.py", "")
        archive.writestr("__pypackages__/other.py", "A = 1\n")
    return data.getvalue()


def test_compiled_app_runs_without_its_source(tmp_path):
    with zipfile.ZipFile(io.BytesIO(web_startup.compile_app(_app()))) as archive:
        names = set(archive.namelist())
        archive.extractall(tmp_path)
    assert names == {
        "main.pyc", "backend/thing.pyc", "pyproject.toml", "__pypackages__/numpy/__init__.pyc", "__pypackages__/other.pyc",
    }
    code = "import sys, runpy; sys.path[:0] = ['.', '__pypackages__']; runpy.run_module('main', run_name='__main__')"
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert done.stdout.strip() == "ok Needed.", done.stderr


def test_app_with_a_syntax_error_is_refused():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("main.py", "def (:\n")
    with pytest.raises(ValueError):
        web_startup.compile_app(data.getvalue())


def test_worker_downloads_the_app_before_pyodide_starts():
    patched = web_startup.patch_worker(WORKER)
    assert patched.index("const appZip = fetch(") < patched.index("importScripts(")
    assert 'unpackArchive(await appZip, "zip")' in patched
    assert "pyfetch" not in patched


@pytest.mark.parametrize("text", [
    WORKER.replace("v0.27.2", "v0.29.0"),  # another Python version could not load the compiled modules
    WORKER.replace("pyfetch(", "fetch_it("),
])
def test_unknown_worker_is_refused(text):
    with pytest.raises(ValueError):
        web_startup.patch_worker(text)


def test_index_gets_the_loading_screen_once():
    patched = web_startup.patch_index(INDEX)
    assert patched.count('id="loading-script"') == 1
    assert 'rel="preconnect"' in patched.split("</head>")[0]
    assert web_startup.patch_index(patched) == patched


def test_service_worker_knows_the_changed_files(tmp_path):
    (tmp_path / "assets/app").mkdir(parents=True)
    (tmp_path / "assets/app/app.zip").write_bytes(_app())
    (tmp_path / "python-worker.js").write_text(WORKER, encoding="utf-8")
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    names = ["index.html", "/", "python-worker.js", "assets/app/app.zip"]
    (tmp_path / "flutter_service_worker.js").write_text(
        "const RESOURCES = {" + ",\n".join(f'"{name}": "{"0" * 32}"' for name in names) + "};", encoding="utf-8")

    web_startup.apply(tmp_path)

    worker = (tmp_path / "flutter_service_worker.js").read_text(encoding="utf-8")
    for name in names:
        data = (tmp_path / ("index.html" if name == "/" else name)).read_bytes()
        assert f'"{name}": "{hashlib.md5(data).hexdigest()}"' in worker
