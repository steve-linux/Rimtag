# SPDX-License-Identifier: GPL-3.0-or-later
"""Finestra principale di RimTag."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
)

from . import __version__
from .cli import safe_filename
from .export import write_3mf, write_stl
from .tag import DENSITY, DESCENDER_MODES, KEY_SIDES, MOUNTS, NAME_SHAPES, SHAPES, TagParams, build_tag, filament_grams, mesh_arrays
from .text2d import FONTS
from .viewer import MeshViewer

SHAPE_LABELS = {
    "nome": "Contorno del nome",
    "targhetta": "Targhetta rettangolare",
    "albero": "Albero di Natale",
    "bastoncino": "Bastoncino di zucchero",
}

DESCENDER_LABELS = {
    "auto": "Automatico",
    "accorcia": "Accorcia il ritorno",
    "taglia": "Taglia la coda",
    "abbassa": "Abbassa il gancio",
}

MOUNT_LABELS = {
    "fessura": "Fessura sul bordo del bicchiere",
    "gancio": "Gancio laterale a U",
    "anello": "Anello per lo stelo del calice",
    "portachiavi": "Portachiavi (foro per l'anello)",
    "nessuno": "Nessun attacco",
}


def _spin(value, lo, hi, step=0.1, suffix=" mm", decimals=1) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(decimals)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


class ColorButton(QPushButton):
    def __init__(self, color: str):
        super().__init__()
        self.setFixedWidth(70)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, color: str):
        self.color = color
        self.setStyleSheet(f"background:{color}; border:1px solid #888; min-height:22px;")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Scegli il colore")
        if c.isValid():
            self.set_color(c.name())
            self.window().schedule_update()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"RimTag {__version__}")
        # dimensione iniziale: al massimo il 90% dello spazio libero
        avail = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1200, int(avail.width() * 0.9)), min(820, int(avail.height() * 0.9)))
        self.model = None

        # --- colonna dei comandi ---
        self.names = QPlainTextEdit("Stefano\nAnna Maria\nLuca")
        self.names.setPlaceholderText("Un nome per riga")
        self.names.setFixedHeight(110)
        self.name_list = QListWidget()
        self.name_list.setFixedHeight(90)

        self.font_box = QComboBox()
        self.font_box.addItems(list(FONTS))
        self.shape_box = QComboBox()
        for s in SHAPES:
            self.shape_box.addItem(SHAPE_LABELS[s], s)
        self.mount_box = QComboBox()
        for m in MOUNTS:
            self.mount_box.addItem(MOUNT_LABELS[m], m)

        d = TagParams()
        self.cap = _spin(d.cap_height, 5, 40, 0.5)
        self.shape_h = _spin(d.shape_height, 40, 150, 1)
        self.flat = QCheckBox("Lettere piatte (senza rilievo né bordo)")
        self.flat.setToolTip("Un solo pezzo a un colore: le lettere stesse formano la targhetta")
        self.upper = QCheckBox("Tutto maiuscolo")
        self.upper.setToolTip("Le maiuscole non scendono sotto la riga: il gancio resta attaccato al nome")
        self.descender_box = QComboBox()
        for m in DESCENDER_MODES:
            self.descender_box.addItem(DESCENDER_LABELS[m], m)
        self.descender_box.setToolTip(
            "Cosa fare con f, g, j, p, q, y che scendono sopra il ritorno del gancio.\n"
            "Automatico: accorcia il ritorno se resta lungo almeno 12 mm, altrimenti taglia la coda.")
        self.bold = _spin(d.bold, 0, 1.5, 0.1)
        self.bold.setToolTip("Ingrossa i tratti: utile coi font sottili come Great Vibes, Allura, Parisienne")
        self.text_t = _spin(d.text_thickness, 0.0, 5, 0.2)
        self.base_t = _spin(d.base_thickness, 0.8, 6, 0.2)
        self.border = _spin(d.border, 0.0, 6, 0.2)
        self.glass = _spin(d.glass_thickness, 1, 8, 0.1)
        self.slot_depth = _spin(d.slot_depth, 4, 20, 0.5)
        self.stem = _spin(d.stem_diameter, 3, 15, 0.5)
        self.key_hole = _spin(d.key_hole, 2, 12, 0.5)
        self.key_side = QComboBox()
        for side in KEY_SIDES:
            self.key_side.addItem(side.capitalize(), side)
        self.key_pos = _spin(d.key_pos, 0, 100, 5, suffix=" %", decimals=0)
        self.key_pos.setToolTip("Punto lungo il lato: 0 % = in basso / a sinistra, 100 % = in alto / a destra")
        self.hook_len = _spin(d.hook_length, 0, 80, 1)
        self.hook_len.setSpecialValueText("automatica")
        self.base_color = ColorButton(d.base_color)
        self.text_color = ColorButton(d.text_color)
        self.material = QComboBox()
        self.material.addItems(list(DENSITY))

        form = QFormLayout()
        form.addRow("Forma", self.shape_box)
        form.addRow("Altezza forma", self.shape_h)
        form.addRow("Font", self.font_box)
        form.addRow("Altezza maiuscole", self.cap)
        form.addRow("", self.flat)
        form.addRow("", self.upper)
        form.addRow("Ingrossa lettere", self.bold)
        form.addRow("Rilievo scritta", self.text_t)
        form.addRow("Spessore base", self.base_t)
        form.addRow("Bordo attorno", self.border)
        text_group = QGroupBox("Scritta")
        text_group.setLayout(form)

        mform = QFormLayout()
        mform.addRow("Tipo", self.mount_box)
        mform.addRow("Spessore bicchiere", self.glass)
        mform.addRow("Profondità fessura", self.slot_depth)
        mform.addRow("Lunghezza ritorno", self.hook_len)
        mform.addRow("Lettere sotto la riga", self.descender_box)
        mform.addRow("Diametro stelo", self.stem)
        mform.addRow("Diametro foro", self.key_hole)
        mform.addRow("Lato del foro", self.key_side)
        mform.addRow("Punto sul lato", self.key_pos)
        mount_group = QGroupBox("Attacco")
        mount_group.setLayout(mform)

        cform = QFormLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Base"))
        row.addWidget(self.base_color)
        row.addSpacing(12)
        row.addWidget(QLabel("Scritta"))
        row.addWidget(self.text_color)
        row.addStretch()
        cform.addRow(row)
        cform.addRow("Materiale", self.material)
        color_group = QGroupBox("Colori e filamento")
        color_group.setLayout(cform)

        self.show_dims = QCheckBox("Mostra misure")
        self.show_dims.setChecked(True)
        self.show_dims.toggled.connect(self._toggle_dims)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)

        self.btn_stl = QPushButton("Esporta STL…")
        self.btn_3mf = QPushButton("Esporta 3MF a due colori…")
        self.btn_all = QPushButton("Esporta tutti i nomi…")
        self.btn_stl.clicked.connect(lambda: self.export_one("stl"))
        self.btn_3mf.clicked.connect(lambda: self.export_one("3mf"))
        self.btn_all.clicked.connect(self.export_all)

        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Nomi</b> (uno per riga)"))
        left.addWidget(self.names)
        left.addWidget(QLabel("Anteprima di:"))
        left.addWidget(self.name_list)
        left.addWidget(text_group)
        left.addWidget(mount_group)
        left.addWidget(color_group)
        left.addWidget(self.info)
        left.addWidget(self.show_dims)
        left.addStretch()
        left.addWidget(self.btn_stl)
        left.addWidget(self.btn_3mf)
        left.addWidget(self.btn_all)
        left_w = QWidget()
        left_w.setLayout(left)
        # i comandi scorrono: così la finestra non chiede più spazio dello
        # schermo e si può massimizzare anche su schermi bassi
        left_scroll = QScrollArea()
        left_scroll.setWidget(left_w)
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.setFrameShape(QScrollArea.NoFrame)
        left_scroll.setMinimumWidth(340)
        left_scroll.setMaximumWidth(430)

        # --- anteprima 3D ---
        self.viewer = MeshViewer(self)
        self.viewer.setToolTip("Sinistro: ruota · Destro: sposta · Rotella: zoom · Doppio clic: vista iniziale")

        split = QSplitter()
        split.addWidget(left_scroll)
        split.addWidget(self.viewer)
        split.setStretchFactor(1, 1)
        self.setCentralWidget(split)

        # aggiornamento ritardato: non ricalcola a ogni tasto
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.update_preview)

        self.names.textChanged.connect(self._names_changed)
        self.name_list.currentRowChanged.connect(lambda _: self.schedule_update(reset_camera=True))
        self.upper.toggled.connect(lambda _=None: self.schedule_update())
        self.key_side.currentIndexChanged.connect(lambda _=None: self.schedule_update())
        self.flat.toggled.connect(lambda _=None: (self._mount_changed(), self.schedule_update()))
        self.descender_box.currentIndexChanged.connect(lambda _=None: self.schedule_update())
        for w in (self.font_box, self.mount_box, self.shape_box):
            w.currentIndexChanged.connect(lambda _=None: self.schedule_update(reset_camera=True))
        self.material.currentIndexChanged.connect(lambda _=None: self.schedule_update())
        for s in (self.cap, self.text_t, self.base_t, self.border, self.glass, self.slot_depth, self.stem, self.hook_len, self.shape_h, self.bold,
                  self.key_hole, self.key_pos):
            s.valueChanged.connect(lambda _=None: self.schedule_update())
        self.mount_box.currentIndexChanged.connect(self._mount_changed)
        self.shape_box.currentIndexChanged.connect(self._mount_changed)

        self._reset_camera = True
        self._names_changed()
        self._mount_changed()

    # --- dati ---
    def name_lines(self) -> list[str]:
        return [n.strip() for n in self.names.toPlainText().splitlines() if n.strip()]

    def params_for(self, name: str) -> TagParams:
        return TagParams(
            name=name,
            font=self.font_box.currentText(),
            cap_height=self.cap.value(),
            text_thickness=self.text_t.value(),
            bold=self.bold.value(),
            uppercase=self.upper.isChecked(),
            flat=self.flat.isChecked() and self.shape_box.currentData() == "nome",
            descender=self.descender_box.currentData(),
            base_thickness=self.base_t.value(),
            border=self.border.value(),
            mount=self.mount_box.currentData(),
            shape=self.shape_box.currentData(),
            shape_height=self.shape_h.value(),
            glass_thickness=self.glass.value(),
            slot_depth=self.slot_depth.value(),
            stem_diameter=self.stem.value(),
            key_hole=self.key_hole.value(),
            key_side=self.key_side.currentData(),
            key_pos=self.key_pos.value(),
            hook_length=self.hook_len.value(),
            base_color=self.base_color.color,
            text_color=self.text_color.color,
        )

    def current_name(self) -> str | None:
        item = self.name_list.currentItem()
        return item.text() if item else None

    # --- eventi ---
    def _names_changed(self):
        cur = self.current_name()
        names = self.name_lines()
        self.name_list.blockSignals(True)
        self.name_list.clear()
        self.name_list.addItems(names)
        if names:
            self.name_list.setCurrentRow(names.index(cur) if cur in names else 0)
        self.name_list.blockSignals(False)
        self.schedule_update(reset_camera=True)

    def _mount_changed(self):
        # albero e bastoncino hanno già la loro fessura e scelgono da soli
        # la grandezza del nome; la targhetta ha bisogno del rilievo
        shape = self.shape_box.currentData()
        free = shape in NAME_SHAPES
        m = self.mount_box.currentData() if free else "fessura"
        self.mount_box.setEnabled(free)
        flat = shape == "nome" and self.flat.isChecked()
        self.flat.setEnabled(shape == "nome")
        self.cap.setEnabled(free)
        self.border.setEnabled(free and not flat)
        self.text_t.setEnabled(not flat)
        self.text_color.setEnabled(not flat)
        self.shape_h.setEnabled(not free)
        self.glass.setEnabled(m in ("fessura", "gancio"))
        self.slot_depth.setEnabled(m == "fessura")
        self.hook_len.setEnabled(m == "gancio")
        self.descender_box.setEnabled(m == "gancio")
        self.stem.setEnabled(m == "anello")
        for w in (self.key_hole, self.key_side, self.key_pos):
            w.setEnabled(m == "portachiavi")

    def _toggle_dims(self, on: bool):
        self.viewer.show_dimensions = on
        self.viewer.update()

    def schedule_update(self, reset_camera: bool = False):
        self._reset_camera = self._reset_camera or reset_camera
        self._timer.start()

    def update_preview(self):
        name = self.current_name()
        self.model = None
        if not name:
            self.info.setText("Scrivi almeno un nome.")
            self.viewer.clear()
            return
        try:
            self.model = build_tag(self.params_for(name))
        except Exception as e:  # mostra l'errore invece di chiudersi
            self.info.setText(f"<span style='color:#b00'>Errore: {e}</span>")
            self.viewer.clear()
            return

        p = self.model.params
        parts = [(*mesh_arrays(man), color)
                 for man, color in ((self.model.base, p.base_color), (self.model.text, p.text_color))]
        self.viewer.set_parts(parts, reset_camera=self._reset_camera)
        self._reset_camera = False

        minx, miny, maxx, maxy = self.model.base2d.bounds
        h = p.base_thickness + p.text_thickness
        g = filament_grams(self.model, self.material.currentText())
        text = f"<b>{name}</b>: {maxx - minx:.1f} × {maxy - miny:.1f} × {h:.1f} mm<br>~{g:.1f} g di {self.material.currentText()} (pieno)"
        for w in self.model.warnings:
            text += f"<br><span style='color:#a60'>⚠ {w}</span>"
        self.info.setText(text)


    # --- esportazione ---
    def export_one(self, kind: str):
        if self.model is None:
            return
        name = self.model.params.name
        filt = "STL (*.stl)" if kind == "stl" else "3MF (*.3mf)"
        path, _ = QFileDialog.getSaveFileName(self, "Esporta", f"{safe_filename(name)}.{kind}", filt)
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        try:
            (write_stl if kind == "stl" else write_3mf)(self.model, path)
        except Exception as e:
            QMessageBox.critical(self, "Esportazione non riuscita", str(e))
            return
        self.statusBar().showMessage(f"Salvato {path}", 5000)

    def export_all(self):
        names = self.name_lines()
        if not names:
            return
        folder = QFileDialog.getExistingDirectory(self, "Cartella dove salvare i file")
        if not folder:
            return
        errors = []
        for n in names:
            try:
                model = build_tag(self.params_for(n))
                stem = Path(folder) / safe_filename(n)
                write_stl(model, stem.with_suffix(".stl"))
                write_3mf(model, stem.with_suffix(".3mf"))
            except Exception as e:
                errors.append(f"{n}: {e}")
        if errors:
            QMessageBox.warning(self, "Alcuni nomi non sono riusciti", "\n".join(errors))
        self.statusBar().showMessage(f"Salvati {len(names) - len(errors)} nomi in {folder}", 6000)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RimTag")
    try:
        win = MainWindow()
    except Exception:
        traceback.print_exc()
        return 1
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
