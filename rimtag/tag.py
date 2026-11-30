# SPDX-License-Identifier: GPL-3.0-or-later
"""Costruisce la targhetta: base sagomata + scritta in rilievo + attacco.

Tutto si disegna in 2D (il piano del piatto di stampa) e poi si estrude:
la targhetta si stampa piatta e non servono supporti.

Attacchi disponibili:
- "fessura": linguetta sotto la prima lettera con una fessura aperta verso
  il basso; si infila sul bordo del bicchiere e il nome resta in piedi.
- "anello": anello aperto a C sul lato sinistro, da agganciare allo stelo
  di un calice.
- "gancio": barra sotto il nome che a destra torna indietro con una curva
  a U; lo spazio tra barra e ritorno è lo spessore del bicchiere, così la
  targhetta si aggancia di lato sul bordo.
- "nessuno": solo la targhetta (segnaposto, calamita, ecc.).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d as m3d
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, box
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from .text2d import FONTS, as_polygons, text_outline

MOUNTS = ("fessura", "gancio", "anello", "nessuno")


@dataclass
class TagParams:
    name: str = "Stefano"
    font: str = "Pacifico"
    cap_height: float = 12.0  # mm, altezza delle maiuscole
    text_thickness: float = 1.0  # mm, rilievo della scritta sopra la base
    base_thickness: float = 2.0  # mm
    border: float = 1.6  # mm, quanto la base sporge attorno alle lettere
    bridge_width: float = 2.0  # mm, ponticelli tra pezzi staccati
    mount: str = "fessura"
    # fessura
    glass_thickness: float = 2.5  # mm, spessore del bordo del bicchiere
    slot_clearance: float = 0.3  # mm in più per farla entrare
    slot_depth: float = 9.0  # mm
    slot_wall: float = 3.0  # mm
    # gancio laterale
    hook_bar: float = 3.0  # mm, spessore della barra e del ritorno
    hook_length: float = 0.0  # mm, lunghezza del ritorno (0 = automatica)
    # anello
    stem_diameter: float = 7.0  # mm, stelo del calice
    ring_width: float = 2.6  # mm
    ring_opening: float = 0.75  # apertura come frazione del diametro
    base_color: str = "#1f2a44"
    text_color: str = "#f5f5f0"

    def __post_init__(self):
        if self.font not in FONTS:
            raise ValueError(f"font sconosciuto: {self.font}")
        if self.mount not in MOUNTS:
            raise ValueError(f"attacco sconosciuto: {self.mount}")


@dataclass
class TagModel:
    params: TagParams
    text2d: BaseGeometry
    base2d: BaseGeometry
    base: m3d.Manifold
    text: m3d.Manifold
    warnings: list[str] = field(default_factory=list)

    def combined(self) -> m3d.Manifold:
        return self.base + self.text

    def volume_mm3(self) -> float:
        return self.combined().volume()


def _connect(geom: BaseGeometry, width: float) -> BaseGeometry:
    """Unisce i pezzi staccati con ponticelli tra i punti più vicini."""
    parts = as_polygons(geom)
    if len(parts) <= 1:
        return geom
    joined = parts[0]
    rest = parts[1:]
    while rest:
        # collega al gruppo il pezzo più vicino
        i = min(range(len(rest)), key=lambda k: joined.distance(rest[k]))
        a, b = nearest_points(joined, rest[i])
        bridge = unary_union([a, b]).convex_hull.buffer(width / 2, cap_style="round")
        joined = unary_union([joined, rest.pop(i), bridge])
    return joined


def _slot_tab(p: TagParams, text: BaseGeometry, base: BaseGeometry) -> tuple[BaseGeometry, BaseGeometry]:
    """Linguetta con fessura sotto la parte sinistra del nome."""
    gap = p.glass_thickness + p.slot_clearance
    tab_w = gap + 2 * p.slot_wall
    minx, miny, maxx, maxy = base.bounds
    # parte un po' dentro la base, sotto la prima lettera
    x0 = minx + p.border + 1.0
    top = max(miny + p.border * 2, 0.5)
    bottom = miny - p.slot_depth - p.slot_wall * 0.5
    tab = box(x0, bottom, x0 + tab_w, top).buffer(0.8, join_style="round").buffer(-0.8, join_style="round")
    slot = box(x0 + p.slot_wall, bottom - 1, x0 + p.slot_wall + gap, miny - 0.0)
    # punta della fessura arrotondata
    slot = unary_union([slot, Point(x0 + p.slot_wall + gap / 2, miny).buffer(gap / 2)])
    return tab, slot


def _side_hook(p: TagParams, text: BaseGeometry, base: BaseGeometry) -> tuple[BaseGeometry, list[str]]:
    """Barra sotto il nome + curva a U a destra + ritorno verso sinistra."""
    warnings = []
    gap = p.glass_thickness + p.slot_clearance
    bh = p.hook_bar
    r = gap / 2 + bh / 2  # raggio della linea mediana della curva
    minx, _, _, _ = base.bounds
    _, _, tmaxx, _ = text.bounds
    x_end = tmaxx + 1.0
    length = p.hook_length or max(12.0, 0.55 * (x_end - minx))
    length = min(length, x_end - minx)

    def path(bar_top):
        y_bar = bar_top - bh / 2
        y_leg = y_bar - 2 * r
        arc = [(x_end + r * np.sin(a), y_bar - r + r * np.cos(a)) for a in np.linspace(0, np.pi, 24)]
        line = LineString([(minx + bh / 2, y_bar), (x_end, y_bar), *arc[1:-1], (x_end, y_leg), (x_end - length, y_leg)])
        hook = line.buffer(bh / 2, cap_style="round", join_style="round", quad_segs=12)
        channel = box(x_end - length - bh, y_leg + bh / 2, x_end, y_bar - bh / 2)
        return hook, channel

    # la barra sta sulla linea di base; se una lettera scende (g, p, y…) sopra
    # al ritorno, il gancio si abbassa sotto la lettera
    bar_top = 0.6
    hook, channel = path(bar_top)
    below = text.intersection(box(x_end - length - bh, -1e3, x_end + 2 * r + bh, bar_top - bh))
    if not below.is_empty:
        bar_top = below.bounds[1] - p.border
        hook, channel = path(bar_top)
        warnings.append("lettere che scendono sotto la riga: gancio abbassato")
    shape = unary_union([base, hook]).difference(channel)
    return _connect(shape, p.bridge_width), warnings


def _ring(p: TagParams, base: BaseGeometry) -> tuple[BaseGeometry, BaseGeometry]:
    """Anello a C a sinistra, con l'apertura verso sinistra."""
    r_in = p.stem_diameter / 2
    r_out = r_in + p.ring_width
    minx, miny, maxx, maxy = base.bounds
    cy = (miny + maxy) / 2
    cx = minx - r_out + p.border
    ring = Point(cx, cy).buffer(r_out, quad_segs=32)
    hole = Point(cx, cy).buffer(r_in, quad_segs=32)
    opening = p.stem_diameter * p.ring_opening
    cut = box(cx - r_out - 1, cy - opening / 2, cx - r_in * 0.3, cy + opening / 2)
    # bordi dell'apertura arrotondati
    c_ring = ring.difference(hole).difference(cut)
    c_ring = c_ring.buffer(0.5, join_style="round").buffer(-0.5, join_style="round")
    return c_ring, unary_union([hole, cut])


def _to_cross_section(geom: BaseGeometry) -> m3d.CrossSection:
    rings = []
    for poly in as_polygons(geom):
        poly = orient(poly, sign=1.0)  # esterno antiorario, buchi orari
        rings.append(np.asarray(poly.exterior.coords[:-1], dtype=float))
        for hole in poly.interiors:
            rings.append(np.asarray(hole.coords[:-1], dtype=float))
    return m3d.CrossSection(rings, m3d.FillRule.Positive)


def build_tag(p: TagParams) -> TagModel:
    warnings: list[str] = []
    name = p.name.strip()
    if not name:
        raise ValueError("il nome è vuoto")

    text = text_outline(name, p.font, p.cap_height)
    if text.is_empty:
        raise ValueError("il font non ha caratteri per questo nome")
    # elimina briciole troppo piccole per essere stampate
    text = unary_union([g for g in as_polygons(text) if g.area > 0.05])

    base = text.buffer(p.border, join_style="round", quad_segs=12)
    n_pieces = len(as_polygons(base))
    base = _connect(base, p.bridge_width)
    if n_pieces > 1:
        warnings.append(f"la base era in {n_pieces} pezzi: aggiunti ponticelli")

    if p.mount == "fessura":
        tab, slot = _slot_tab(p, text, base)
        base = unary_union([base, tab]).difference(slot)
        if not text.difference(slot).equals(text):
            # la fessura non deve tagliare le lettere
            text = text.difference(slot.buffer(0.4))
            warnings.append("la fessura tocca la scritta: aumenta l'altezza o il bordo")
    elif p.mount == "gancio":
        base, w = _side_hook(p, text, base)
        warnings += w
    elif p.mount == "anello":
        ring, cut = _ring(p, base)
        base = unary_union([base, ring]).difference(cut)
        # se la prima lettera non arriva all'anello (es. la Z), un ponticello li unisce
        base = _connect(base, p.ring_width)

    base = base.buffer(0)
    # la scritta deve stare sulla base
    text = text.intersection(base).buffer(0)

    base3d = _to_cross_section(base).extrude(p.base_thickness)
    text3d = _to_cross_section(text).extrude(p.text_thickness).translate((0, 0, p.base_thickness))

    # centra sul piatto: angolo in basso a sinistra in (0, 0)
    minx, miny, _, _ = base.bounds
    base3d = base3d.translate((-minx, -miny, 0))
    text3d = text3d.translate((-minx, -miny, 0))
    base = affinity.translate(base, -minx, -miny)
    text = affinity.translate(text, -minx, -miny)

    return TagModel(p, text, base, base3d, text3d, warnings)


def mesh_arrays(man: m3d.Manifold) -> tuple[np.ndarray, np.ndarray]:
    mesh = man.to_mesh()
    verts = np.asarray(mesh.vert_properties, dtype=float)[:, :3]
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    return verts, tris


# densità in g/cm³ dei filamenti comuni
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04}


def filament_grams(model: TagModel, material: str = "PLA", infill_factor: float = 1.0) -> float:
    return model.volume_mm3() / 1000.0 * DENSITY[material] * infill_factor
