# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto d'ingresso per gli eseguibili creati con PyInstaller.

`RimTag --selftest CARTELLA` crea targhette di prova ed esporta STL e 3MF
senza aprire la finestra: serve per controllare l'eseguibile dopo la build.
"""
import sys


def selftest(folder: str) -> int:
    from pathlib import Path

    from rimtag.export import write_3mf, write_stl
    from rimtag.tag import MOUNTS, SHAPES, TagParams, build_tag
    from rimtag.text2d import FONTS

    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for font in FONTS:
        combos = [(s, m, False) for s in ("nome", "targhetta") for m in MOUNTS]
        combos += [(s, "fessura", False) for s in SHAPES if s not in ("nome", "targhetta")]
        combos.append(("nome", "gancio", True))  # lettere piatte
        for shape, mount, flat in combos:
            model = build_tag(TagParams(name="Zoë Anna", font=font, mount=mount, shape=shape, flat=flat))
            if len(model.combined().decompose()) != 1:
                print(f"selftest FALLITO: {font} / {shape} / {mount} non è un pezzo unico")
                return 1
            write_stl(model, out / f"prova-{n}.stl")
            write_3mf(model, out / f"prova-{n}.3mf")
            n += 1
    print(f"selftest ok: {n} targhette in {out}")
    return 0


if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
    sys.exit(selftest(sys.argv[2]))

from rimtag.app import main  # noqa: E402

sys.exit(main())
