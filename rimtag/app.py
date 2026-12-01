# SPDX-License-Identifier: GPL-3.0-or-later
"""Finestra principale di RimTag."""

from __future__ import annotations

import random
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QSlider, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
)

from . import __version__
from . import theme
from .cli import safe_filename
from .export import arrange, write_3mf, write_plate_3mf, write_plate_stl, write_stl
from .laser import write_dxf, write_laser, write_svg
from .project import load_project, save_project
from .tag import (
    DENSITY, DESCENDER_MODES, KEY_SIDES, MEDALS, MOUNTS, NAME_SHAPES, PATTERNS, SHAPES, TEXT_STYLES,
    TagParams, build_tag, filament_cost, filament_grams, mesh_arrays,
)
from .text2d import FONTS, register_font
from .logo import LOGO_FORMATS
from .viewer import GRID_STEP, MeshViewer

SHAPE_LABELS = {
    "nome": "Contorno del nome",
    "logo": "Logo da immagine",
    "targhetta": "Targhetta rettangolare",
    "tondo": "Medaglietta tonda",
    "ovale": "Medaglietta ovale",
    "cuore": "Cuore",
    "osso": "Osso",
    "gatto": "Gatto",
    "orsetto": "Orsetto",
    "albero": "Albero di Natale",
    "bastoncino": "Bastoncino di zucchero",
}

STYLE_LABELS = {
    "rilievo": "In rilievo",
    "intarsio": "A filo, secondo colore",
    "incisa": "Incisa",
}

PATTERN_LABELS = {
    "nessuno": "Nessuno",
    "puntini": "Puntini",
    "quadretti": "Quadretti",
    "strisce": "Strisce",
}

UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4}

# colori per «Casuale»: coppie base / scritta che si leggono bene
RANDOM_COLORS = [
    ("#1f2a44", "#f5f5f0"), ("#c0392b", "#ffffff"), ("#f2c14e", "#1b1b1b"), ("#2e7d32", "#f5f5f0"),
    ("#e84a8a", "#ffffff"), ("#111111", "#e0b04f"), ("#ffffff", "#1f2a44"), ("#3a86ff", "#ffffff"),
]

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
        self._theme = "chiaro"

        # --- colonna dei comandi ---
        self.names = QPlainTextEdit("Stefano\nAnna Maria\nLuca")
        self.names.setPlaceholderText("Un nome per riga")
        self.names.setFixedHeight(110)
        self.name_list = QListWidget()
        self.name_list.setFixedHeight(90)

        self.font_box = QComboBox()
        self.font_box.addItems(list(FONTS))
        self.font_file_btn = QPushButton("Font dal computer…")
        self.font_file_btn.setToolTip("Usa un font TTF/OTF installato sul PC (es. Arial Rounded su Windows).\n"
                                      "Il font non viene copiato: il progetto ricorda dov'è il file.")
        self.font_file_btn.clicked.connect(self.pick_font)
        self.shape_box = QComboBox()
        for s in SHAPES:
            self.shape_box.addItem(SHAPE_LABELS[s], s)
        self.mount_box = QComboBox()
        for m in MOUNTS:
            self.mount_box.addItem(MOUNT_LABELS[m], m)

        d = TagParams()
        self.cap = _spin(d.cap_height, 5, 40, 0.5)
        self.shape_h = _spin(d.shape_height, 40, 150, 1)
        self.flat = QCheckBox("Lettere piatte, senza bordo")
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
        self.price = _spin(20.0, 0, 200, 1, suffix=" €/kg", decimals=0)
        self.style_box = QComboBox()
        for st in TEXT_STYLES:
            self.style_box.addItem(STYLE_LABELS[st], st)
        self.style_box.setToolTip("A filo: la scritta entra nella base, nel secondo colore. Incisa: scavata, un colore.")
        self.pattern_box = QComboBox()
        for pt in PATTERNS:
            self.pattern_box.addItem(PATTERN_LABELS[pt], pt)
        self.pattern_size = _spin(d.pattern_size, 2, 10, 0.5)
        self.nfc = QCheckBox("Tasca nascosta per tag NFC")
        self.nfc.setToolTip("Una cavità chiusa dentro la base: si mette in pausa la stampa e si inserisce il tag")
        self.nfc_d = _spin(d.nfc_diameter, 10, 40, 0.5)
        self.nfc_t = _spin(d.nfc_thickness, 0.3, 3, 0.1)
        self.logo_path = ""
        self.logo_btn = QPushButton("Scegli immagine…")
        self.logo_btn.setToolTip("SVG, PNG (meglio con lo sfondo trasparente), JPG…")
        self.logo_btn.clicked.connect(self.pick_logo)
        self.logo_label = QLabel("nessuna immagine")
        self.logo_label.setWordWrap(True)
        self.logo_size = _spin(d.logo_size, 10, 150, 1)
        self.logo_thr = _spin(0, 0, 255, 5, suffix="", decimals=0)
        self.logo_thr.setSpecialValueText("automatica")
        self.logo_thr.setToolTip("Sotto questa luminosità un pixel fa parte del logo (0 = scelta da sola)")
        self.logo_inv = QCheckBox("Inverti (logo chiaro su fondo scuro)")
        self.logo_name = QCheckBox("Nome sotto il logo")
        self.kerf = _spin(0.0, 0, 1, 0.05, decimals=2)
        self.kerf.setToolTip("Larghezza del taglio del laser: il pezzo viene allargato di metà kerf\n"
                             "per uscire della misura giusta (CO2 tipico 0,1–0,2 mm, diodo 0,05–0,1 mm)")
        self.engrave = QCheckBox("Incidi la scritta")
        self.engrave.setChecked(True)
        self.plate_w = _spin(256, 100, 500, 1, decimals=0)
        self.plate_d = _spin(256, 100, 500, 1, decimals=0)

        form = QFormLayout()
        form.addRow("Forma", self.shape_box)
        form.addRow("Altezza forma", self.shape_h)
        form.addRow("Font", self.font_box)
        form.addRow("", self.font_file_btn)
        form.addRow("Altezza maiuscole", self.cap)
        form.addRow("", self.flat)
        form.addRow("", self.upper)
        form.addRow("Ingrossa lettere", self.bold)
        form.addRow("Stile scritta", self.style_box)
        form.addRow("Rilievo / profondità", self.text_t)
        form.addRow("Spessore base", self.base_t)
        form.addRow("Bordo attorno", self.border)
        form.addRow("Motivo sulla faccia", self.pattern_box)
        form.addRow("Passo del motivo", self.pattern_size)
        form.addRow("", self.nfc)
        form.addRow("Diametro tag NFC", self.nfc_d)
        form.addRow("Spessore tag NFC", self.nfc_t)
        text_group = QGroupBox("Scritta e forma")
        text_group.setLayout(form)

        lform = QFormLayout()
        lrow = QHBoxLayout()
        lrow.addWidget(self.logo_btn)
        lrow.addWidget(self.logo_label, 1)
        lform.addRow(lrow)
        lform.addRow("Larghezza logo", self.logo_size)
        lform.addRow("Soglia", self.logo_thr)
        lform.addRow("", self.logo_inv)
        lform.addRow("", self.logo_name)
        self.logo_group = QGroupBox("Logo")
        self.logo_group.setLayout(lform)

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
        cform.addRow("Prezzo filamento", self.price)
        prow = QHBoxLayout()
        prow.addWidget(self.plate_w)
        prow.addWidget(QLabel("×"))
        prow.addWidget(self.plate_d)
        cform.addRow("Piatto / piano laser", prow)
        cform.addRow("Kerf del laser", self.kerf)
        cform.addRow("", self.engrave)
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
        self.btn_all = QPushButton("Esporta tutti i nomi (un file per nome)…")
        self.btn_laser = QPushButton("Esporta per taglio laser (SVG/DXF)…")
        self.btn_laser.setToolTip("Contorno da tagliare (rosso) e scritta da incidere (nero/blu), in millimetri")
        self.btn_laser.clicked.connect(self.export_laser)
        self.btn_plate = QPushButton("Sistema tutti i nomi sul piatto…")
        self.btn_plate.setToolTip("Un solo 3MF e STL con tutti i nomi disposti sul piatto (più SVG e DXF per il laser);\n"
                                  "se non ci stanno, più piatti")
        self.btn_stl.clicked.connect(lambda: self.export_one("stl"))
        self.btn_3mf.clicked.connect(lambda: self.export_one("3mf"))
        self.btn_all.clicked.connect(self.export_all)
        self.btn_plate.clicked.connect(self.export_plate)
        self.btn_save = QPushButton("Salva progetto…")
        self.btn_open = QPushButton("Apri progetto…")
        self.btn_random = QPushButton("Casuale")
        self.btn_random.setToolTip("Prova a caso font, colori, stile e motivo")
        self.btn_save.clicked.connect(self.save_project)
        self.btn_open.clicked.connect(self.open_project)
        self.btn_random.clicked.connect(self.randomize)

        left = QVBoxLayout()
        top = QHBoxLayout()
        top.addWidget(self.btn_open)
        top.addWidget(self.btn_save)
        top.addWidget(self.btn_random)
        left.addLayout(top)
        left.addWidget(QLabel("<b>Nomi</b> (uno per riga)"))
        left.addWidget(self.names)
        left.addWidget(QLabel("Anteprima di:"))
        left.addWidget(self.name_list)
        left.addWidget(text_group)
        left.addWidget(self.logo_group)
        left.addWidget(mount_group)
        left.addWidget(color_group)
        left.addWidget(self.info)
        left.addWidget(self.show_dims)
        left.addStretch()
        left.addWidget(self.btn_stl)
        left.addWidget(self.btn_3mf)
        left.addWidget(self.btn_laser)
        left.addWidget(self.btn_all)
        left.addWidget(self.btn_plate)
        left_w = QWidget()
        left_w.setLayout(left)
        # i comandi scorrono: così la finestra non chiede più spazio dello
        # schermo e si può massimizzare anche su schermi bassi
        left_scroll = QScrollArea()
        left_scroll.setWidget(left_w)
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.setFrameShape(QScrollArea.NoFrame)
        left_scroll.setMinimumWidth(360)
        left_scroll.setMaximumWidth(470)
        # se manca spazio la casella va sotto la sua etichetta
        for fl in (form, mform, cform, lform):
            fl.setRowWrapPolicy(QFormLayout.WrapLongRows)
        # le tendine non allargano la colonna oltre lo spazio disponibile
        for box in left_w.findChildren(QComboBox):
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(10)

        # --- anteprima 3D ---
        self.viewer = MeshViewer(self)
        self.viewer.setToolTip("Sinistro: ruota · Destro: sposta · Rotella: zoom · Doppio clic: vista iniziale")

        bar = QHBoxLayout()
        for label, slot in (("Vista iniziale", self.viewer.reset_view), ("Dall'alto", self.viewer.view_top),
                            ("Di lato", self.viewer.view_side)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addSpacing(16)
        self.section = QCheckBox("Sezione")
        self.section.setToolTip("Taglia il pezzo con un piano verticale per vedere l'interno (es. la tasca NFC)")
        self.section_axis = QComboBox()
        self.section_axis.addItem("lungo la larghezza", "x")
        self.section_axis.addItem("lungo la profondità", "y")
        self.section_slider = QSlider(Qt.Horizontal)
        self.section_slider.setRange(0, 1000)
        self.section_slider.setValue(500)
        self.section_slider.setMinimumWidth(160)
        for w_ in (self.section_axis, self.section_slider):
            w_.setEnabled(False)
        self.section.toggled.connect(lambda _=None: self._section_changed(reframe=True))
        self.section_axis.currentIndexChanged.connect(lambda _=None: self._section_changed(reframe=True))
        self.section_slider.valueChanged.connect(lambda _=None: self._section_changed())
        bar.addWidget(self.section)
        bar.addWidget(self.section_axis)
        bar.addWidget(self.section_slider, 1)
        bar.addStretch()
        bar.addWidget(QLabel("Unità"))
        self.unit_box = QComboBox()
        self.unit_box.addItems(list(UNITS))
        self.unit_box.currentTextChanged.connect(self._unit_changed)
        bar.addWidget(self.unit_box)
        bar.addSpacing(12)
        self.grid_box = QCheckBox("Griglia")
        self.grid_box.setToolTip(f"Piano a quadretti sotto il pezzo: un quadretto = {GRID_STEP:g} mm")
        bar.addWidget(self.grid_box)
        bar.addSpacing(12)
        bar.addWidget(QLabel("Tema"))
        self.theme_box = QComboBox()
        for m in theme.MODES:
            self.theme_box.addItem(theme.MODE_LABELS[m], m)
        self.theme_box.setToolTip("Chiaro, scuro o come il sistema (Automatico)")
        bar.addWidget(self.theme_box)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.addLayout(bar)
        right.addWidget(self.viewer, 1)
        right_w = QWidget()
        right_w.setLayout(right)

        split = QSplitter()
        split.addWidget(left_scroll)
        split.addWidget(right_w)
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
        for w in (self.style_box, self.pattern_box):
            w.currentIndexChanged.connect(lambda _=None: (self._mount_changed(), self.schedule_update()))
        self.nfc.toggled.connect(lambda _=None: (self._mount_changed(), self.schedule_update()))
        self.logo_inv.toggled.connect(lambda _=None: self.schedule_update())
        self.logo_name.toggled.connect(lambda _=None: (self._mount_changed(), self.schedule_update(reset_camera=True)))
        for w in (self.font_box, self.mount_box, self.shape_box):
            w.currentIndexChanged.connect(lambda _=None: self.schedule_update(reset_camera=True))
        self.material.currentIndexChanged.connect(lambda _=None: self.schedule_update())
        for s in (self.cap, self.text_t, self.base_t, self.border, self.glass, self.slot_depth, self.stem, self.hook_len, self.shape_h, self.bold,
                  self.key_hole, self.key_pos, self.pattern_size, self.nfc_d, self.nfc_t, self.price,
                  self.logo_size, self.logo_thr):
            s.valueChanged.connect(lambda _=None: self.schedule_update())
        self.mount_box.currentIndexChanged.connect(self._mount_changed)
        self.shape_box.currentIndexChanged.connect(self._mount_changed)

        self._reset_camera = True
        self._names_changed()
        self._mount_changed()

        # tema e griglia: preferenze del programma, ricordate tra un avvio e l'altro
        self.settings = QSettings("RimTag", "RimTag")
        self._theme = "chiaro"
        mode = str(self.settings.value("tema", "automatico"))
        i = self.theme_box.findData(mode)
        self.theme_box.setCurrentIndex(i if i >= 0 else 0)
        grid_on = str(self.settings.value("griglia", "true")).lower() in ("true", "1")
        self.grid_box.setChecked(grid_on)
        self.viewer.set_grid(grid_on)
        self._apply_theme()
        self.theme_box.currentIndexChanged.connect(lambda _=None: self._theme_changed())
        self.grid_box.toggled.connect(self._grid_changed)
        try:  # il sistema passa da chiaro a scuro (vale con «Automatico»)
            QApplication.instance().styleHints().colorSchemeChanged.connect(lambda _=None: self._apply_theme())
        except AttributeError:
            pass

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
            flat=self.flat.isChecked() and self.shape_box.currentData() in ("nome", "logo"),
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
            text_style=self.style_box.currentData(),
            pattern=self.pattern_box.currentData(),
            pattern_size=self.pattern_size.value(),
            nfc=self.nfc.isChecked(),
            logo_path=self.logo_path,
            logo_size=self.logo_size.value(),
            logo_threshold=self.logo_thr.value(),
            logo_invert=self.logo_inv.isChecked(),
            logo_with_name=self.logo_name.isChecked(),
            nfc_diameter=self.nfc_d.value(),
            nfc_thickness=self.nfc_t.value(),
            base_color=self.base_color.color,
            text_color=self.text_color.color,
        )

    def current_name(self) -> str | None:
        item = self.name_list.currentItem()
        if item:
            return item.text()
        # il logo da solo non ha bisogno di un nome
        if self.shape_box.currentData() == "logo" and not self.logo_name.isChecked():
            return "logo"
        return None

    def pick_font(self):
        path, _ = QFileDialog.getOpenFileName(self, "Scegli un font", "", "Font (*.ttf *.otf *.ttc)")
        if not path:
            return
        try:
            name = register_font(path)
        except ValueError as e:
            QMessageBox.warning(self, "Font non usabile", str(e))
            return
        if self.font_box.findText(name) < 0:
            self.font_box.addItem(name)
        self.font_box.setCurrentText(name)

    def pick_logo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Scegli il logo", "", LOGO_FORMATS)
        if path:
            self.set_logo(path)

    def set_logo(self, path: str):
        self.logo_path = path
        self.logo_label.setText(Path(path).name if path else "nessuna immagine")
        self.logo_label.setToolTip(path)
        self.schedule_update(reset_camera=True)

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
        flat = shape in ("nome", "logo") and self.flat.isChecked()
        self.flat.setEnabled(shape in ("nome", "logo"))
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
        self.logo_group.setVisible(shape == "logo")
        self.cap.setEnabled(free and (shape != "logo" or self.logo_name.isChecked()))
        faced = shape == "targhetta" or shape in MEDALS
        self.pattern_box.setEnabled(faced)
        self.pattern_size.setEnabled(faced and self.pattern_box.currentData() != "nessuno")
        self.style_box.setEnabled(not flat)
        self.nfc_d.setEnabled(self.nfc.isChecked())
        self.nfc_t.setEnabled(self.nfc.isChecked())
        self.text_color.setEnabled(not flat and self.style_box.currentData() != "incisa")

    def _section_changed(self, reframe: bool = False):
        on = self.section.isChecked()
        self.section_axis.setEnabled(on)
        self.section_slider.setEnabled(on)
        self.viewer.set_section(on, self.section_axis.currentData(), self.section_slider.value() / 1000)
        if on and reframe:
            self.viewer.view_section()

    def _apply_theme(self):
        app = QApplication.instance()
        if app is None:
            return
        self._theme = theme.apply(app, self.theme_box.currentData())
        self.viewer.set_theme(self._theme)
        if getattr(self, "model", None) is not None:
            self.schedule_update()  # ricolora gli avvisi

    def _theme_changed(self):
        self.settings.setValue("tema", self.theme_box.currentData())
        self._apply_theme()

    def _grid_changed(self, on: bool):
        self.settings.setValue("griglia", on)
        self.viewer.set_grid(on)

    def _unit_changed(self, unit: str):
        self.viewer.unit = (unit, UNITS[unit])
        self.viewer.update()
        self.schedule_update()

    # --- progetto ---
    def _extra(self) -> dict:
        return {"materiale": self.material.currentText(), "prezzo": self.price.value(),
                "kerf": self.kerf.value(), "incidi": self.engrave.isChecked(),
                "unita": self.unit_box.currentText(), "piatto": [self.plate_w.value(), self.plate_d.value()]}

    def save_project(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salva progetto", "progetto.rimtag", "Progetto RimTag (*.rimtag)")
        if not path:
            return
        if not path.endswith(".rimtag"):
            path += ".rimtag"
        names = self.name_lines()
        try:
            save_project(path, names, self.params_for(names[0] if names else "Nome"), self._extra())
        except Exception as e:
            QMessageBox.critical(self, "Salvataggio non riuscito", str(e))
            return
        self.statusBar().showMessage(f"Progetto salvato in {path}", 5000)

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Apri progetto", "", "Progetto RimTag (*.rimtag)")
        if not path:
            return
        try:
            names, p, extra = load_project(path)
        except Exception as e:
            QMessageBox.critical(self, "Apertura non riuscita", str(e))
            return
        self.apply_params(p)
        if names:
            self.names.setPlainText("\n".join(names))
        if extra.get("avviso"):
            QMessageBox.information(self, "Progetto aperto", extra["avviso"])
        if extra.get("materiale") in DENSITY:
            self.material.setCurrentText(extra["materiale"])
        if "kerf" in extra:
            self.kerf.setValue(float(extra["kerf"]))
        if "incidi" in extra:
            self.engrave.setChecked(bool(extra["incidi"]))
        if "prezzo" in extra:
            self.price.setValue(float(extra["prezzo"]))
        if extra.get("unita") in UNITS:
            self.unit_box.setCurrentText(extra["unita"])
        if isinstance(extra.get("piatto"), list) and len(extra["piatto"]) == 2:
            self.plate_w.setValue(float(extra["piatto"][0]))
            self.plate_d.setValue(float(extra["piatto"][1]))
        self.statusBar().showMessage(f"Aperto {path}", 5000)

    def apply_params(self, p: TagParams):
        """Riporta nella finestra tutte le impostazioni di `p` (tranne il nome)."""
        def combo(box, value):
            i = box.findData(value)
            if i >= 0:
                box.setCurrentIndex(i)
        if self.font_box.findText(p.font) < 0:  # font dal computer appena registrato
            self.font_box.addItem(p.font)
        self.font_box.setCurrentText(p.font)
        combo(self.shape_box, p.shape)
        combo(self.mount_box, p.mount)
        combo(self.descender_box, p.descender)
        combo(self.key_side, p.key_side)
        combo(self.style_box, p.text_style)
        combo(self.pattern_box, p.pattern)
        for spin, value in ((self.cap, p.cap_height), (self.text_t, p.text_thickness), (self.base_t, p.base_thickness),
                            (self.border, p.border), (self.bold, p.bold), (self.shape_h, p.shape_height),
                            (self.glass, p.glass_thickness), (self.slot_depth, p.slot_depth),
                            (self.stem, p.stem_diameter), (self.hook_len, p.hook_length),
                            (self.key_hole, p.key_hole), (self.key_pos, p.key_pos),
                            (self.pattern_size, p.pattern_size), (self.nfc_d, p.nfc_diameter),
                            (self.nfc_t, p.nfc_thickness)):
            spin.setValue(value)
        self.logo_size.setValue(p.logo_size)
        self.logo_thr.setValue(p.logo_threshold)
        self.logo_inv.setChecked(p.logo_invert)
        self.logo_name.setChecked(p.logo_with_name)
        self.set_logo(p.logo_path)
        self.upper.setChecked(p.uppercase)
        self.flat.setChecked(p.flat)
        self.nfc.setChecked(p.nfc)
        self.base_color.set_color(p.base_color)
        self.text_color.set_color(p.text_color)
        self._mount_changed()
        self.schedule_update(reset_camera=True)

    def randomize(self):
        """Prova a caso font, colori, stile della scritta e (se c'è la faccia) motivo."""
        self.font_box.setCurrentText(random.choice(list(FONTS)))
        base, text = random.choice(RANDOM_COLORS)
        self.base_color.set_color(base)
        self.text_color.set_color(text)
        if self.style_box.isEnabled():
            self.style_box.setCurrentIndex(random.randrange(2))  # rilievo o a filo: il nome resta a colori
        if self.pattern_box.isEnabled():
            self.pattern_box.setCurrentIndex(random.randrange(len(PATTERNS)))
        self.schedule_update(reset_camera=True)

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
            color = theme.MESSAGE_COLORS[self._theme]["error"]
            self.info.setText(f"<span style='color:{color}'>Errore: {e}</span>")
            self.viewer.clear()
            return

        p = self.model.params
        parts = [(*mesh_arrays(man), color)
                 for man, color in ((self.model.base, p.base_color), (self.model.text, p.text_color))]
        self.viewer.set_parts(parts, reset_camera=self._reset_camera)
        self._reset_camera = False

        minx, miny, maxx, maxy = self.model.base2d.bounds
        raised = p.text_thickness if p.text_style == "rilievo" and not self.model.text.is_empty() else 0.0
        h = p.base_thickness + raised
        g = filament_grams(self.model, self.material.currentText())
        cost = filament_cost(g, self.price.value())
        fl = self.viewer.format_length
        text = (f"<b>{name}</b>: {fl(maxx - minx)} × {fl(maxy - miny)} × {fl(h)}<br>"
                f"~{g:.1f} g di {self.material.currentText()} (pieno), circa {cost:.2f} €")
        for w in self.model.warnings:
            text += f"<br><span style='color:{theme.MESSAGE_COLORS[self._theme]['warning']}'>⚠ {w}</span>"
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

    def export_plate(self):
        names = self.name_lines()
        if not names:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Sistema sul piatto", "piatto.3mf", "3MF (*.3mf)")
        if not path:
            return
        stem = Path(path).with_suffix("")
        models, errors = [], []
        for n in names:
            try:
                models.append(build_tag(self.params_for(n)))
            except Exception as e:
                errors.append(f"{n}: {e}")
        plates = arrange(models, self.plate_w.value(), self.plate_d.value()) if models else []
        written = []
        for i, items in enumerate(plates, 1):
            out = stem if len(plates) == 1 else Path(f"{stem}_{i}")
            write_plate_3mf(items, out.with_suffix(".3mf"))
            write_plate_stl(items, out.with_suffix(".stl"))
            # stesso piano anche per il laser
            sheet = (self.plate_w.value(), self.plate_d.value())
            write_svg(items, out.with_suffix(".svg"), self.kerf.value(), self.engrave.isChecked(), sheet)
            write_dxf(items, out.with_suffix(".dxf"), self.kerf.value(), self.engrave.isChecked())
            written.append(out.with_suffix(".3mf").name)
        if errors:
            QMessageBox.warning(self, "Alcuni nomi non sono riusciti", "\n".join(errors))
        if written:
            what = "1 piatto" if len(written) == 1 else f"{len(written)} piatti"
            self.statusBar().showMessage(f"{len(models)} nomi su {what}: {', '.join(written)}", 8000)

    def export_laser(self):
        if self.model is None:
            return
        name = safe_filename(self.model.params.name)
        path, filt = QFileDialog.getSaveFileName(self, "Esporta per taglio laser", f"{name}.svg",
                                                 "SVG (*.svg);;DXF (*.dxf)")
        if not path:
            return
        ext = ".dxf" if "dxf" in filt.lower() and not path.lower().endswith(".svg") else ".svg"
        if not path.lower().endswith((".svg", ".dxf")):
            path += ext
        try:
            write_laser(self.model, path, self.kerf.value(), self.engrave.isChecked())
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


def _setup_crash_log(app: QApplication) -> tuple[Path, str | None]:
    """Registro dei crash.

    - errori Python non gestiti: scritti nel registro e mostrati in un
      messaggio, il programma resta aperto;
    - crash nativi (Qt, OpenGL, geometria): faulthandler li scrive nel
      registro prima che il processo muoia; al riavvio si avvisa l'utente.
    Restituisce il percorso del registro e, se c'era, il crash precedente.
    """
    import faulthandler

    from PySide6.QtCore import QStandardPaths

    folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation) or Path.home() / ".rimtag")
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "crash.log"
    previous = None
    if log.exists() and log.stat().st_size > 0:
        old = folder / "crash-precedente.log"
        log.replace(old)
        previous = str(old)
    fh = open(log, "w", encoding="utf-8")
    faulthandler.enable(fh, all_threads=True)
    app._crash_fh = fh  # resta aperto per tutta la vita del programma

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        fh.write(text + "\n")
        fh.flush()
        sys.__stderr__ and sys.__stderr__.write(text)
        QMessageBox.critical(None, "RimTag: errore",
                             f"Si è verificato un errore, ma RimTag resta aperto.\n\n{exc}\n\n"
                             f"Dettagli nel registro:\n{log}")

    sys.excepthook = hook
    return log, previous


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RimTag")
    log, previous = _setup_crash_log(app)
    try:
        win = MainWindow()
    except Exception:
        traceback.print_exc()
        return 1
    win.show()
    if previous:
        # avviso dopo l'apertura della finestra, senza bloccare l'avvio
        box = QMessageBox(QMessageBox.Information, "RimTag si era chiuso",
                          "L'ultima volta RimTag si è chiuso per un errore.\n"
                          f"I dettagli sono in:\n{previous}\n\n"
                          "Se succede ancora, manda questo file a chi sviluppa RimTag.",
                          QMessageBox.Ok, win)
        QTimer.singleShot(300, box.open)
    code = app.exec()
    # chiusura normale: il registro vuoto non serve
    app._crash_fh.close()
    if log.exists() and log.stat().st_size == 0:
        log.unlink()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
