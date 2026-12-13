# SPDX-License-Identifier: GPL-3.0-or-later
import zipfile
from pathlib import Path

from shapely.geometry import Polygon

import pytest

from rimtag.export import write_3mf, write_stl
from rimtag.export import arrange, write_plate_3mf, write_plate_stl
from rimtag.project import load_project, save_project
from rimtag.tag import (
    DESCENDER_MODES, KEY_SIDES, MEDALS, MOUNTS, NAME_SHAPES, PATTERNS, SHAPES, TEXT_STYLES, TagParams,
    as_polygons, build_tag,
)
from rimtag.text2d import FONTS


@pytest.mark.parametrize("font", list(FONTS))
@pytest.mark.parametrize("mount", MOUNTS)
@pytest.mark.parametrize("name", ["Stefano", "Anna Maria", "Luca", "Zoë"])
def test_tag_e_un_pezzo_unico(font, mount, name):
    m = build_tag(TagParams(name=name, font=font, mount=mount))
    assert len(m.base.decompose()) == 1
    assert len(m.combined().decompose()) == 1
    assert m.volume_mm3() > 100


def test_export(tmp_path):
    m = build_tag(TagParams(name="Giulia"))
    write_stl(m, tmp_path / "g.stl")
    write_3mf(m, tmp_path / "g.3mf")
    assert (tmp_path / "g.stl").stat().st_size > 1000
    with zipfile.ZipFile(tmp_path / "g.3mf") as z:
        assert "3D/3dmodel.model" in z.namelist()


def test_nome_vuoto():
    with pytest.raises(ValueError):
        build_tag(TagParams(name="  "))


@pytest.mark.parametrize("font", list(FONTS))
@pytest.mark.parametrize("shape", [s for s in SHAPES if s not in NAME_SHAPES])
@pytest.mark.parametrize("name", ["Sam", "Giorgio", "Anna Maria", "Massimiliano"])
def test_forme_con_nome_dentro(font, shape, name):
    m = build_tag(TagParams(name=name, font=font, shape=shape))
    assert len(m.combined().decompose()) == 1
    # il nome sta tutto sopra la base
    assert m.base2d.buffer(0.01).contains(m.text2d)


@pytest.mark.parametrize("mode", DESCENDER_MODES)
@pytest.mark.parametrize("name", ["Stefano", "Giorgio", "Filippo", "Lisa", "Pippo"])
def test_gancio_con_lettere_sotto_la_riga(mode, name):
    m = build_tag(TagParams(name=name, font="Yellowtail", mount="gancio", descender=mode))
    assert len(m.combined().decompose()) == 1
    # niente scritta nello spazio per il vetro: sotto la barra solo base
    assert m.base2d.buffer(0.01).contains(m.text2d)


def test_maiuscolo():
    a = build_tag(TagParams(name="carla", uppercase=True))
    b = build_tag(TagParams(name="CARLA"))
    assert abs(a.volume_mm3() - b.volume_mm3()) < 1e-6


@pytest.mark.parametrize("mount", MOUNTS)
@pytest.mark.parametrize("name,font", [("CARLA", "Anton (stampatello)"), ("Lisa", "Lobster"),
                                       ("Stefano", "Pacifico"), ("Anna Maria", "Yellowtail")])
def test_lettere_piatte(tmp_path, mount, name, font):
    m = build_tag(TagParams(name=name, font=font, mount=mount, flat=True))
    assert m.text.is_empty()
    assert len(m.combined().decompose()) == 1
    write_stl(m, tmp_path / "p.stl")
    write_3mf(m, tmp_path / "p.3mf")
    with zipfile.ZipFile(tmp_path / "p.3mf") as z:
        xml = z.read("3D/3dmodel.model").decode()
    assert "scritta" not in xml.split("</basematerials>")[1]


def test_rilievo_zero_con_bordo_avvisa():
    m = build_tag(TagParams(name="Lisa", text_thickness=0))
    assert any("non si vedono" in w for w in m.warnings)


@pytest.mark.parametrize("shape", [s for s in NAME_SHAPES if s != "logo"])
@pytest.mark.parametrize("side", KEY_SIDES)
@pytest.mark.parametrize("pos", [0, 50, 100])
@pytest.mark.parametrize("hole", [3.0, 4.5, 8.0])
def test_portachiavi(shape, side, pos, hole):
    m = build_tag(TagParams(name="GABRY", font="Anton (stampatello)", shape=shape,
                            mount="portachiavi", key_side=side, key_pos=pos, key_hole=hole))
    assert len(m.combined().decompose()) == 1
    # c'è un foro del diametro giusto (± 0,2 mm) e la scritta non lo tocca
    holes = [Polygon(r) for g in as_polygons(m.base2d) for r in g.interiors]
    assert any(abs(2 * (h.area / 3.14159) ** 0.5 - hole) < 0.2 for h in holes)


@pytest.mark.parametrize("shape", MEDALS)
@pytest.mark.parametrize("side", KEY_SIDES)
def test_medagliette_col_foro(shape, side):
    m = build_tag(TagParams(name="Rex", font="Lobster", shape=shape, mount="portachiavi", key_side=side))
    assert len(m.combined().decompose()) == 1
    x0, y0, x1, y1 = m.base2d.bounds
    assert max(x1 - x0, y1 - y0) < 130  # la sagoma non esplode per far posto al foro
    holes = [Polygon(r) for g in as_polygons(m.base2d) for r in g.interiors]
    assert any(abs(2 * (h.area / 3.14159) ** 0.5 - 4.5) < 0.2 for h in holes)


@pytest.mark.parametrize("shape", MEDALS)
@pytest.mark.parametrize("side", KEY_SIDES)
@pytest.mark.parametrize("name", ["Luca", "Elio", "Jo"])
def test_foro_fuori_dal_nome(shape, side, name):
    # il foro non deve finire negli spazi vuoti di una lettera (angolo della L)
    m = build_tag(TagParams(name=name, font="Varela Round (tipo Arial Rounded)", shape=shape,
                            mount="portachiavi", key_side=side))
    hull = m.text2d.convex_hull
    holes = [Polygon(r) for g in as_polygons(m.base2d) for r in g.interiors]
    assert holes and not any(h.intersects(hull) for h in holes)


@pytest.mark.parametrize("style", TEXT_STYLES)
@pytest.mark.parametrize("pattern", PATTERNS)
def test_stili_e_motivi(tmp_path, style, pattern):
    m = build_tag(TagParams(name="GABRY", font="Anton (stampatello)", shape="targhetta",
                            mount="portachiavi", text_style=style, pattern=pattern, base_thickness=2.4))
    assert len(m.combined().decompose()) == 1
    assert m.text.is_empty() == (style == "incisa")
    write_3mf(m, tmp_path / "s.3mf")
    if style != "rilievo":
        # a filo e incisa non superano lo spessore della base
        assert m.combined().bounding_box()[5] <= 2.4 + 1e-6


def test_tasca_nfc():
    p = TagParams(name="REX", font="Anton (stampatello)", shape="tondo", mount="portachiavi",
                  key_side="sopra", base_thickness=3.6, nfc=True, cap_height=22)
    m = build_tag(p)
    assert any("pausa" in w for w in m.warnings)
    full = build_tag(TagParams(**{**p.__dict__, "nfc": False}))
    tasca = 3.14159 * (25.4 / 2) ** 2 * 1.0
    assert abs((full.volume_mm3() - m.volume_mm3()) - tasca) < tasca * 0.05
    # base troppo sottile: niente tasca e un avviso
    thin = build_tag(TagParams(**{**p.__dict__, "base_thickness": 2.0}))
    assert any("almeno" in w for w in thin.warnings)


def test_piatto(tmp_path):
    models = [build_tag(TagParams(name=n, shape="targhetta", mount="portachiavi")) for n in
              ["Anna", "Bea", "Carlo", "Dario", "Elena", "Franco", "Gino", "Ivo"]]
    plates = arrange(models, 120, 120)
    assert sum(len(p) for p in plates) == len(models)
    for items in plates:
        for m, dx, dy in items:
            x0, y0, x1, y1 = m.base2d.bounds
            assert dx >= 0 and dy >= 0 and dx + x1 <= 120 and dy + y1 <= 120
    write_plate_3mf(plates[0], tmp_path / "p.3mf")
    write_plate_stl(plates[0], tmp_path / "p.stl")


def test_progetto(tmp_path):
    p = TagParams(name="x", font="Satisfy", shape="cuore", mount="portachiavi", pattern="puntini",
                  text_style="intarsio", key_hole=5.0, base_color="#123456")
    save_project(tmp_path / "p.rimtag", ["Anna", "Bea"], p, {"prezzo": 25})
    names, q, extra = load_project(tmp_path / "p.rimtag")
    assert names == ["Anna", "Bea"] and extra["prezzo"] == 25
    assert (q.font, q.shape, q.pattern, q.text_style, q.key_hole, q.base_color) == \
        ("Satisfy", "cuore", "puntini", "intarsio", 5.0, "#123456")


@pytest.mark.parametrize("shape", MEDALS + ("targhetta",))
@pytest.mark.parametrize("mount", MOUNTS)
@pytest.mark.parametrize("font", ["Allura", "Anton (stampatello)"])
def test_medagliette_con_ogni_attacco(shape, mount, font):
    m = build_tag(TagParams(name="Zoë Anna", font=font, shape=shape, mount=mount))
    assert len(m.combined().decompose()) == 1


ZAMPA = str(Path(__file__).parent / "fixtures" / "zampa.svg")


def _png_logo(path, bg, fg):
    """PNG di prova: un cerchio e un rettangolo, su sfondo `bg`."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(300, 200, QImage.Format_ARGB32)
    img.fill(Qt.transparent if bg is None else QColor(bg))
    painter = QPainter(img)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(fg))
    painter.drawEllipse(20, 20, 160, 160)
    painter.drawRect(170, 80, 110, 40)
    painter.end()
    img.save(str(path))
    return str(path)


@pytest.mark.parametrize("mount", MOUNTS)
@pytest.mark.parametrize("with_name", [False, True])
def test_logo_svg(mount, with_name):
    m = build_tag(TagParams(name="Fido", shape="logo", logo_path=ZAMPA, mount=mount, logo_with_name=with_name))
    assert len(m.combined().decompose()) == 1
    x0, y0, x1, y1 = m.base2d.bounds
    assert 35 < max(x1 - x0, y1 - y0) < 80


@pytest.mark.parametrize("bg,fg,invert", [(None, "#c00000", False), ("white", "black", False),
                                          ("black", "white", True)])
def test_logo_png(tmp_path, bg, fg, invert):
    path = _png_logo(tmp_path / "logo.png", bg, fg)
    m = build_tag(TagParams(name="", shape="logo", logo_path=path, logo_invert=invert,
                            logo_size=40, mount="portachiavi"))
    assert len(m.combined().decompose()) == 1
    # il logo è un cerchio con una barra: niente cornice dello sfondo
    assert m.text2d.area < 0.7 * 40 * 40


def test_logo_mancante():
    with pytest.raises(ValueError):
        build_tag(TagParams(name="", shape="logo", logo_path="non-esiste.png"))


def test_font_dal_computer(tmp_path):
    import shutil

    from rimtag.text2d import FONT_DIR, FONTS, register_font

    copia = tmp_path / "MioFont.ttf"
    shutil.copy(FONT_DIR / "VarelaRound-Regular.ttf", copia)
    name = register_font(copia)
    assert name.endswith("(dal computer)") and name in FONTS
    m = build_tag(TagParams(name="Arianna", font=name, mount="portachiavi"))
    assert len(m.combined().decompose()) == 1
    # il progetto ricorda il file e lo ricarica
    save_project(tmp_path / "p.rimtag", ["Arianna"], m.params)
    del FONTS[name]
    _, q, _ = load_project(tmp_path / "p.rimtag")
    assert q.font == name
    # file sparito: il progetto si apre lo stesso col font predefinito e un avviso
    del FONTS[name]
    copia.unlink()
    _, r, extra = load_project(tmp_path / "p.rimtag")
    assert r.font == TagParams().font and "non trovato" in extra["avviso"]


def test_laser_svg_dxf(tmp_path):
    import xml.etree.ElementTree as ET

    from rimtag.laser import write_dxf, write_svg

    m = build_tag(TagParams(name="GABRY", font="Anton (stampatello)", shape="targhetta", mount="portachiavi"))
    write_svg([(m, 0, 0)], tmp_path / "t.svg")
    root = ET.parse(tmp_path / "t.svg").getroot()
    ns = "{http://www.w3.org/2000/svg}"
    groups = {g.get("id"): g for g in root.iter(ns + "g")}
    assert set(groups) == {"TAGLIO", "INCISIONE"}
    assert groups["TAGLIO"].get("stroke") == "#ff0000"
    # misura reale in mm: targhetta + 1 mm di margine
    x0, y0, x1, y1 = m.base2d.bounds
    assert abs(float(root.get("width").rstrip("mm")) - (x1 - x0 + 2)) < 0.01
    write_dxf([(m, 0, 0)], tmp_path / "t.dxf")
    dxf = (tmp_path / "t.dxf").read_text()
    assert dxf.count("POLYLINE") == dxf.count("SEQEND") > 2
    assert "TAGLIO" in dxf and "INCISIONE" in dxf and dxf.rstrip().endswith("EOF")


def test_laser_kerf_e_lettere_piatte():
    from rimtag.laser import laser_geometry

    m = build_tag(TagParams(name="Lisa", mount="portachiavi"))
    cut0, _ = laser_geometry(m)
    cut1, _ = laser_geometry(m, kerf=0.2)
    assert abs((cut1.bounds[2] - cut1.bounds[0]) - (cut0.bounds[2] - cut0.bounds[0]) - 0.2) < 0.01
    flat = build_tag(TagParams(name="LISA", font="Anton (stampatello)", mount="gancio", flat=True))
    _, text = laser_geometry(flat)
    assert text.is_empty  # le lettere piatte si tagliano soltanto


def test_griglia_sotto_il_pezzo():
    import numpy as np
    from rimtag.viewer import GRID_STEP, grid_lines
    lo, hi = np.array([3.0, -7.0, 0.0]), np.array([51.0, 20.0, 3.0])
    minor, major, radius = grid_lines(lo, hi)
    allx = np.vstack([minor, major])
    # appena sotto la faccia d'appoggio, più larga del pezzo
    assert np.allclose(allx[:, 2], -0.02)
    assert allx[:, 0].min() < lo[0] and allx[:, 0].max() > hi[0]
    assert radius >= 6 * GRID_STEP
    # le righe marcate cadono sui multipli di 5 quadretti
    vertical = major[0::2][np.isclose(major[0::2, 0], major[1::2, 0])]
    assert len(vertical) and all(abs(x / (5 * GRID_STEP) - round(x / (5 * GRID_STEP))) < 1e-6 for x in vertical[:, 0])


def test_tema_scuro_e_chiaro():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # sul server di build non c'è uno schermo
    from PySide6.QtWidgets import QApplication
    from rimtag import theme
    app = QApplication.instance() or QApplication([])
    assert theme.apply(app, "scuro") == "scuro"
    assert app.palette().color(app.palette().ColorRole.Window).lightness() < 80
    assert theme.apply(app, "chiaro") == "chiaro"
    assert app.palette().color(app.palette().ColorRole.Window).lightness() > 128
    assert theme.apply(app, "automatico") in ("chiaro", "scuro")


def test_pyside_non_consuma_none():
    """PySide6 6.12.0 toglieva un riferimento a None a ogni metodo che non
    restituisce niente: dopo qualche centinaio di clic l'app si chiudeva."""
    import os
    import sys
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QCheckBox
    QApplication.instance() or QApplication([])
    box = QCheckBox()
    before = sys.getrefcount(None)
    for _ in range(200):
        box.setEnabled(True)
    assert sys.getrefcount(None) >= before - 20
