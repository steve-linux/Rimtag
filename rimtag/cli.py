# SPDX-License-Identifier: GPL-3.0-or-later
"""Uso da terminale: python -m rimtag.cli Nome1 Nome2 --font Pacifico -o cartella"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from .export import write_3mf, write_stl
from .tag import DESCENDER_MODES, KEY_SIDES, MOUNTS, SHAPES, TagParams, build_tag, filament_grams
from .text2d import FONTS


def safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_") or "targhetta"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rimtag", description=__doc__)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--font", choices=list(FONTS), default="Pacifico")
    ap.add_argument("--shape", choices=SHAPES, default="nome", help="nome, albero o bastoncino")
    ap.add_argument("--shape-height", type=float, default=75.0, help="altezza di albero e bastoncino in mm")
    ap.add_argument("--mount", choices=MOUNTS, default="fessura")
    ap.add_argument("--height", type=float, default=12.0, help="altezza maiuscole in mm")
    ap.add_argument("--bold", type=float, default=0.0, help="mm aggiunti ai tratti (font sottili)")
    ap.add_argument("--flat", action="store_true", help="lettere piatte: un pezzo unico senza rilievo né bordo")
    ap.add_argument("--upper", action="store_true", help="nome tutto in maiuscolo")
    ap.add_argument("--descender", choices=DESCENDER_MODES, default="auto",
                    help="lettere sotto la riga col gancio: auto, accorcia, taglia, abbassa")
    ap.add_argument("--glass", type=float, default=2.5, help="spessore del bordo del bicchiere in mm")
    ap.add_argument("--hook-length", type=float, default=0.0, help="lunghezza del ritorno del gancio (0 = automatica)")
    ap.add_argument("--key-hole", type=float, default=4.5, help="portachiavi: diametro del foro in mm")
    ap.add_argument("--key-side", choices=KEY_SIDES, default="sinistra", help="portachiavi: lato del foro")
    ap.add_argument("--key-pos", type=float, default=50.0, help="portachiavi: punto sul lato in %% (0-100)")
    ap.add_argument("--stem", type=float, default=7.0, help="diametro dello stelo in mm")
    ap.add_argument("-o", "--out", type=Path, default=Path("."))
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    for name in args.names:
        p = TagParams(name=name, font=args.font, mount=args.mount, cap_height=args.height, bold=args.bold,
                      uppercase=args.upper, flat=args.flat, descender=args.descender,
                      glass_thickness=args.glass, stem_diameter=args.stem, hook_length=args.hook_length,
                      shape=args.shape, shape_height=args.shape_height,
                      key_hole=args.key_hole, key_side=args.key_side, key_pos=args.key_pos)
        model = build_tag(p)
        stem = args.out / safe_filename(name)
        write_stl(model, stem.with_suffix(".stl"))
        write_3mf(model, stem.with_suffix(".3mf"))
        minx, miny, maxx, maxy = model.base2d.bounds
        print(f"{name}: {maxx - minx:.1f} x {maxy - miny:.1f} mm, ~{filament_grams(model):.1f} g PLA"
              + "".join(f"\n  ! {w}" for w in model.warnings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
