# SPDX-License-Identifier: GPL-3.0-or-later
"""Esportazione in STL (un colore) e 3MF (base e scritta come parti separate)."""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from .tag import TagModel, mesh_arrays


def write_stl(model: TagModel, path: str | Path) -> None:
    """STL binario con base e scritta fuse in un solo solido."""
    verts, tris = mesh_arrays(model.combined())
    _write_stl_arrays(verts, tris, path, model.params.name)


def _write_stl_arrays(verts: np.ndarray, tris: np.ndarray, path: str | Path, title: str) -> None:
    tri_pts = verts[tris]
    normals = np.cross(tri_pts[:, 1] - tri_pts[:, 0], tri_pts[:, 2] - tri_pts[:, 0])
    lens = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, lens, out=np.zeros_like(normals), where=lens > 0)
    with open(path, "wb") as f:
        header = b"RimTag " + title.encode("utf-8", "replace")[:60]
        f.write(header.ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"] = normals
        rec["v"] = tri_pts
        f.write(rec.tobytes())


def _mesh_xml(verts: np.ndarray, tris: np.ndarray, pindex: int) -> str:
    vs = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in verts)
    ts = "".join(
        f'<triangle v1="{a}" v2="{b}" v3="{c}" pid="1" p1="{pindex}"/>' for a, b, c in tris
    )
    return f"<mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh>"


def _color(hex_color: str) -> str:
    c = hex_color.strip().lstrip("#").upper()
    if len(c) == 6:
        c += "FF"
    return "#" + c


CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>
"""
RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
"""


def _write_3mf_items(items: list[tuple[TagModel, float, float]], path: str | Path, title: str) -> None:
    """3MF con un oggetto per targhetta (base e scritta come parti), spostato in (dx, dy)."""
    p0 = items[0][0].params
    objects = []
    build = []
    next_id = 2
    for model, dx, dy in items:
        name = escape(model.params.name)
        bv, bt = mesh_arrays(model.base)
        tv, tt = mesh_arrays(model.text)
        base_id = next_id
        objects.append(f'<object id="{base_id}" name="{name} - base" type="model" pid="1" pindex="0">'
                       f"{_mesh_xml(bv, bt, 0)}</object>")
        comps = [f'<component objectid="{base_id}"/>']
        next_id += 1
        if len(tt):
            objects.append(f'<object id="{next_id}" name="{name} - scritta" type="model" pid="1" pindex="1">'
                           f"{_mesh_xml(tv, tt, 1)}</object>")
            comps.append(f'<component objectid="{next_id}"/>')
            next_id += 1
        objects.append(f'<object id="{next_id}" name="{name}" type="model"><components>{"".join(comps)}</components></object>')
        build.append(f'<item objectid="{next_id}" transform="1 0 0 0 1 0 0 0 1 {dx:.4f} {dy:.4f} 0"/>')
        next_id += 1
    model_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="it-IT" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
<metadata name="Title">{escape(title)}</metadata>
<metadata name="Application">RimTag</metadata>
<resources>
<basematerials id="1">
<base name="Base" displaycolor="{_color(p0.base_color)}"/>
<base name="Scritta" displaycolor="{_color(p0.text_color)}"/>
</basematerials>
{"".join(objects)}
</resources>
<build>{"".join(build)}</build>
</model>
"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("3D/3dmodel.model", model_xml)


def write_3mf(model: TagModel, path: str | Path) -> None:
    """3MF con un oggetto composto da due parti (base e scritta), ciascuna col suo colore.

    Gli slicer (PrusaSlicer, Orca, Bambu Studio) lo aprono come un solo oggetto
    in più parti: a ogni parte si assegna un filamento diverso. Senza rilievo
    c'è solo la base.
    """
    _write_3mf_items([(model, 0.0, 0.0)], path, model.params.name)


def arrange(models: list[TagModel], plate_w: float, plate_d: float, gap: float = 5.0
            ) -> list[list[tuple[TagModel, float, float]]]:
    """Dispone le targhette su uno o più piatti (a file, dalla più alta).

    Restituisce, per ogni piatto, la lista di (targhetta, dx, dy). Una
    targhetta più grande del piatto finisce da sola su un piatto suo.
    """
    def size(m):
        x0, y0, x1, y1 = m.base2d.bounds
        return x1 - x0, y1 - y0

    order = sorted(models, key=lambda m: -size(m)[1])
    plates: list[list[tuple[TagModel, float, float]]] = []
    cur: list[tuple[TagModel, float, float]] = []
    x = y = gap
    row_h = 0.0
    for m in order:
        w, h = size(m)
        if cur and x + w + gap > plate_w:  # nuova fila
            x, y = gap, y + row_h + gap
            row_h = 0.0
        if cur and y + h + gap > plate_d:  # nuovo piatto
            plates.append(cur)
            cur, x, y, row_h = [], gap, gap, 0.0
        cur.append((m, x, y))
        x += w + gap
        row_h = max(row_h, h)
    if cur:
        plates.append(cur)
    return plates


def write_plate_3mf(items: list[tuple[TagModel, float, float]], path: str | Path) -> None:
    _write_3mf_items(items, path, "RimTag - piatto")


def write_plate_stl(items: list[tuple[TagModel, float, float]], path: str | Path) -> None:
    """Un solo STL con tutte le targhette del piatto già al loro posto."""
    allv, allt, off = [], [], 0
    for model, dx, dy in items:
        v, t = mesh_arrays(model.combined())
        allv.append(v + np.array([dx, dy, 0.0]))
        allt.append(t + off)
        off += len(v)
    _write_stl_arrays(np.vstack(allv), np.vstack(allt), path, "RimTag piatto")
