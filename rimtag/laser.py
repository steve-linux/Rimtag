# SPDX-License-Identifier: GPL-3.0-or-later
"""Esportazione 2D per il taglio laser: SVG e DXF in millimetri.

Due livelli, con le convenzioni che riconoscono quasi tutti i programmi per
laser (LightBurn, LaserGRBL, RDWorks, xTool…):

- TAGLIO: contorno esterno e fori della base, linea rossa sottile
  (DXF: layer «TAGLIO», colore 1 = rosso);
- INCISIONE: la scritta (e i motivi), riempita in nero nell'SVG
  (DXF: layer «INCISIONE», colore 5 = blu).

Il kerf (larghezza del taglio) si compensa allargando il pezzo di kerf/2:
il contorno esterno va in fuori e i fori si stringono, così il pezzo tagliato
esce della misura disegnata.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from shapely import affinity
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient

from .tag import TagModel
from .text2d import as_polygons

CUT_LAYER = "TAGLIO"
ENGRAVE_LAYER = "INCISIONE"


def laser_geometry(model: TagModel, dx: float = 0.0, dy: float = 0.0, kerf: float = 0.0,
                   engrave: bool = True) -> tuple[BaseGeometry, BaseGeometry]:
    """Contorno da tagliare e scritta da incidere, spostati in (dx, dy)."""
    cut = model.base2d
    if kerf > 0:
        cut = cut.buffer(kerf / 2, join_style="mitre", mitre_limit=2.0)
    # con le lettere piatte il pezzo È la scritta: si taglia e basta
    text = model.text2d if engrave and not model.params.flat else Polygon()
    return affinity.translate(cut, dx, dy), affinity.translate(text, dx, dy)


def _rings(geom: BaseGeometry):
    """Anelli chiusi di tutti i poligoni: prima l'esterno, poi i buchi."""
    for poly in as_polygons(geom):
        poly = orient(poly, sign=1.0)
        yield list(poly.exterior.coords)[:-1]
        for hole in poly.interiors:
            yield list(hole.coords)[:-1]


def _bounds(items: list[tuple[BaseGeometry, BaseGeometry]]) -> tuple[float, float]:
    w = h = 0.0
    for cut, _ in items:
        if not cut.is_empty:
            _, _, x1, y1 = cut.bounds
            w, h = max(w, x1), max(h, y1)
    return w, h


def write_svg(models: list[tuple[TagModel, float, float]], path: str | Path, kerf: float = 0.0,
              engrave: bool = True, sheet: tuple[float, float] | None = None) -> None:
    """SVG in mm (1 unità = 1 mm). `sheet` fissa la misura del foglio."""
    geo = [laser_geometry(m, dx, dy, kerf, engrave) for m, dx, dy in models]
    # margine di 1 mm: le linee del contorno non toccano il bordo del foglio
    shift = 1.0
    geo = [(affinity.translate(c, shift, shift), affinity.translate(t, shift, shift)) for c, t in geo]
    w, content_h = _bounds(geo)
    content_h += shift
    w += shift
    h = content_h
    if sheet:
        w, h = max(w, sheet[0]), max(content_h, sheet[1])

    def path_d(geom):
        parts = []
        for ring in _rings(geom):
            # SVG ha la y verso il basso: i pezzi partono dall'angolo in alto a
            # sinistra, dove quasi tutti i programmi per laser hanno l'origine
            pts = " L ".join(f"{x:.3f},{content_h - y:.3f}" for x, y in ring)
            parts.append(f"M {pts} Z")
        return " ".join(parts)

    names = ", ".join(escape(m.params.name) for m, _, _ in models)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}mm" height="{h:.3f}mm" '
        f'viewBox="0 0 {w:.3f} {h:.3f}">',
        f"<title>RimTag - {names}</title>",
        f'<g id="{ENGRAVE_LAYER}" fill="#000000" fill-rule="evenodd" stroke="none">',
    ]
    out += [f'<path d="{path_d(t)}"/>' for _, t in geo if not t.is_empty]
    out.append("</g>")
    out.append(f'<g id="{CUT_LAYER}" fill="none" stroke="#ff0000" stroke-width="0.1">')
    out += [f'<path d="{path_d(c)}"/>' for c, _ in geo if not c.is_empty]
    out += ["</g>", "</svg>", ""]
    Path(path).write_text("\n".join(out), encoding="utf-8")


def write_dxf(models: list[tuple[TagModel, float, float]], path: str | Path, kerf: float = 0.0,
              engrave: bool = True) -> None:
    """DXF R12 (ASCII, letto da tutti) con polilinee chiuse in mm."""
    geo = [laser_geometry(m, dx, dy, kerf, engrave) for m, dx, dy in models]
    lines: list[str] = []

    def g(code, value):
        lines.extend([str(code), str(value)])

    # intestazione: unità in millimetri
    g(0, "SECTION"); g(2, "HEADER")
    g(9, "$ACADVER"); g(1, "AC1009")
    g(9, "$INSUNITS"); g(70, 4)
    g(0, "ENDSEC")
    # livelli
    g(0, "SECTION"); g(2, "TABLES")
    g(0, "TABLE"); g(2, "LAYER"); g(70, 2)
    for name, color in ((CUT_LAYER, 1), (ENGRAVE_LAYER, 5)):
        g(0, "LAYER"); g(2, name); g(70, 0); g(62, color); g(6, "CONTINUOUS")
    g(0, "ENDTAB"); g(0, "ENDSEC")
    # disegno
    g(0, "SECTION"); g(2, "ENTITIES")
    for cut, text in geo:
        for layer, geom in ((CUT_LAYER, cut), (ENGRAVE_LAYER, text)):
            for ring in _rings(geom):
                g(0, "POLYLINE"); g(8, layer); g(66, 1); g(70, 1)  # 70=1: chiusa
                g(10, 0.0); g(20, 0.0); g(30, 0.0)
                for x, y in ring:
                    g(0, "VERTEX"); g(8, layer); g(10, f"{x:.4f}"); g(20, f"{y:.4f}"); g(30, 0.0)
                g(0, "SEQEND"); g(8, layer)
    g(0, "ENDSEC")
    g(0, "EOF")
    Path(path).write_text("\n".join(lines) + "\n", encoding="ascii", errors="replace")


def write_laser(model: TagModel, path: str | Path, kerf: float = 0.0, engrave: bool = True) -> None:
    """Una targhetta in SVG o DXF, secondo l'estensione del file."""
    items = [(model, 0.0, 0.0)]
    if str(path).lower().endswith(".dxf"):
        write_dxf(items, path, kerf, engrave)
    else:
        write_svg(items, path, kerf, engrave)
