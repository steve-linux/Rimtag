# SPDX-License-Identifier: GPL-3.0-or-later
"""Trasforma un'immagine (SVG, PNG, JPG…) nel contorno 2D di un logo.

L'immagine viene rasterizzata e ridotta a una griglia di al massimo
TRACE_PX punti per lato; i pixel «pieni» diventano poligoni (a strisce per
riga, poi uniti e semplificati). Così servono solo Qt (già usato per la
finestra) e shapely, senza librerie di vettorizzazione in più.

Quali pixel sono pieni:
- se l'immagine ha una trasparenza vera, quelli non trasparenti;
- altrimenti quelli più scuri della soglia (calcolata da sola col metodo di
  Otsu, o data a mano); `invert` scambia logo e sfondo.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

TRACE_PX = 600  # risoluzione del contorno: pixel sul lato più lungo
LOGO_FORMATS = "Immagini (*.svg *.png *.jpg *.jpeg *.bmp *.gif *.webp)"


def _load_rgba(path: str) -> np.ndarray:
    """Immagine come array (altezza, larghezza, 4) RGBA a 8 bit."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    if path.lower().endswith(".svg"):
        from PySide6.QtSvg import QSvgRenderer

        r = QSvgRenderer(path)
        if not r.isValid():
            raise ValueError("SVG non leggibile")
        size = r.defaultSize()
        w, h = max(size.width(), 1), max(size.height(), 1)
        k = TRACE_PX * 2 / max(w, h)
        img = QImage(max(int(w * k), 1), max(int(h * k), 1), QImage.Format_RGBA8888)
        img.fill(Qt.transparent)
        painter = QPainter(img)
        r.render(painter)
        painter.end()
    else:
        img = QImage(path)
        if img.isNull():
            raise ValueError("immagine non leggibile")
    img = img.convertToFormat(QImage.Format_RGBA8888)
    if max(img.width(), img.height()) > TRACE_PX:
        img = img.scaled(TRACE_PX, TRACE_PX, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    ptr = img.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8, count=img.bytesPerLine() * h).reshape(h, img.bytesPerLine())
    return arr[:, : w * 4].reshape(h, w, 4).copy()


def _otsu(values: np.ndarray) -> float:
    """Soglia che separa meglio due gruppi di grigi (metodo di Otsu)."""
    hist = np.bincount(values.astype(np.uint8).ravel(), minlength=256).astype(float)
    total = hist.sum()
    if total == 0:
        return 128.0
    levels = np.arange(256)
    w0 = np.cumsum(hist)
    m0 = np.cumsum(hist * levels)
    w1 = total - w0
    mean_all = m0[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mean_all * w0 / total - m0) ** 2 / (w0 * w1 / total)
    between[~np.isfinite(between)] = 0
    return float(np.argmax(between)) + 0.5


def logo_mask(rgba: np.ndarray, threshold: float = 0.0, invert: bool = False) -> np.ndarray:
    """Matrice booleana dei pixel che fanno parte del logo."""
    alpha = rgba[..., 3].astype(float)
    opaque = alpha > 127
    gray = (0.299 * rgba[..., 0] + 0.587 * rgba[..., 1] + 0.114 * rgba[..., 2]).astype(float)
    transparent_share = 1 - opaque.mean()
    if threshold <= 0 and transparent_share > 0.05:
        # PNG/SVG con lo sfondo trasparente: il logo è ciò che si vede
        mask = opaque
    else:
        t = threshold if threshold > 0 else _otsu(gray[opaque]) if opaque.any() else 128.0
        mask = opaque & (gray < t)
    return ~mask & opaque if invert else mask


def mask_outline(mask: np.ndarray) -> BaseGeometry:
    """Poligoni dei pixel pieni, in pixel, con l'asse y verso l'alto."""
    h, _ = mask.shape
    rows = []
    for y in range(h):
        line = np.concatenate([[False], mask[y], [False]])
        edges = np.flatnonzero(line[1:] != line[:-1])
        if len(edges):
            top = h - y
            rows.append(unary_union([box(a, top - 1, b, top) for a, b in zip(edges[::2], edges[1::2])]))
    if not rows:
        return Polygon()
    shape = unary_union(rows)
    # toglie la scalettatura dei pixel e i puntini isolati
    shape = shape.buffer(0.5, join_style="round").buffer(-0.5, join_style="round").simplify(0.6)
    parts = [g for g in getattr(shape, "geoms", [shape]) if isinstance(g, Polygon) and g.area > 4]
    return unary_union(parts) if parts else Polygon()


@lru_cache(maxsize=16)
def _traced(path: str, mtime: float, threshold: float, invert: bool) -> BaseGeometry:
    return mask_outline(logo_mask(_load_rgba(path), threshold, invert))


def logo_outline(path: str, width_mm: float, threshold: float = 0.0, invert: bool = False) -> BaseGeometry:
    """Contorno del logo in mm, largo `width_mm` (il lato più lungo), con l'angolo
    in basso a sinistra in (0, 0)."""
    p = Path(path)
    if not p.is_file():
        raise ValueError("scegli l'immagine del logo")
    shape = _traced(str(p), p.stat().st_mtime, float(threshold), bool(invert))
    if shape.is_empty:
        raise ValueError("nel logo non c'è niente da stampare: prova a invertire o a cambiare la soglia")
    x0, y0, x1, y1 = shape.bounds
    k = width_mm / max(x1 - x0, y1 - y0)
    shape = affinity.translate(shape, -x0, -y0)
    shape = affinity.scale(shape, k, k, origin=(0, 0))
    # ammorbidisce la scalettatura dei pixel (un decimo di mm, invisibile sui dettagli)
    r = 0.12
    shape = shape.buffer(-r, join_style="round").buffer(2 * r, join_style="round").buffer(-r, join_style="round")
    shape = shape.simplify(0.03)
    if isinstance(shape, (MultiPolygon, Polygon)):
        return shape.buffer(0)
    return shape
