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
    tri_pts = verts[tris]
    normals = np.cross(tri_pts[:, 1] - tri_pts[:, 0], tri_pts[:, 2] - tri_pts[:, 0])
    lens = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, lens, out=np.zeros_like(normals), where=lens > 0)
    with open(path, "wb") as f:
        header = b"RimTag " + model.params.name.encode("utf-8", "replace")[:60]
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


def write_3mf(model: TagModel, path: str | Path) -> None:
    """3MF con un oggetto composto da due parti (base e scritta), ciascuna col suo colore.

    Gli slicer (PrusaSlicer, Orca, Bambu Studio) lo aprono come un solo oggetto
    in più parti: a ogni parte si assegna un filamento diverso.
    """
    p = model.params
    name = escape(p.name)
    bv, bt = mesh_arrays(model.base)
    tv, tt = mesh_arrays(model.text)
    has_text = len(tt) > 0
    text_obj = (f'<object id="3" name="{name} - scritta" type="model" pid="1" pindex="1">'
                f"{_mesh_xml(tv, tt, 1)}</object>\n") if has_text else ""
    text_comp = '<component objectid="3"/>' if has_text else ""

    model_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="it-IT" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
<metadata name="Title">{name}</metadata>
<metadata name="Application">RimTag</metadata>
<resources>
<basematerials id="1">
<base name="Base" displaycolor="{_color(p.base_color)}"/>
<base name="Scritta" displaycolor="{_color(p.text_color)}"/>
</basematerials>
<object id="2" name="{name} - base" type="model" pid="1" pindex="0">{_mesh_xml(bv, bt, 0)}</object>
{text_obj}<object id="4" name="{name}" type="model">
<components><component objectid="2"/>{text_comp}</components>
</object>
</resources>
<build><item objectid="4"/></build>
</model>
"""
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>
"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model_xml)
