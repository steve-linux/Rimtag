# SPDX-License-Identifier: GPL-3.0-or-later
"""Sostituto di `manifold3d` per la versione web (Pyodide).

Nel browser il pacchetto Python manifold3d non c'è: si usa la versione
WebAssembly ufficiale di Manifold (npm `manifold-3d`), caricata dal worker
in `globalThis.RT_MANIFOLD`. Qui c'è solo quello che usa rimtag/tag.py.
"""

from __future__ import annotations

import js
import numpy as np
from pyodide.ffi import to_js

_M = js.globalThis.RT_MANIFOLD


class FillRule:
    EvenOdd = "EvenOdd"
    NonZero = "NonZero"
    Positive = "Positive"
    Negative = "Negative"


class _Handle:
    """Oggetto JS di Manifold, liberato quando Python non lo usa più."""

    __slots__ = ("_js",)

    def __init__(self, obj):
        self._js = obj

    def __del__(self):
        try:
            self._js.delete()
        except Exception:
            pass


class Mesh:
    def __init__(self, vert_properties: np.ndarray, tri_verts: np.ndarray):
        self.vert_properties = vert_properties
        self.tri_verts = tri_verts


class Manifold(_Handle):
    __slots__ = ()

    def __init__(self, obj=None):
        # Manifold() senza argomenti è il solido vuoto (scritta incisa o lettere
        # piatte); in JavaScript `new Manifold()` vuole una maglia, quindi si
        # compone una lista vuota
        super().__init__(obj if obj is not None else _M.Manifold.compose(to_js([])))

    def translate(self, v) -> "Manifold":
        x, y, z = (float(c) for c in v)
        return Manifold(self._js.translate(x, y, z))

    def __add__(self, other: "Manifold") -> "Manifold":
        return Manifold(self._js.add(other._js))

    def __sub__(self, other: "Manifold") -> "Manifold":
        return Manifold(self._js.subtract(other._js))

    def is_empty(self) -> bool:
        return bool(self._js.isEmpty())

    def volume(self) -> float:
        return float(self._js.volume())

    def to_mesh(self) -> Mesh:
        mesh = self._js.getMesh()
        num_prop = int(mesh.numProp)
        verts = np.asarray(mesh.vertProperties.to_py(), dtype=float).reshape(-1, num_prop)
        tris = np.asarray(mesh.triVerts.to_py(), dtype=np.int64).reshape(-1, 3)
        return Mesh(verts, tris)


class CrossSection(_Handle):
    __slots__ = ()

    def __init__(self, contours, fill_rule: str = FillRule.Positive):
        rings = [np.asarray(c, dtype=float).tolist() for c in contours]
        super().__init__(_M.CrossSection.new(to_js(rings), fill_rule))

    def extrude(self, height: float) -> Manifold:
        return Manifold(self._js.extrude(float(height)))
