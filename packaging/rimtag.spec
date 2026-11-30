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
# --- Linux: niente librerie di sistema nel pacchetto -------------------------
# PyInstaller copia anche GTK, GLib, fontconfig, X11, libstdc++… della macchina
# di build (Ubuntu 22.04). Su distribuzioni più nuove (es. Fedora 45) si
# mescolano con quelle del sistema e il programma può chiudersi di colpo,
# soprattutto aprendo le finestre dei file. Ogni desktop Linux le ha già: si
# usano quelle. Il tema GTK di Qt non serve: le finestre dei file passano dal
# portale del desktop (xdgdesktopportal).
if sys.platform.startswith("linux"):
    import re

    SYSTEM_LIBS = re.compile(
        r"^lib(stdc\+\+|gcc_s|glib-2|gio-2|gobject-2|gmodule-2|gthread-2|gtk-3|gdk-3|gdk_pixbuf|atk|atspi"
        r"|cairo|pango|harfbuzz|fontconfig|freetype|png16|z\.so|X[A-Za-z0-9-]*\.so|xcb|xkbcommon|dbus|systemd"
        r"|ffi|epoxy|pixman|fribidi|thai|datrie|graphite2|expat|uuid|blkid|mount|selinux|pcre|bsd\.|md\."
        r"|gcrypt|gpg-error|lz4|lzma|zstd|bz2|brotli|jpeg|cap\.|krb5|k5crypto|gssapi|com_err|keyutils"
        r"|tinfo|readline|EGL|GL[A-Za-z]*\.so|drm|gbm|wayland"
        r"|glycin|cloudproviders|tinysparql|json-glib|xml2|seccomp)"
    )
    UNUSED_QT_PLUGINS = re.compile(
        r"plugins/(platformthemes/libqgtk3|platforms/lib(qeglfs|qlinuxfb|qminimalegl|qvnc|qvkkhrdisplay)"
        r"|egldeviceintegrations/)"
    )

    def _keep(entry):
        dest = entry[0].replace("\\", "/")
        return not SYSTEM_LIBS.match(Path(dest).name) and not UNUSED_QT_PLUGINS.search(dest)

    a.binaries = [b for b in a.binaries if _keep(b)]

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
