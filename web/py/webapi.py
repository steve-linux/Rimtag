# SPDX-License-Identifier: GPL-3.0-or-later
"""Ponte tra la pagina web e il codice di RimTag (gira nel worker con Pyodide).

La pagina manda i parametri come dizionario; qui si costruisce la targhetta
con lo stesso codice dell'app per computer e si restituiscono le maglie per
l'anteprima o i file da scaricare.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import fields

import numpy as np

from rimtag import __version__
from rimtag import logo as _logo
from rimtag.export import arrange, write_3mf, write_plate_3mf, write_plate_stl, write_stl
from rimtag.laser import write_dxf, write_svg
from rimtag.tag import (DENSITY, MEDALS, SHAPES, TagParams, build_tag, filament_cost,
                        filament_grams, mesh_arrays)
from rimtag.text2d import FONT_DIR, FONTS

# immagini dei loghi già lette dal browser: percorso finto -> array RGBA
_LOGOS: dict[str, np.ndarray] = {}


def _load_rgba(path: str) -> np.ndarray:
    try:
        return _LOGOS[path]
    except KeyError:
        raise ValueError("scegli l'immagine del logo") from None


_logo._load_rgba = _load_rgba  # niente Qt nel browser: l'immagine la legge la pagina


def _bytes(data) -> bytes:
    """Byte da un Uint8Array di JavaScript (o da byte Python)."""
    return data.to_bytes() if hasattr(data, "to_bytes") else bytes(data)


def set_logo(key: str, rgba, width: int, height: int) -> None:
    """Riceve l'immagine del logo (pixel RGBA letti da un canvas)."""
    arr = np.frombuffer(_bytes(rgba), dtype=np.uint8).reshape(height, width, 4).copy()
    _LOGOS.clear()
    _LOGOS[key] = arr
    _logo._traced.cache_clear()
    # logo_outline controlla che il file esista: ne basta uno vuoto
    with open(key, "wb"):
        pass


def font_names() -> list[str]:
    return list(FONTS)


def font_file(name: str) -> str | None:
    """File del font da scaricare, se non è ancora nel browser."""
    file = FONTS[name][0]
    return None if (FONT_DIR / file).is_file() else file


def save_font(file: str, data) -> None:
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    (FONT_DIR / file).write_bytes(_bytes(data))


def _params(d: dict) -> TagParams:
    known = {f.name for f in fields(TagParams)}
    p = {k: v for k, v in d.items() if k in known}
    if p.get("flat") and p.get("shape") not in ("nome", "logo"):
        p["flat"] = False
    return TagParams(**p)


def _mesh(man):
    v, t = mesh_arrays(man)
    return v.astype(np.float32).ravel().tobytes(), t.astype(np.uint32).ravel().tobytes()


def build(d: dict, material: str = "PLA", price: float = 20.0) -> dict:
    """Costruisce la targhetta e restituisce le maglie e le informazioni."""
    model = build_tag(_params(d))
    bv, bt = _mesh(model.base)
    tv, tt = _mesh(model.text)
    x0, y0, x1, y1 = model.base2d.bounds
    height = model.params.base_thickness + (
        model.params.text_thickness if model.params.text_style == "rilievo" and not model.text.is_empty() else 0)
    grams = filament_grams(model, material)
    return {
        "base_v": bv, "base_t": bt, "text_v": tv, "text_t": tt,
        "size": [x1 - x0, y1 - y0, height],
        "grams": grams,
        "cost": filament_cost(grams, price),
        "warnings": list(model.warnings),
    }


def _read_and_remove(path: str) -> bytes:
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    return data


def export(d: dict, fmt: str, kerf: float = 0.0, engrave: bool = True) -> bytes:
    """Un file per una targhetta: stl, 3mf, svg o dxf."""
    model = build_tag(_params(d))
    path = os.path.join(tempfile.gettempdir(), f"rimtag.{fmt}")
    if fmt == "stl":
        write_stl(model, path)
    elif fmt == "3mf":
        write_3mf(model, path)
    elif fmt == "svg":
        write_svg([(model, 0.0, 0.0)], path, kerf, engrave)
    elif fmt == "dxf":
        write_dxf([(model, 0.0, 0.0)], path, kerf, engrave)
    else:
        raise ValueError(f"formato sconosciuto: {fmt}")
    return _read_and_remove(path)


def export_plate(d: dict, names: list[str], fmt: str, plate_w: float, plate_d: float,
                 kerf: float = 0.0, engrave: bool = True) -> dict:
    """Tutti i nomi sistemati sul piatto: un file per piatto, più gli errori."""
    models, errors = [], []
    for n in names:
        try:
            models.append(build_tag(_params({**d, "name": n})))
        except Exception as e:  # un nome che non riesce non ferma gli altri
            errors.append(f"{n}: {e}")
    files = []
    for items in arrange(models, plate_w, plate_d) if models else []:
        path = os.path.join(tempfile.gettempdir(), f"piatto.{fmt}")
        if fmt == "3mf":
            write_plate_3mf(items, path)
        elif fmt == "stl":
            write_plate_stl(items, path)
        elif fmt == "svg":
            write_svg(items, path, kerf, engrave, (plate_w, plate_d))
        elif fmt == "dxf":
            write_dxf(items, path, kerf, engrave)
        else:
            raise ValueError(f"formato sconosciuto: {fmt}")
        files.append(_read_and_remove(path))
    return {"files": files, "errors": errors, "count": len(models)}


def options() -> dict:
    """Le scelte possibili, per riempire i menu della pagina."""
    return {"fonts": list(FONTS), "shapes": list(SHAPES), "medals": list(MEDALS),
            "materials": list(DENSITY), "version": __version__}
