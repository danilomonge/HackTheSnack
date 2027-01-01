"""Makes the published web app start faster and shows something while it loads.

``flet build web`` leaves three things that make the start slow or look broken:

* ``assets/app/app.zip`` holds Python source, so every visit compiles about 300
  modules inside the browser. This script stores compiled modules instead and
  leaves out parts of NumPy that are never used.
* ``python-worker.js`` asks for ``app.zip`` only after Pyodide has started. The
  file is now requested first and downloads at the same time.
* After the splash picture the page stays empty until Python runs. A loading
  screen covers that gap and says so when something failed.

The compiled files only work with the Python version of Pyodide, so this must run
with that version (see ``PYODIDE`` and ``PYTHON``); the script refuses anything else.

Usage (from the repository root, after ``web_metadata.py``)::

    python3.12 .github/scripts/web_startup.py hts_lib/build/web
"""

from __future__ import annotations

import compileall
import hashlib
import py_compile
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_metadata import update_service_worker  # noqa: E402

#: Flet 0.28.3 loads this Pyodide release, which contains this Python version.
PYODIDE = "pyodide/v0.27."
PYTHON = (3, 12)

APP_ZIP = "assets/app/app.zip"
#: Needed to build other packages, or only examples.
UNUSED = ("numpy/f2py", "numpy/random/_examples", "numpy/_core/include")

_WORKER_PATCHES = (
    (
        'importScripts("https://cdn.jsdelivr.net/',
        "// Downloads while Pyodide starts. A failure is reported where it is awaited.\n"
        'const appZip = fetch("assets/app/app.zip").then((response) => {\n'
        '    if (!response.ok) throw new Error(`app.zip: HTTP ${response.status}`);\n'
        "    return response.arrayBuffer();\n"
        "});\n"
        "appZip.catch(() => {});\n"
        'importScripts("https://cdn.jsdelivr.net/',
    ),
    (
        "    await self.pyodide.runPythonAsync(`",
        '    self.pyodide.unpackArchive(await appZip, "zip");\n    await self.pyodide.runPythonAsync(`',
    ),
    ('    self.postMessage("initialized");', '    self.appStarted = true;\n    self.postMessage("initialized");'),
    ("    from pyodide.http import pyfetch\n", ""),
    ('    response = await pyfetch("assets/app/app.zip")\n', ""),
    ("    await response.unpack_archive()\n", ""),
)

_PRECONNECT = """  <link rel="preconnect" href="https://cdn.jsdelivr.net">
  <link rel="preconnect" href="https://www.gstatic.com" crossorigin>
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
"""

_LOADING_STYLE = """  <style>
    #loading { position: fixed; inset: 0; z-index: 10; display: flex; flex-direction: column; align-items: center;
      justify-content: center; gap: 20px; padding: 24px; box-sizing: border-box; background: #fff; color: #2b321f;
      font: 16px/1.5 system-ui, sans-serif; text-align: center; }
    #loading img { width: min(420px, 80vw); height: auto; }
    #loading p { margin: 0; max-width: 34em; }
    #loading-bar { width: min(240px, 60vw); height: 6px; border-radius: 3px; background: #f0f4e3; overflow: hidden; }
    #loading-bar::after { content: ""; display: block; width: 40%; height: 100%; border-radius: 3px;
      background: #2b321f; animation: loading 1.4s ease-in-out infinite; }
    #loading.failed #loading-bar { display: none; }
    @keyframes loading { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
    @media (prefers-reduced-motion: reduce) { #loading-bar::after { width: 100%; animation: none; opacity: .5; } }
  </style>
"""

#: Added by a script, so that browsers without JavaScript keep the <noscript> text.
_LOADING_SCRIPT = """  <script id="loading-script">
    (function () {
      const box = document.createElement("div");
      box.id = "loading";
      box.setAttribute("role", "status");
      box.innerHTML = '<img src="Title.png" width="2400" height="290" alt="Hack the Snack">' +
        '<div id="loading-bar"></div><p>Loading the app</p>';
      document.body.append(box);
      const text = box.querySelector("p");
      const slow = setTimeout(() => {
        text.textContent = "Still loading. The first visit takes longer because the app has to be downloaded once.";
      }, 10000);
      const fail = () => {
        clearTimeout(slow);
        box.classList.add("failed");
        text.textContent = "The app could not be loaded. Please check your connection and reload the page.";
      };
      const done = (event) => {
        if (event.data === "initialized") return;  // the next message draws the first page
        pythonWorker.removeEventListener("message", done);
        clearTimeout(slow);
        requestAnimationFrame(() => requestAnimationFrame(() => box.remove()));
      };
      pythonWorker.addEventListener("message", done);
      pythonWorker.addEventListener("error", fail);
    })();
  </script>
"""


def patch_worker(text: str) -> str:
    """Downloads ``app.zip`` at once, and reports a failed start as an error of the worker."""
    if PYODIDE not in text:
        raise ValueError(f"python-worker.js does not load {PYODIDE}x: check PYODIDE and PYTHON in {__file__}")
    for old, new in _WORKER_PATCHES:
        if text.count(old) != 1:
            raise ValueError(f"python-worker.js has changed, not found exactly once: {old!r}")
        text = text.replace(old, new)
    return text + (
        "\n\n// An error inside an async function does not reach the page by itself.\n"
        'self.addEventListener("unhandledrejection", (event) => {\n'
        "    if (!self.appStarted) setTimeout(() => { throw event.reason; });\n"
        "});\n"
    )


def patch_index(text: str) -> str:
    """Adds the loading screen and opens the connections to the other hosts early."""
    if 'id="loading-script"' in text:
        return text
    for tag in ("</head>", "</body>"):
        if text.count(tag) != 1:
            raise ValueError(f"index.html: expected one {tag}")
    text = text.replace("</head>", f"{_PRECONNECT}{_LOADING_STYLE}</head>")
    return text.replace("</body>", f"{_LOADING_SCRIPT}</body>")


def compile_app(data: bytes) -> bytes:
    """The app archive with compiled modules (``x.pyc`` in place of ``x.py``) and without unused parts."""
    with tempfile.TemporaryDirectory() as tmp:
        root, source = Path(tmp, "app"), Path(tmp, "app.zip")
        source.write_bytes(data)
        with zipfile.ZipFile(source) as archive:
            archive.extractall(root)
        packages = root / "__pypackages__"
        for name in UNUSED:
            shutil.rmtree(packages / name, ignore_errors=True)
        options = {
            "quiet": 1,
            "legacy": True,
            "force": True,
            "stripdir": str(root),
            "invalidation_mode": py_compile.PycInvalidationMode.UNCHECKED_HASH,
        }
        # Docstrings stay: NumPy does not start without its own.
        compileall.compile_dir(root, **options)
        failed = [path for path in root.rglob("*.py")
                  if packages not in path.parents and not path.with_suffix(".pyc").exists()]
        if failed:
            raise ValueError(f"could not be compiled: {failed}")
        target = Path(tmp, "out.zip")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(root.rglob("*")):
                # Source stays only where it could not be compiled.
                if path.is_file() and not (path.suffix == ".py" and path.with_suffix(".pyc").exists()):
                    archive.write(path, path.relative_to(root).as_posix())
        return target.read_bytes()


def apply(web_dir: Path) -> None:
    web_dir = Path(web_dir)
    changed = {
        "python-worker.js": patch_worker((web_dir / "python-worker.js").read_text(encoding="utf-8")).encode("utf-8"),
        "index.html": patch_index((web_dir / "index.html").read_text(encoding="utf-8")).encode("utf-8"),
        APP_ZIP: compile_app((web_dir / APP_ZIP).read_bytes()),
    }
    for name, data in changed.items():
        (web_dir / name).write_bytes(data)
    hashes = {name: hashlib.md5(data).hexdigest() for name, data in changed.items()}
    hashes["/"] = hashes["index.html"]
    worker = web_dir / "flutter_service_worker.js"
    if worker.exists():
        worker.write_text(update_service_worker(worker.read_text(encoding="utf-8"), hashes), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if sys.version_info[:2] != PYTHON:
        sys.exit(f"Run this with Python {PYTHON[0]}.{PYTHON[1]}, the version inside Pyodide.")
    apply(Path(sys.argv[1]))
    print(f"Compiled the app and added the loading screen in {sys.argv[1]}")
