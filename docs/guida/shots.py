# SPDX-License-Identifier: GPL-3.0-or-later
"""Schermate e disegni per la guida PDF (finiscono in docs/guida/build/).

    XDG_CONFIG_HOME=$(mktemp -d) python docs/guida/shots.py

XDG_CONFIG_HOME a parte: così le impostazioni salvate (tema, griglia) non
cambiano le schermate e le schermate non cambiano le impostazioni.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPen  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rimtag.app import MainWindow  # noqa: E402
from rimtag.export import arrange  # noqa: E402
from rimtag.laser import write_dxf, write_svg  # noqa: E402
from rimtag.tag import build_tag  # noqa: E402

OUT = Path(__file__).parent / "build"
OUT.mkdir(exist_ok=True)

app = QApplication(sys.argv)
w = MainWindow()
w.resize(1400, 900)
w.names.setPlainText("Giulia\nMarco\nSofia\nLuca")
w.shape_box.setCurrentIndex(w.shape_box.findData("targhetta"))
w.mount_box.setCurrentIndex(w.mount_box.findData("portachiavi"))
w.kerf.setValue(0.1)
w.grid_box.setChecked(True)
w.theme_box.setCurrentIndex(w.theme_box.findData("chiaro"))
w.show()


def svg_to_png(svg: Path, png: Path, px: int, frame: bool = False) -> None:
    r = QSvgRenderer(str(svg))
    s = r.defaultSize()
    h = int(px * s.height() / s.width())
    img = QImage(px, h, QImage.Format_ARGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    if frame:  # il bordo del foglio
        p.setPen(QPen(QColor("#999999"), 3, Qt.DashLine))
        p.drawRect(1, 1, px - 3, h - 3)
    p.end()
    img.save(str(png))


def light():
    w.update_preview()
    app.processEvents()
    w.grab().save(str(OUT / "app.png"))
    left = w.btn_laser.parentWidget()
    group = w.kerf.parentWidget()
    full = left.grab()
    top = group.mapTo(left, group.rect().topLeft()).y() - 8
    full.copy(0, top, left.width(), left.height() - top).save(str(OUT / "comandi.png"))

    models = [build_tag(w.params_for(n)) for n in w.name_lines()]
    plates = arrange(models, 120, 80)
    write_svg(plates[0], OUT / "piano.svg", 0.1, True, (120, 80))
    write_dxf(plates[0], OUT / "piano.dxf", 0.1, True)
    svg_to_png(OUT / "piano.svg", OUT / "piano.png", 1200, frame=True)

    w.theme_box.setCurrentIndex(w.theme_box.findData("scuro"))
    QTimer.singleShot(800, dark)


def dark():
    w.update_preview()
    app.processEvents()
    w.grab().save(str(OUT / "app-scuro.png"))
    app.quit()


QTimer.singleShot(1500, light)
app.exec()
print("schermate in", OUT)
