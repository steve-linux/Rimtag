# SPDX-License-Identifier: GPL-3.0-or-later
"""Salvataggio e apertura dei progetti RimTag (file .rimtag in JSON).

Il file contiene i nomi e tutte le impostazioni, così un progetto si riapre
identico; le impostazioni sconosciute (di versioni future) vengono ignorate.
"""

from __future__ import annotations

import json
from dataclasses import asdict, fields
from pathlib import Path

from . import __version__
from .tag import TagParams

FORMAT = 1


def save_project(path: str | Path, names: list[str], params: TagParams, extra: dict | None = None) -> None:
    data = {
        "rimtag": FORMAT,
        "versione": __version__,
        "nomi": names,
        "impostazioni": {k: v for k, v in asdict(params).items() if k != "name"},
        "altro": extra or {},
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_project(path: str | Path) -> tuple[list[str], TagParams, dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "rimtag" not in data:
        raise ValueError("non è un progetto RimTag")
    known = {f.name for f in fields(TagParams)}
    settings = {k: v for k, v in data.get("impostazioni", {}).items() if k in known and k != "name"}
    names = [str(n) for n in data.get("nomi", []) if str(n).strip()]
    params = TagParams(name=names[0] if names else "Nome", **settings)
    return names, params, data.get("altro", {})
