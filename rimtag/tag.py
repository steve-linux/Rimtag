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

from dataclasses import dataclass, field, replace

import manifold3d as m3d
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from .text2d import FONTS, as_polygons, text_outline

MOUNTS = ("fessura", "gancio", "anello", "portachiavi", "nessuno")
KEY_SIDES = ("sinistra", "destra", "sopra", "sotto")
# forma della base: il contorno del nome o una sagoma con il nome in verticale
SHAPES = ("nome", "targhetta", "albero", "bastoncino")
# forme in cui il nome sta in orizzontale e si può scegliere l'attacco
NAME_SHAPES = ("nome", "targhetta")
DESCENDER_MODES = ("auto", "accorcia", "taglia", "abbassa")


@dataclass
class TagParams:
    name: str = "Stefano"
    font: str = "Pacifico"
    cap_height: float = 12.0  # mm, altezza delle maiuscole
    text_thickness: float = 1.0  # mm, rilievo della scritta sopra la base
    base_thickness: float = 2.0  # mm
    uppercase: bool = False  # scrive il nome tutto in maiuscolo
    flat: bool = False  # lettere piatte: niente rilievo né bordo, un solo pezzo
    bold: float = 0.0  # mm aggiunti allo spessore dei tratti (font sottili)
    border: float = 1.6  # mm, quanto la base sporge attorno alle lettere
    bridge_width: float = 2.0  # mm, ponticelli tra pezzi staccati
    shape: str = "nome"
    shape_height: float = 75.0  # mm, altezza di albero e bastoncino
    mount: str = "fessura"
    # fessura
    glass_thickness: float = 2.5  # mm, spessore del bordo del bicchiere
    slot_clearance: float = 0.3  # mm in più per farla entrare
    slot_depth: float = 9.0  # mm
    slot_wall: float = 3.0  # mm
    # gancio laterale
    hook_bar: float = 3.0  # mm, spessore della barra e del ritorno
    hook_length: float = 0.0  # mm, lunghezza del ritorno (0 = automatica)
    descender: str = "auto"  # lettere sotto la riga: auto, accorcia, taglia, abbassa
    # anello
    stem_diameter: float = 7.0  # mm, stelo del calice
    ring_width: float = 2.6  # mm
    ring_opening: float = 0.75  # apertura come frazione del diametro
    # portachiavi
    key_hole: float = 4.5  # mm, diametro del foro per l'anello
    key_wall: float = 2.5  # mm, materiale attorno al foro
    key_side: str = "sinistra"  # lato su cui sta il foro
    key_pos: float = 50.0  # % lungo il lato (0 = basso/sinistra, 100 = alto/destra)
    base_color: str = "#1f2a44"
    text_color: str = "#f5f5f0"

    def __post_init__(self):
        if self.font not in FONTS:
            raise ValueError(f"font sconosciuto: {self.font}")
        if self.shape not in SHAPES:
            raise ValueError(f"forma sconosciuta: {self.shape}")
        if self.descender not in DESCENDER_MODES:
            raise ValueError(f"modo sconosciuto per le lettere sotto la riga: {self.descender}")
        if self.key_side not in KEY_SIDES:
            raise ValueError(f"lato del foro sconosciuto: {self.key_side}")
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
        return self.base if self.text.is_empty() else self.base + self.text

    def volume_mm3(self) -> float:
        return self.combined().volume()


THIN_STROKE = 0.8  # mm: tratti più sottili si stampano male


def _name_outline(p: TagParams, cap_height: float) -> BaseGeometry:
    """Contorno del nome, con i tratti ingrossati se richiesto."""
    name = p.name.strip()
    if p.uppercase:
        name = name.upper()
    t = text_outline(name, p.font, cap_height)
    if p.bold > 0:
        t = t.buffer(p.bold / 2, join_style="round", quad_segs=8)
    return t


def _thin_warning(text: BaseGeometry) -> list[str]:
    """Avvisa se una parte importante della scritta ha tratti troppo sottili."""
    if text.is_empty:
        return []
    r = THIN_STROKE / 2
    lost = 1 - text.buffer(-r).buffer(r).area / text.area
    if lost > 0.15:
        return [f"tratti sottili ({lost:.0%} sotto {THIN_STROKE:.1f} mm): "
                "usa «Ingrossa lettere» o aumenta l'altezza"]
    return []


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


MIN_HOOK_LEG = 12.0  # mm: un ritorno più corto non tiene sul bicchiere


def _side_hook(p: TagParams, text: BaseGeometry, base: BaseGeometry) -> tuple[BaseGeometry, BaseGeometry, list[str]]:
    """Barra sotto il nome + curva a U a destra + ritorno verso sinistra.

    Le lettere che scendono sotto la riga (f, g, j, p, q, y…) finirebbero
    nello spazio per il vetro. `p.descender` sceglie cosa fare:
    - "accorcia": il ritorno si ferma prima dell'ultima lettera che scende;
    - "taglia": la coda delle lettere si ferma sul bordo inferiore della barra;
    - "abbassa": tutto il gancio scende sotto le lettere;
    - "auto": accorcia se il ritorno resta lungo almeno MIN_HOOK_LEG, se no taglia.
    """
    warnings = []
    gap = p.glass_thickness + p.slot_clearance
    bh = p.hook_bar
    r = gap / 2 + bh / 2  # raggio della linea mediana della curva
    minx, _, _, _ = base.bounds
    _, _, tmaxx, _ = text.bounds
    x_end = tmaxx + 1.0
    length = p.hook_length or max(MIN_HOOK_LEG, 0.55 * (x_end - minx))
    length = min(length, x_end - minx)

    def path(bar_top, length):
        y_bar = bar_top - bh / 2
        y_leg = y_bar - 2 * r
        arc = [(x_end + r * np.sin(a), y_bar - r + r * np.cos(a)) for a in np.linspace(0, np.pi, 24)]
        line = LineString([(minx + bh / 2, y_bar), (x_end, y_bar), *arc[1:-1], (x_end, y_leg), (x_end - length, y_leg)])
        hook = line.buffer(bh / 2, cap_style="round", join_style="round", quad_segs=12)
        channel = box(x_end - length - bh, y_leg + bh / 2, x_end, y_bar - bh / 2)
        return hook, channel

    bar_top = 0.6  # la barra sta sulla linea di base, un po' sotto le lettere
    bar_bottom = bar_top - bh
    # parti di lettere sotto la barra
    deep = text.intersection(box(minx - 10, -1e3, x_end + 2 * r + bh, bar_bottom))

    def over_leg(length):
        zone = box(x_end - length - bh / 2 - 0.8, -1e3, x_end + 2 * r + bh, bar_bottom)
        return not deep.buffer(p.border).intersection(zone).is_empty

    mode = p.descender
    if not deep.is_empty and over_leg(length):
        # lunghezza massima del ritorno che passa a destra delle lettere che scendono
        right = max(g.buffer(p.border).bounds[2] for g in as_polygons(deep))
        short = x_end - right - bh / 2 - 0.8
        if mode == "auto":
            mode = "accorcia" if short >= MIN_HOOK_LEG else "taglia"
        if mode == "accorcia":
            if short < 4:
                mode = "taglia"
                warnings.append("la lettera che scende è in fondo al nome: coda tagliata")
            else:
                length = short
                warnings.append(f"ritorno accorciato a {short:.0f} mm per le lettere sotto la riga"
                                + (" (corto: potrebbe non tenere)" if short < MIN_HOOK_LEG else ""))
        if mode == "taglia":
            cut = box(x_end - length - bh / 2 - 1.0, -1e3, x_end + 2 * r + bh, bar_bottom)
            text = text.difference(cut)
            base = base.difference(cut)
            warnings.append("code delle lettere tagliate sulla barra")
        elif mode == "abbassa":
            bar_top = deep.bounds[1] - p.border
            warnings.append("lettere che scendono sotto la riga: gancio abbassato")
    hook, channel = path(bar_top, length)
    shape = unary_union([base, hook]).difference(channel)
    return _connect(shape, p.bridge_width), text, warnings


def _keyring(p: TagParams, base: BaseGeometry) -> tuple[BaseGeometry, BaseGeometry, BaseGeometry]:
    """Orecchietta con foro per l'anello del portachiavi.

    Il centro sta sul lato scelto, al punto `key_pos` % di quel lato, appena
    fuori dal contorno della targhetta (che segue, se lì le lettere sono più
    basse o più alte). Restituisce orecchietta, foro e collegamento alla base.
    """
    r_hole = p.key_hole / 2
    r_out = r_hole + p.key_wall
    minx, miny, maxx, maxy = base.bounds
    t = min(max(p.key_pos, 0.0), 100.0) / 100.0
    # il foro resta a 0,6 × parete dal bordo della targhetta: l'orecchietta
    # entra nella base per il resto e ci resta attaccata
    overlap = r_out - (r_hole + p.key_wall * 0.6)

    if p.key_side in ("sinistra", "destra"):
        y = miny + r_out + t * max(maxy - miny - 2 * r_out, 0)
        hit = base.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
        if hit.is_empty:  # in quel punto non c'è niente: usa il riquadro
            edge = minx if p.key_side == "sinistra" else maxx
        else:
            edge = hit.bounds[0] if p.key_side == "sinistra" else hit.bounds[2]
        sign = -1 if p.key_side == "sinistra" else 1
        c = Point(edge + sign * (r_out - overlap), y)
    else:
        x = minx + r_out + t * max(maxx - minx - 2 * r_out, 0)
        hit = base.intersection(LineString([(x, miny - 1), (x, maxy + 1)]))
        if hit.is_empty:
            edge = maxy if p.key_side == "sopra" else miny
        else:
            edge = hit.bounds[3] if p.key_side == "sopra" else hit.bounds[1]
        sign = 1 if p.key_side == "sopra" else -1
        c = Point(x, edge + sign * (r_out - overlap))
    lug = c.buffer(r_out, quad_segs=24)
    hole = c.buffer(r_hole, quad_segs=24)
    return lug, hole, c


def _plate(p: TagParams, text: BaseGeometry) -> tuple[BaseGeometry, BaseGeometry | None]:
    """Targhetta rettangolare con angoli arrotondati attorno al nome.

    Col portachiavi a sinistra o a destra la targhetta si allunga da quel lato
    e il foro sta dentro l'estremità (come i portachiavi classici); sopra o
    sotto si usa l'orecchietta normale. Restituisce targhetta e foro (o None).
    """
    margin = p.border + 1.5
    tx0, ty0, tx1, ty1 = text.bounds
    x0, y0, x1, y1 = tx0 - margin, ty0 - margin, tx1 + margin, ty1 + margin
    hole = None
    if p.mount == "portachiavi" and p.key_side in ("sinistra", "destra"):
        r_hole = p.key_hole / 2
        ext = p.key_hole + p.key_wall * 1.5
        # la targhetta deve essere alta almeno quanto foro + pareti
        need = p.key_hole + 2 * p.key_wall
        if y1 - y0 < need:
            grow = (need - (y1 - y0)) / 2
            y0, y1 = y0 - grow, y1 + grow
        if p.key_side == "sinistra":
            x0 -= ext
            cx = x0 + p.key_wall + r_hole
        else:
            x1 += ext
            cx = x1 - p.key_wall - r_hole
        lo, hi = y0 + p.key_wall + r_hole, y1 - p.key_wall - r_hole
        cy = lo + min(max(p.key_pos, 0.0), 100.0) / 100.0 * max(hi - lo, 0)
        hole = Point(cx, cy).buffer(r_hole, quad_segs=24)
    r = min(3.0, (y1 - y0) / 3)
    plate = box(x0, y0, x1, y1).buffer(-r, join_style="round").buffer(r, join_style="round", quad_segs=12)
    return plate, hole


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


def _smooth(geom: BaseGeometry, r: float) -> BaseGeometry:
    """Arrotonda gli spigoli vivi, sia sporgenti sia rientranti."""
    g = geom.buffer(-r, join_style="round").buffer(r, join_style="round")
    return g.buffer(r * 0.6, join_style="round").buffer(-r * 0.6, join_style="round")


def _slot(x: float, y0: float, depth: float, gap: float) -> BaseGeometry:
    """Fessura verticale che parte dal bordo in basso (y0) e sale di `depth`."""
    return unary_union([
        box(x - gap / 2, y0 - 5, x + gap / 2, y0 + depth - gap / 2),
        Point(x, y0 + depth - gap / 2).buffer(gap / 2),
    ])


def _tree(p: TagParams) -> tuple[BaseGeometry, BaseGeometry, BaseGeometry]:
    """Albero a tre piani con tronco; fessura sotto il piano più basso."""
    k = p.shape_height / 75.0

    def tier(y_base, half, y_top):
        return Polygon([(-half * k, y_base * k), (half * k, y_base * k), (0, y_top * k)])

    trunk = box(-6.5 * k, 0, 6.5 * k, 14 * k)
    shape = unary_union([tier(13, 33, 47), tier(30, 25, 62), tier(46, 17, 75), trunk])
    shape = _smooth(shape, 1.6 * k)
    gap = p.glass_thickness + p.slot_clearance
    slot = _slot(-12.5 * k, 13 * k, p.slot_depth, gap)
    # zona per il nome: colonna centrale, tra il tronco e la punta
    area = box(-9 * k, 17 * k, 13 * k, 64 * k).intersection(shape.buffer(-2.5 * k))
    return shape, slot, area


def _candy_cane(p: TagParams) -> tuple[BaseGeometry, BaseGeometry, BaseGeometry]:
    """Bastoncino a uncino aperto a sinistra; fessura nella gamba corta."""
    h = p.shape_height
    w = 0.23 * h  # spessore del bastoncino
    r = 0.165 * h  # raggio della curva (linea mediana)
    top = h - w / 2 - r
    arc = [(-r + r * np.cos(a), top + r * np.sin(a)) for a in np.linspace(0, np.pi, 40)]
    leg_end = top - 0.26 * h
    line = LineString([(0, w / 2), *arc, (-2 * r, leg_end)])
    shape = line.buffer(w / 2, cap_style="round", join_style="round", quad_segs=16)
    gap = p.glass_thickness + p.slot_clearance
    slot = _slot(-2 * r, leg_end - w / 2, p.slot_depth, gap)
    area = box(-w / 2, w * 0.45, w / 2, top - 0.02 * h).intersection(shape.buffer(-1.6))
    return shape, slot, area


def _stripes(shape: BaseGeometry, width: float, spacing: float) -> BaseGeometry:
    """Strisce diagonali a 45° dentro la forma."""
    minx, miny, maxx, maxy = shape.bounds
    span = (maxx - minx) + (maxy - miny)
    bands = []
    c = minx + miny - span
    while c < maxx + maxy + span:
        # banda tra le rette x - y = c e x - y = c + width (inclinate di 45°)
        bands.append(Polygon([
            (minx - span, minx - span - c), (maxx + span, maxx + span - c),
            (maxx + span, maxx + span - c - width), (minx - span, minx - span - c - width),
        ]))
        c += spacing
    return unary_union(bands).intersection(shape)


def _fit_vertical_text(p: TagParams, area: BaseGeometry, warnings: list[str]) -> BaseGeometry:
    """Nome ruotato di 90° (si legge dal basso in alto), il più grande possibile dentro `area`."""
    ax0, ay0, ax1, ay1 = area.bounds
    cx, cy = area.centroid.x, area.centroid.y
    cap = (ax1 - ax0) * 0.62
    for _ in range(40):
        t = _name_outline(p, cap)
        t = affinity.rotate(t, 90, origin=(0, 0))
        tx0, ty0, tx1, ty1 = t.bounds
        t = affinity.translate(t, cx - (tx0 + tx1) / 2, cy - (ty0 + ty1) / 2)
        if area.contains(t):
            if cap < 5:
                warnings.append("nome lungo: lettere piccole, meglio una forma più alta")
            return t
        cap *= 0.93
    raise ValueError("il nome non entra nella forma: aumenta l'altezza")


def _build_shape(p: TagParams) -> TagModel:
    warnings: list[str] = []
    if p.shape == "albero":
        shape, slot, area = _tree(p)
    else:
        shape, slot, area = _candy_cane(p)
    text = _fit_vertical_text(p, area.difference(slot.buffer(1.2)), warnings)
    text = unary_union([g for g in as_polygons(text) if g.area > 0.05])
    warnings += _thin_warning(text)
    base = shape.difference(slot).buffer(0)
    top = text
    if p.shape == "bastoncino":
        w = 0.23 * p.shape_height
        stripes = _stripes(base.buffer(-0.01), w * 0.28, w * 0.6)
        stripes = stripes.difference(text.buffer(1.4, join_style="round")).difference(slot.buffer(0.8))
        stripes = unary_union([g for g in as_polygons(stripes) if g.area > 0.3])
        top = unary_union([text, stripes])
    return _finish(p, top, base, warnings)


def _finish(p: TagParams, text: BaseGeometry, base: BaseGeometry, warnings: list[str]) -> TagModel:
    base = base.buffer(0)
    # la scritta deve stare sulla base
    text = text.intersection(base).buffer(0)

    base3d = _to_cross_section(base).extrude(p.base_thickness)
    if p.text_thickness > 0 and not text.is_empty:
        text3d = _to_cross_section(text).extrude(p.text_thickness).translate((0, 0, p.base_thickness))
    else:
        # senza rilievo la scritta non è un pezzo a sé: tutto è un solo solido
        text3d = m3d.Manifold()

    # centra sul piatto: angolo in basso a sinistra in (0, 0)
    minx, miny, _, _ = base.bounds
    base3d = base3d.translate((-minx, -miny, 0))
    text3d = text3d.translate((-minx, -miny, 0))
    base = affinity.translate(base, -minx, -miny)
    text = affinity.translate(text, -minx, -miny)

    return TagModel(p, text, base, base3d, text3d, warnings)


def build_tag(p: TagParams) -> TagModel:
    warnings: list[str] = []
    name = p.name.strip()
    if not name:
        raise ValueError("il nome è vuoto")
    if p.shape not in NAME_SHAPES:
        if p.text_thickness <= 0:
            warnings_shape = ["senza rilievo il nome dentro la forma non si vede"]
            m = _build_shape(p)
            m.warnings += warnings_shape
            return m
        return _build_shape(p)
    if p.shape == "targhetta" and (p.flat or p.text_thickness <= 0):
        p = replace(p, flat=False)
        warnings.append("sulla targhetta il nome si vede solo in rilievo: metti un rilievo sopra 0")
    if p.flat:
        # le lettere stesse sono il pezzo: niente contorno attorno, niente rilievo
        p = replace(p, border=0.0, text_thickness=0.0)
    elif p.text_thickness <= 0 and p.border > 0:
        warnings.append("rilievo 0 con il bordo: le lettere non si vedono, metti il bordo a 0 "
                        "o usa «Lettere piatte»")

    text = _name_outline(p, p.cap_height)
    if text.is_empty:
        raise ValueError("il font non ha caratteri per questo nome")
    # elimina briciole troppo piccole per essere stampate
    text = unary_union([g for g in as_polygons(text) if g.area > 0.05])
    warnings += _thin_warning(text)

    key_done = False
    if p.shape == "targhetta":
        base, hole = _plate(p, text)
        n_pieces = 1
        if hole is not None:  # foro già dentro la targhetta
            base = base.difference(hole)
            key_done = True
    else:
        base = text.buffer(p.border, join_style="round", quad_segs=12)
        n_pieces = len(as_polygons(base))
    # col gancio laterale le lettere le tiene insieme la barra: i ponticelli
    # servono solo dopo, se resta qualcosa di staccato (lo fa _side_hook)
    if p.mount != "gancio":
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
        base, text, w = _side_hook(p, text, base)
        warnings += w
    elif p.mount == "portachiavi" and not key_done:
        lug, hole, _ = _keyring(p, base)
        base = _connect(unary_union([base, lug]), p.key_wall * 2)
        # raccorda solo l'attacco dell'orecchietta: arrotondare tutto il pezzo
        # consumerebbe i tratti sottili (con le lettere piatte li spezzerebbe)
        near = lug.buffer(p.key_wall * 1.5)
        joint = base.buffer(0.8, join_style="round").buffer(-0.8, join_style="round").intersection(near)
        base = unary_union([base, joint]).difference(hole)
        if not text.difference(hole.buffer(0.4)).equals(text):
            # il foro non deve mangiare le lettere: le scosta
            text = text.difference(hole.buffer(0.4))
            warnings.append("il foro tocca la scritta: spostalo o allontanalo dal nome")
    elif p.mount == "anello":
        ring, cut = _ring(p, base)
        base = unary_union([base, ring]).difference(cut)
        # se la prima lettera non arriva all'anello (es. la Z), un ponticello li unisce
        base = _connect(base, p.ring_width)

    return _finish(p, text, base, warnings)


def mesh_arrays(man: m3d.Manifold) -> tuple[np.ndarray, np.ndarray]:
    if man.is_empty():
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    mesh = man.to_mesh()
    verts = np.asarray(mesh.vert_properties, dtype=float)[:, :3]
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    return verts, tris


# densità in g/cm³ dei filamenti comuni
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04}


def filament_grams(model: TagModel, material: str = "PLA", infill_factor: float = 1.0) -> float:
    return model.volume_mm3() / 1000.0 * DENSITY[material] * infill_factor
