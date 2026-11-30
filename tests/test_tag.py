# SPDX-License-Identifier: GPL-3.0-or-later
import zipfile

import pytest

from rimtag.export import write_3mf, write_stl
from rimtag.tag import DESCENDER_MODES, MOUNTS, SHAPES, TagParams, build_tag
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
@pytest.mark.parametrize("shape", [s for s in SHAPES if s != "nome"])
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
