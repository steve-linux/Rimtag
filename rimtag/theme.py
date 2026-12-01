# SPDX-License-Identifier: GPL-3.0-or-later
"""Tema chiaro o scuro della finestra.

Il tema scuro usa lo stile Fusion di Qt con una tavolozza scura: così è uguale
su Windows e su Linux, qualunque sia il tema del desktop. Il tema chiaro
rimette lo stile e i colori originali del sistema. «Automatico» segue
l'impostazione chiaro/scuro del sistema operativo.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

MODES = ("automatico", "chiaro", "scuro")
MODE_LABELS = {"automatico": "Automatico", "chiaro": "Chiaro", "scuro": "Scuro"}

# colori dell'interfaccia scura
_DARK = {
    QPalette.Window: "#2a2c31",
    QPalette.WindowText: "#e8e9ec",
    QPalette.Base: "#1c1d21",
    QPalette.AlternateBase: "#25272b",
    QPalette.ToolTipBase: "#2f3136",
    QPalette.ToolTipText: "#e8e9ec",
    QPalette.PlaceholderText: "#7d828c",
    QPalette.Text: "#e8e9ec",
    QPalette.Button: "#373a40",
    QPalette.ButtonText: "#e8e9ec",
    QPalette.BrightText: "#ff6b6b",
    QPalette.Link: "#7fb2ff",
    QPalette.LinkVisited: "#b894ff",
    QPalette.Highlight: "#d6404e",
    QPalette.HighlightedText: "#ffffff",
    QPalette.Light: "#4a4e56",
    QPalette.Midlight: "#41444b",
    QPalette.Mid: "#2f3237",
    QPalette.Dark: "#151618",
    QPalette.Shadow: "#000000",
}
_DISABLED = {
    QPalette.WindowText: "#70747c",
    QPalette.Text: "#70747c",
    QPalette.ButtonText: "#70747c",
    QPalette.Base: "#202125",
    QPalette.Button: "#28292d",
    QPalette.Highlight: "#4a4d54",
}

# colori dei messaggi sotto l'anteprima (errori e avvisi)
MESSAGE_COLORS = {"chiaro": {"error": "#b00", "warning": "#a60"},
                  "scuro": {"error": "#ff7b7b", "warning": "#f0b44c"}}

_original: tuple[str, QPalette] | None = None


def dark_palette() -> QPalette:
    pal = QPalette()
    for role, color in _DARK.items():
        pal.setColor(QPalette.All, role, QColor(color))
    for role, color in _DISABLED.items():
        pal.setColor(QPalette.Disabled, role, QColor(color))
    return pal


def system_is_dark(app: QApplication) -> bool:
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # Qt più vecchio di 6.5
        return app.palette().color(QPalette.Window).lightness() < 128


def resolve(app: QApplication, mode: str) -> str:
    """Il tema da usare davvero: «chiaro» o «scuro»."""
    if mode == "automatico":
        return "scuro" if system_is_dark(app) else "chiaro"
    return mode if mode in ("chiaro", "scuro") else "chiaro"


def apply(app: QApplication, mode: str) -> str:
    """Applica il tema e restituisce quello effettivo («chiaro» o «scuro»)."""
    global _original
    if _original is None:
        _original = (app.style().name(), QPalette(app.palette()))
    effective = resolve(app, mode)
    if effective == "scuro":
        app.setStyle("Fusion")
        app.setPalette(dark_palette())
    else:
        style, palette = _original
        if palette.color(QPalette.Window).lightness() >= 128:
            app.setStyle(style)
            app.setPalette(palette)
        else:
            # il sistema è scuro ma si vuole il chiaro: Fusion con i suoi colori chiari
            app.setStyle("Fusion")
            app.setPalette(QStyleFactory.create("Fusion").standardPalette())
    return effective
