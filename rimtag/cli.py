# SPDX-License-Identifier: GPL-3.0-or-later
"""Uso da terminale: python -m rimtag.cli Nome1 Nome2 --font Pacifico -o cartella"""

from __future__ import annotations

import argparse
import re
from dataclasses import replace
from pathlib import Path

from .export import arrange, write_3mf, write_plate_3mf, write_plate_stl, write_stl
from .laser import write_dxf, write_svg
from .project import load_project
from .tag import (
    DESCENDER_MODES, KEY_SIDES, MOUNTS, PATTERNS, SHAPES, TEXT_STYLES, TagParams, build_tag, filament_grams,
)
from .text2d import FONTS, register_font


def safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_") or "targhetta"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rimtag", description=__doc__)
    ap.add_argument("names", nargs="*", help="nomi (oppure --project)")
    ap.add_argument("--project", type=Path, help="progetto .rimtag: nomi e impostazioni")
    ap.add_argument("--font", default="Pacifico", help="nome del font: " + ", ".join(FONTS))
    ap.add_argument("--font-file", type=Path, help="font TTF/OTF dal computer (sostituisce --font)")
    ap.add_argument("--shape", choices=SHAPES, default="nome", help="forma della targhetta")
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
    ap.add_argument("--style", choices=TEXT_STYLES, default="rilievo", help="scritta in rilievo, a filo o incisa")
    ap.add_argument("--depth", type=float, default=1.0, help="rilievo o profondità della scritta in mm")
    ap.add_argument("--base", type=float, default=2.0, help="spessore della base in mm")
    ap.add_argument("--pattern", choices=PATTERNS, default="nessuno", help="motivo su targhetta e medagliette")
    ap.add_argument("--nfc", action="store_true", help="tasca nascosta per un tag NFC")
    ap.add_argument("--plate", nargs=2, type=float, metavar=("LARGH", "PROF"),
                    help="sistema tutti i nomi su piatti di questa misura (mm) invece di un file per nome")
    ap.add_argument("--logo", type=Path, help="immagine del logo (SVG, PNG, JPG): forma «logo»")
    ap.add_argument("--logo-size", type=float, default=35.0, help="lato più lungo del logo in mm")
    ap.add_argument("--logo-invert", action="store_true", help="logo chiaro su fondo scuro")
    ap.add_argument("--logo-name", action="store_true", help="aggiunge il nome sotto il logo")
    ap.add_argument("--laser", action="store_true", help="scrive anche SVG e DXF per il taglio laser")
    ap.add_argument("--kerf", type=float, default=0.0, help="laser: larghezza del taglio in mm")
    ap.add_argument("--no-engrave", action="store_true", help="laser: solo taglio, senza incidere la scritta")
    ap.add_argument("--stem", type=float, default=7.0, help="diametro dello stelo in mm")
    ap.add_argument("-o", "--out", type=Path, default=Path("."))
    args = ap.parse_args(argv)
    if args.font_file:
        args.font = register_font(args.font_file)
    elif args.font not in FONTS:
        ap.error(f"font sconosciuto: {args.font}")

    args.out.mkdir(parents=True, exist_ok=True)
    if args.project:
        names, base_params, _ = load_project(args.project)
        names = args.names or names
        make = lambda n: replace(base_params, name=n)  # noqa: E731
    else:
        names = args.names or (["logo"] if args.logo and not args.logo_name else [])
        if args.logo:
            args.shape = "logo"
        make = lambda n: TagParams(  # noqa: E731
            name=n, font=args.font, mount=args.mount, cap_height=args.height, bold=args.bold,
            uppercase=args.upper, flat=args.flat, descender=args.descender,
            glass_thickness=args.glass, stem_diameter=args.stem, hook_length=args.hook_length,
            shape=args.shape, shape_height=args.shape_height,
            key_hole=args.key_hole, key_side=args.key_side, key_pos=args.key_pos,
            text_style=args.style, text_thickness=args.depth, base_thickness=args.base,
            pattern=args.pattern, nfc=args.nfc,
            logo_path=str(args.logo or ""), logo_size=args.logo_size, logo_invert=args.logo_invert,
            logo_with_name=args.logo_name)
    if not names:
        ap.error("servono dei nomi o un --project")

    models = []
    for name in names:
        model = build_tag(make(name))
        models.append(model)
        minx, miny, maxx, maxy = model.base2d.bounds
        print(f"{name}: {maxx - minx:.1f} x {maxy - miny:.1f} mm, ~{filament_grams(model):.1f} g PLA"
              + "".join(f"\n  ! {w}" for w in model.warnings))
        if not args.plate:
            stem = args.out / safe_filename(name)
            write_stl(model, stem.with_suffix(".stl"))
            write_3mf(model, stem.with_suffix(".3mf"))
            if args.laser:
                write_svg([(model, 0, 0)], stem.with_suffix(".svg"), args.kerf, not args.no_engrave)
                write_dxf([(model, 0, 0)], stem.with_suffix(".dxf"), args.kerf, not args.no_engrave)
    if args.plate:
        plates = arrange(models, *args.plate)
        for i, items in enumerate(plates, 1):
            stem = args.out / ("piatto" if len(plates) == 1 else f"piatto_{i}")
            write_plate_3mf(items, stem.with_suffix(".3mf"))
            write_plate_stl(items, stem.with_suffix(".stl"))
            if args.laser:
                write_svg(items, stem.with_suffix(".svg"), args.kerf, not args.no_engrave, tuple(args.plate))
                write_dxf(items, stem.with_suffix(".dxf"), args.kerf, not args.no_engrave)
        print(f"{len(models)} nomi su {len(plates)} piatt{'o' if len(plates) == 1 else 'i'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
