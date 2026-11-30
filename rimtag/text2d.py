# SPDX-License-Identifier: GPL-3.0-or-later
"""Trasforma un testo in un contorno 2D (shapely) usando un font TTF.

Il testo viene composto con HarfBuzz, così i font corsivi usano le loro
legature e le varianti contestuali e le lettere si attaccano come previsto
dal disegnatore del font.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

FONT_DIR = Path(__file__).parent / "fonts"

# Nome mostrato nell'interfaccia -> (file, variazioni del font variabile)
FONTS: dict[str, tuple[str, dict[str, float]]] = {
    "Pacifico": ("Pacifico-Regular.ttf", {}),
    "Allura": ("Allura-Regular.ttf", {}),
    "Anton (stampatello)": ("Anton-Regular.ttf", {}),
    "Bebas Neue (stampatello)": ("BebasNeue-Regular.ttf", {}),
    "Chewy": ("Chewy-Regular.ttf", {}),
    "Cookie": ("Cookie-Regular.ttf", {}),
    "Damion": ("Damion-Regular.ttf", {}),
    "Dancing Script": ("DancingScript.ttf", {"wght": 700}),
    "Grand Hotel": ("GrandHotel-Regular.ttf", {}),
    "Great Vibes": ("GreatVibes-Regular.ttf", {}),
    "Leckerli One": ("LeckerliOne-Regular.ttf", {}),
    "Lobster": ("Lobster-Regular.ttf", {}),
    "Mr Dafoe": ("MrDafoe-Regular.ttf", {}),
    "Norican": ("Norican-Regular.ttf", {}),
    "Parisienne": ("Parisienne-Regular.ttf", {}),
    "Satisfy": ("Satisfy-Regular.ttf", {}),
    "Varela Round (tipo Arial Rounded)": ("VarelaRound-Regular.ttf", {}),
    "Yellowtail": ("Yellowtail-Regular.ttf", {}),
}


CUSTOM_SUFFIX = " (dal computer)"


def register_font(path: str | Path) -> str:
    """Aggiunge un font TTF/OTF preso dal computer e ne restituisce il nome.

    Il font non viene copiato in RimTag: si usa il file dov'è (così si possono
    usare font con licenza personale, es. Arial Rounded su Windows).
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError(f"font non trovato: {path}")
    try:
        tt = TTFont(path, fontNumber=0, lazy=True)
        family = tt["name"].getBestFullName() or path.stem
    except Exception as e:  # file non valido
        raise ValueError(f"non è un font leggibile: {path.name}") from e
    name = f"{family}{CUSTOM_SUFFIX}"
    FONTS[name] = (str(path), {})  # FONT_DIR / percorso assoluto = percorso assoluto
    _load.cache_clear()
    return name


def custom_fonts() -> dict[str, str]:
    """Font aggiunti dal computer: nome -> percorso del file."""
    return {k: v[0] for k, v in FONTS.items() if k.endswith(CUSTOM_SUFFIX)}


class _FlattenPen(BasePen):
    """Penna che converte le curve del glifo in polilinee."""

    def __init__(self, glyphset, steps: int = 8):
        super().__init__(glyphset)
        self.steps = steps
        self.contours: list[list[tuple[float, float]]] = []
        self._cur: list[tuple[float, float]] = []

    def _moveTo(self, pt):
        self._cur = [pt]

    def _lineTo(self, pt):
        self._cur.append(pt)

    def _curveToOne(self, p1, p2, p3):
        p0 = self._getCurrentPoint()
        n = self.steps
        for i in range(1, n + 1):
            t = i / n
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            self._cur.append((x, y))

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        n = self.steps
        for i in range(1, n + 1):
            t = i / n
            mt = 1 - t
            x = mt**2 * p0[0] + 2 * mt * t * p1[0] + t**2 * p2[0]
            y = mt**2 * p0[1] + 2 * mt * t * p1[1] + t**2 * p2[1]
            self._cur.append((x, y))

    def _closePath(self):
        if len(self._cur) >= 3:
            self.contours.append(self._cur)
        self._cur = []

    _endPath = _closePath


@dataclass(frozen=True)
class _LoadedFont:
    ttfont: TTFont
    hb_font: hb.Font
    glyphset: object
    upem: int
    cap_height: float


@lru_cache(maxsize=None)
def _load(name: str) -> _LoadedFont:
    file, variations = FONTS[name]
    path = FONT_DIR / file
    ttfont = TTFont(path)
    blob = hb.Blob.from_file_path(str(path))
    hb_font = hb.Font(hb.Face(blob))
    if variations:
        hb_font.set_variations(variations)
    glyphset = ttfont.getGlyphSet(location=variations or None)
    upem = ttfont["head"].unitsPerEm
    # altezza delle maiuscole misurata sulla «H»: il valore dichiarato nel
    # font (OS/2 sCapHeight) in alcuni font è sbagliato o assente
    cap = 0.0
    gname = ttfont.getBestCmap().get(ord("H"))
    if gname:
        pen = _FlattenPen(glyphset)
        glyphset[gname].draw(pen)
        ys = [y for c in pen.contours for _, y in c]
        if ys:
            cap = max(ys)
    if cap <= 0:
        cap = getattr(ttfont["OS/2"], "sCapHeight", 0) or upem * 0.7
    return _LoadedFont(ttfont, hb_font, glyphset, upem, float(cap))


def _glyph_geometry(lf: _LoadedFont, glyph_name: str) -> BaseGeometry:
    pen = _FlattenPen(lf.glyphset)
    lf.glyphset[glyph_name].draw(pen)
    # Regola pari/dispari dentro un glifo: XOR dei contorni dà i buchi giusti.
    geom: BaseGeometry = Polygon()
    for c in pen.contours:
        p = Polygon(c).buffer(0)
        if not p.is_empty:
            geom = geom.symmetric_difference(p)
    return geom


def text_outline(text: str, font: str, cap_height_mm: float) -> BaseGeometry:
    """Contorno del testo in millimetri, con la linea di base a y=0.

    `cap_height_mm` è l'altezza delle maiuscole.
    """
    lf = _load(font)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(lf.hb_font, buf, {"kern": True, "liga": True, "calt": True})

    order = lf.ttfont.getGlyphOrder()
    pieces = []
    x = y = 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        g = _glyph_geometry(lf, order[info.codepoint])
        if not g.is_empty:
            pieces.append(affinity.translate(g, x + pos.x_offset, y + pos.y_offset))
        x += pos.x_advance
        y += pos.y_advance

    # Tra glifi diversi le sovrapposizioni si uniscono (le lettere legate).
    outline = unary_union(pieces) if pieces else Polygon()
    scale = cap_height_mm / lf.cap_height
    outline = affinity.scale(outline, scale, scale, origin=(0, 0))
    return outline.buffer(0)


def as_polygons(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
