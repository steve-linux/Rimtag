# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Ricetta PyInstaller: dalla cartella del progetto
#   pyinstaller packaging/rimtag.spec --noconfirm
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent

# moduli Qt non usati: tolgono centinaia di MB
QT_EXCLUDES = [
    f"PySide6.{m}" for m in (
        "QtWebEngineCore", "QtWebEngineWidgets", "QtWebEngineQuick", "QtWebChannel", "QtWebSockets",
        "QtQuick", "QtQuick3D", "QtQuickWidgets", "QtQml", "QtQuickControls2",
        "Qt3DCore", "Qt3DRender", "Qt3DInput", "Qt3DLogic", "Qt3DAnimation", "Qt3DExtras",
        "QtMultimedia", "QtMultimediaWidgets", "QtCharts", "QtDataVisualization", "QtGraphs",
        "QtPdf", "QtPdfWidgets", "QtBluetooth", "QtNfc", "QtPositioning", "QtLocation",
        "QtSensors", "QtSerialPort", "QtSerialBus", "QtSql", "QtTest", "QtDesigner",
        "QtHelp", "QtRemoteObjects", "QtScxml", "QtSpatialAudio", "QtTextToSpeech",
        "QtNetworkAuth", "QtHttpServer", "QtSvgWidgets", "QtUiTools", "QtXml",
    )
]
EXCLUDES = QT_EXCLUDES + [
    "tkinter", "matplotlib", "vtk", "vtkmodules", "pyvista", "pyvistaqt", "OpenGL", "PIL", "IPython", "jupyter", "notebook", "pytest", "trimesh",
    "trame", "trame_client", "trame_server", "trame_vtk", "trame_vuetify", "panel", "ipywidgets",
]

a = Analysis(
    [str(ROOT / "packaging" / "rimtag_main.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "rimtag" / "fonts"), "rimtag/fonts"), (str(ROOT / "LICENSE"), ".")],
    hiddenimports=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RimTag",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="RimTag", upx=False)
