# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepara la versione web di RimTag in site/app/.

    python web/build.py

- copia la pagina (web/app/*);
- impacchetta in rimtag-py.zip il codice di RimTag che serve nel browser
  (senza la finestra Qt) più i sostituti di manifold3d e uharfbuzz (web/py/);
- copia i font;
- scarica (una volta sola) Manifold e HarfBuzz in WebAssembly e three.js in site/app/lib/.

Nel browser Pyodide (Python), Manifold, HarfBuzz e i font si caricano dal CDN
jsDelivr, che è gratuito: così Netlify serve solo la pagina (circa 60 KB).
Le copie in site/app/lib/ e site/app/fonts/ servono solo se il CDN non risponde;
three.js invece si serve sempre da site/app/lib/three/.
site/app/ è generata: non va nel repository.
"""

from __future__ import annotations

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "app"
MANIFOLD = "https://cdn.jsdelivr.net/npm/manifold-3d@3.5.5/"
HARFBUZZ = "https://cdn.jsdelivr.net/npm/harfbuzzjs@1.6.4/"
THREE = "https://cdn.jsdelivr.net/npm/three@0.180.0/"
LIBS = {
    "lib/manifold/manifold.js": MANIFOLD + "manifold.js",
    "lib/manifold/manifold.wasm": MANIFOLD + "manifold.wasm",
    "lib/manifold/LICENSE": MANIFOLD + "LICENSE",
    "lib/harfbuzz/index.mjs": HARFBUZZ + "dist/index.mjs",
    "lib/harfbuzz/harfbuzz.js": HARFBUZZ + "dist/harfbuzz.js",
    "lib/harfbuzz/harfbuzz.wasm": HARFBUZZ + "dist/harfbuzz.wasm",
    "lib/harfbuzz/LICENSE": HARFBUZZ + "LICENSE",
    # three.js (anteprima 3D) si serve da qui e non dal CDN: è la prima cosa
    # che la pagina carica, prima che l'utente chieda di generare qualcosa
    "lib/three/three.module.min.js": THREE + "build/three.module.min.js",
    "lib/three/three.core.min.js": THREE + "build/three.core.min.js",
    "lib/three/addons/controls/OrbitControls.js": THREE + "examples/jsm/controls/OrbitControls.js",
    "lib/three/LICENSE": THREE + "LICENSE",
}
# moduli di RimTag che servono nel browser (la finestra Qt no)
MODULES = ["__init__.py", "tag.py", "text2d.py", "logo.py", "export.py", "laser.py"]


def _version() -> str:
    ns: dict = {}
    exec((ROOT / "rimtag" / "__init__.py").read_text(), ns)
    return ns["__version__"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "web" / "app").iterdir():
        if f.is_file():
            shutil.copy2(f, OUT / f.name)
    # i font si prendono da jsDelivr al tag della versione (se il tag non c'è
    # ancora, il worker ripiega sulle copie in site/app/fonts/)
    worker = OUT / "worker.js"
    worker.write_text(worker.read_text().replace("__RIMTAG_TAG__", f"v{_version()}"))

    for rel, url in LIBS.items():
        dest = OUT / rel
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            print("scarico", url)
            with urllib.request.urlopen(url) as r:
                dest.write_bytes(r.read())

    with zipfile.ZipFile(OUT / "rimtag-py.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for m in MODULES:
            z.write(ROOT / "rimtag" / m, f"rimtag/{m}")
        for f in sorted((ROOT / "web" / "py").glob("*.py")):
            z.write(f, f.name)

    fonts = OUT / "fonts"
    fonts.mkdir(exist_ok=True)
    for f in (ROOT / "rimtag" / "fonts").iterdir():
        shutil.copy2(f, fonts / f.name)
    print("pronto:", OUT)


if __name__ == "__main__":
    sys.exit(main())
