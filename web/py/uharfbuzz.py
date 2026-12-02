# SPDX-License-Identifier: GPL-3.0-or-later
"""Sostituto di `uharfbuzz` per la versione web (Pyodide).

Usa harfbuzzjs (HarfBuzz in WebAssembly), caricato dal worker in
`globalThis.RT_HB`. Qui c'è solo quello che usa rimtag/text2d.py.
"""

from __future__ import annotations

from dataclasses import dataclass

import js
from pyodide.ffi import to_js

_HB = js.globalThis.RT_HB


class Blob:
    def __init__(self, data: bytes):
        self._js = _HB.Blob.new(to_js(data))

    @classmethod
    def from_file_path(cls, path: str) -> "Blob":
        with open(path, "rb") as f:
            return cls(f.read())


class Face:
    def __init__(self, blob: Blob, index: int = 0):
        self._js = _HB.Face.new(blob._js, index)


class Font:
    def __init__(self, face: Face):
        self._js = _HB.Font.new(face._js)

    def set_variations(self, variations: dict[str, float]) -> None:
        self._js.setVariations(to_js([_HB.Variation.new(tag, float(v)) for tag, v in variations.items()]))


@dataclass
class GlyphInfo:
    codepoint: int
    cluster: int


@dataclass
class GlyphPosition:
    x_advance: int
    y_advance: int
    x_offset: int
    y_offset: int


class Buffer:
    def __init__(self):
        self._js = _HB.Buffer.new()
        self.glyph_infos: list[GlyphInfo] = []
        self.glyph_positions: list[GlyphPosition] = []

    def add_str(self, text: str) -> None:
        self._js.addText(text)

    def guess_segment_properties(self) -> None:
        self._js.guessSegmentProperties()


def shape(font: Font, buf: Buffer, features: dict[str, bool] | None = None) -> None:
    feats = [_HB.Feature.new(tag, 1 if on else 0) for tag, on in (features or {}).items()]
    _HB.shape(font._js, buf._js, to_js(feats))
    buf.glyph_infos = [GlyphInfo(int(g.codepoint), int(g.cluster)) for g in buf._js.getGlyphInfos()]
    buf.glyph_positions = [GlyphPosition(int(p.xAdvance), int(p.yAdvance), int(p.xOffset), int(p.yOffset))
                           for p in buf._js.getGlyphPositions()]
