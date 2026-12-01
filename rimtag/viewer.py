# SPDX-License-Identifier: GPL-3.0-or-later
"""Anteprima 3D leggera con le classi OpenGL di Qt (al posto di VTK, che pesa
centinaia di MB). Gli shader sono scritti in modo da funzionare sia con
OpenGL desktop (Windows, X11) sia con OpenGL ES (Wayland, alcune schede).

Mouse: tasto sinistro ruota, destro o centrale sposta, rotella ingrandisce,
doppio clic rimette la vista iniziale.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMatrix4x4, QPainter, QPen, QVector3D
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram
from PySide6.QtOpenGLWidgets import QOpenGLWidget

# costanti OpenGL (evitano la dipendenza da PyOpenGL)
GL_COLOR_BUFFER_BIT = 0x4000
GL_DEPTH_BUFFER_BIT = 0x0100
GL_DEPTH_TEST = 0x0B71
GL_TRIANGLES = 0x0004
GL_FLOAT = 0x1406
GL_LINES = 0x0001

# colori dell'anteprima per i due temi: sfondo, griglia fine, griglia ogni
# 5 righe, linee e riquadri delle quote
THEMES = {
    "chiaro": dict(bg="#eceef1", minor="#d8dce3", major="#bcc2cc", dim_line=(90, 90, 95),
                   label_bg=(255, 255, 255, 235), label_border=(120, 120, 125), label_text=(40, 40, 45)),
    "scuro": dict(bg="#1c1d20", minor="#2b2d32", major="#454952", dim_line=(170, 172, 178),
                  label_bg=(48, 50, 56, 240), label_border=(95, 98, 106), label_text=(232, 233, 236)),
}
GRID_STEP = 10.0  # mm tra le righe della griglia (una riga più marcata ogni 5)

VERTEX_SHADER = """
attribute highp vec3 a_pos;
attribute highp vec3 a_normal;
uniform highp mat4 u_mvp;
uniform highp mat4 u_model;
varying highp vec3 v_normal;
varying highp vec3 v_pos;
void main() {
    v_normal = (u_model * vec4(a_normal, 0.0)).xyz;
    v_pos = a_pos;
    gl_Position = u_mvp * vec4(a_pos, 1.0);
}
"""

FRAGMENT_SHADER = """
#ifdef GL_ES
precision mediump float;
#endif
uniform vec3 u_color;
uniform highp vec4 u_clip;   // piano di sezione: xyz = normale, w = distanza
uniform float u_clip_on;
varying highp vec3 v_normal;
varying highp vec3 v_pos;
void main() {
    if (u_clip_on > 0.5 && dot(v_pos, u_clip.xyz) > u_clip.w) {
        discard;  // la parte davanti al piano non si disegna
    }
    if (u_clip_on > 0.5 && !gl_FrontFacing) {
        // dal taglio si vede l'interno del solido: lo si colora come una
        // superficie piena, con un tratteggio leggero, così le cavità
        // (la tasca NFC) restano dei vuoti ben riconoscibili
        float stripe = step(0.5, fract((v_pos.x + v_pos.y + v_pos.z) * 0.8));
        vec3 cut = mix(vec3(0.85, 0.25, 0.2), u_color, 0.35);
        gl_FragColor = vec4(cut * (0.85 + 0.15 * stripe), 1.0);
        return;
    }
    vec3 n = normalize(v_normal);
    vec3 l1 = normalize(vec3(0.4, 0.8, 1.0));
    vec3 l2 = normalize(vec3(-0.6, -0.4, 0.5));
    float d = 0.38 + 0.62 * max(dot(n, l1), 0.0) + 0.2 * max(dot(n, l2), 0.0);
    vec3 h = normalize(l1 + vec3(0.0, 0.0, 1.0));
    float s = pow(max(dot(n, h), 0.0), 40.0) * 0.18;
    gl_FragColor = vec4(min(u_color * d + vec3(s), vec3(1.0)), 1.0);
}
"""

# griglia sul piano d'appoggio: linee semplici che sfumano verso i bordi
GRID_VERTEX_SHADER = """
attribute highp vec3 a_pos;
uniform highp mat4 u_mvp;
varying highp vec2 v_xy;
void main() {
    v_xy = a_pos.xy;
    gl_Position = u_mvp * vec4(a_pos, 1.0);
}
"""

GRID_FRAGMENT_SHADER = """
#ifdef GL_ES
precision mediump float;
#endif
uniform vec4 u_color;
uniform vec3 u_bg;
uniform highp vec3 u_fade;  // centro (xy) e raggio della sfumatura
varying highp vec2 v_xy;
void main() {
    // sfuma verso lo sfondo senza trasparenza: un'immagine con alfa < 1
    // verrebbe composta male dalla finestra (righe nere o colorate)
    float d = length(v_xy - u_fade.xy) / u_fade.z;
    gl_FragColor = vec4(mix(u_color.rgb, u_bg, smoothstep(0.55, 1.0, d)), 1.0);
}
"""


def grid_lines(lo: np.ndarray, hi: np.ndarray, step: float = GRID_STEP) -> tuple[np.ndarray, np.ndarray, float]:
    """Linee della griglia sotto il pezzo: (fini, marcate, raggio).

    La griglia è allineata ai multipli di `step` (le righe marcate ai multipli
    di 5 × step), si estende ben oltre il pezzo e sta appena sotto la faccia
    d'appoggio, così il pezzo la copre senza sfarfallii.
    """
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    half = max(hi[0] - lo[0], hi[1] - lo[1]) / 2
    radius = max(half * 2.2, 6 * step)
    z = float(lo[2]) - 0.02
    first_x = math.floor((cx - radius) / step) * step
    first_y = math.floor((cy - radius) / step) * step
    n = int(math.ceil(2 * radius / step)) + 2
    minor, major = [], []
    for i in range(n):
        x = first_x + i * step
        y = first_y + i * step
        dest_x = major if round(x / step) % 5 == 0 else minor
        dest_y = major if round(y / step) % 5 == 0 else minor
        dest_x += [(x, cy - radius, z), (x, cy + radius, z)]
        dest_y += [(cx - radius, y, z), (cx + radius, y, z)]
    as_arr = lambda v: np.ascontiguousarray(np.array(v, dtype=np.float32).reshape(-1, 3))  # noqa: E731
    return as_arr(minor), as_arr(major), float(radius)


def _interleaved(verts: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Posizione + normale per ogni vertice di ogni triangolo (spigoli netti)."""
    v = verts[tris]  # (n, 3, 3)
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, ln, out=np.zeros_like(n), where=ln > 0)
    normals = np.repeat(n[:, None, :], 3, axis=1)
    data = np.concatenate([v, normals], axis=2).reshape(-1, 6)
    return np.ascontiguousarray(data, dtype=np.float32)


class MeshViewer(QOpenGLWidget):
    DEFAULT_YAW = 0.0
    DEFAULT_PITCH = -30.0  # vista dall'alto un po' inclinata

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.theme = THEMES["chiaro"]
        self.background = QColor(self.theme["bg"])
        self.show_grid = True
        self._grid_program: QOpenGLShaderProgram | None = None
        self._grid_gpu: list[tuple[QOpenGLBuffer, int, str]] = []
        self._grid_fade = (0.0, 0.0, 1.0)
        self._grid_dirty = False
        self._pending: list[tuple[np.ndarray, tuple[float, float, float]]] | None = None
        self._gpu: list[tuple[QOpenGLBuffer, int, tuple[float, float, float]]] = []
        self._program: QOpenGLShaderProgram | None = None
        self._center = QVector3D(0, 0, 0)
        self._radius = 30.0
        self._last = QPoint()
        self._bounds: tuple[np.ndarray, np.ndarray] | None = None
        self.show_dimensions = True
        # sezione: asse ("x" = taglio lungo la larghezza, "y" = lungo la
        # profondità) e posizione da 0 a 1 tra i bordi del pezzo
        self.section_on = False
        self.section_axis = "x"
        self.section_pos = 0.5
        self.unit = ("mm", 1.0)  # nome dell'unità e mm per unità
        self.reset_view()

    # --- dati ---
    def set_parts(self, parts: list[tuple[np.ndarray, np.ndarray, str]], reset_camera: bool = False):
        """parts: lista di (vertici, triangoli, colore '#rrggbb')."""
        pending = []
        allv = []
        for verts, tris, color in parts:
            if len(tris) == 0:
                continue
            c = QColor(color)
            pending.append((_interleaved(verts, tris), (c.redF(), c.greenF(), c.blueF())))
            allv.append(verts)
        self._pending = pending
        if allv:
            v = np.vstack(allv)
            self._bounds = (v.min(axis=0), v.max(axis=0))
        else:
            self._bounds = None
        self._grid_dirty = True
        if allv and reset_camera:
            lo, hi = self._bounds
            c = (lo + hi) / 2
            self._center = QVector3D(float(c[0]), float(c[1]), float(c[2]))
            self._radius = max(float(np.linalg.norm(hi - lo)) / 2, 1.0)
            self.reset_view()
        self.update()

    def clear(self):
        self._pending = []
        self._bounds = None
        self.update()

    def set_theme(self, name: str):
        """«chiaro» o «scuro»: sfondo, griglia e quote."""
        self.theme = THEMES[name]
        self.background = QColor(self.theme["bg"])
        self.update()

    def set_grid(self, on: bool):
        self.show_grid = on
        self.update()

    def view_top(self):
        """Dall'alto, come sul piatto della stampante."""
        self._yaw, self._pitch, self._zoom, self._pan = 0.0, 0.0, 1.0, [0.0, 0.0]
        self.update()

    def view_side(self):
        """Di lato, per vedere spessori e rilievo."""
        self._yaw, self._pitch, self._zoom, self._pan = 0.0, -88.0, 1.0, [0.0, 0.0]
        self.update()

    def view_section(self):
        """Inquadra la superficie del taglio, un po' dall'alto."""
        self._yaw = -55.0 if self.section_axis == "x" else -20.0
        self._pitch, self._zoom, self._pan = -68.0, 1.0, [0.0, 0.0]
        self.update()

    def set_section(self, on: bool, axis: str | None = None, pos: float | None = None):
        """Attiva la sezione verticale; `pos` va da 0 a 1 lungo l'asse scelto."""
        self.section_on = on
        if axis is not None:
            self.section_axis = axis
        if pos is not None:
            self.section_pos = min(max(pos, 0.0), 1.0)
        self.update()

    def format_length(self, mm: float) -> str:
        name, per = self.unit
        value = mm / per
        decimals = 1 if name == "mm" else 2
        return f"{value:.{decimals}f} {name}"

    def reset_view(self):
        self._yaw = self.DEFAULT_YAW
        self._pitch = self.DEFAULT_PITCH
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self.update()

    # --- OpenGL ---
    def initializeGL(self):
        self._program = QOpenGLShaderProgram(self)
        ok = self._program.addShaderFromSourceCode(QOpenGLShader.Vertex, VERTEX_SHADER)
        ok = ok and self._program.addShaderFromSourceCode(QOpenGLShader.Fragment, FRAGMENT_SHADER)
        self._program.bindAttributeLocation("a_pos", 0)
        self._program.bindAttributeLocation("a_normal", 1)
        if not (ok and self._program.link()):
            raise RuntimeError("shader OpenGL non compilati: " + self._program.log())
        # la griglia è un di più: se i suoi shader non vanno, si fa senza
        grid = QOpenGLShaderProgram(self)
        ok = grid.addShaderFromSourceCode(QOpenGLShader.Vertex, GRID_VERTEX_SHADER)
        ok = ok and grid.addShaderFromSourceCode(QOpenGLShader.Fragment, GRID_FRAGMENT_SHADER)
        grid.bindAttributeLocation("a_pos", 0)
        self._grid_program = grid if ok and grid.link() else None

    def _upload(self):
        for buf, _, _ in self._gpu:
            buf.destroy()
        self._gpu = []
        for data, color in self._pending or []:
            buf = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            buf.create()
            buf.bind()
            buf.allocate(data.tobytes(), data.nbytes)
            buf.release()
            self._gpu.append((buf, len(data), color))
        self._pending = None

    def _upload_grid(self):
        for buf, _, _ in self._grid_gpu:
            buf.destroy()
        self._grid_gpu = []
        self._grid_dirty = False
        if self._bounds is None:
            return
        lo, hi = self._bounds
        minor, major, radius = grid_lines(lo, hi)
        self._grid_fade = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, radius)
        for data, key in ((minor, "minor"), (major, "major")):
            if len(data) == 0:
                continue
            buf = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            buf.create()
            buf.bind()
            buf.allocate(data.tobytes(), data.nbytes)
            buf.release()
            self._grid_gpu.append((buf, len(data), key))

    def _draw_grid(self, f, mvp: QMatrix4x4):
        prog = self._grid_program
        if prog is None or not self._grid_gpu:
            return
        prog.bind()
        prog.setUniformValue("u_mvp", mvp)
        bg = self.background
        f.glUniform3f(prog.uniformLocation("u_bg"), bg.redF(), bg.greenF(), bg.blueF())
        cx, cy, r = self._grid_fade
        f.glUniform3f(prog.uniformLocation("u_fade"), float(cx), float(cy), float(r))
        prog.enableAttributeArray(0)
        for buf, count, key in self._grid_gpu:
            c = QColor(self.theme[key])
            f.glUniform4f(prog.uniformLocation("u_color"), c.redF(), c.greenF(), c.blueF(), 1.0)
            buf.bind()
            prog.setAttributeBuffer(0, GL_FLOAT, 0, 3, 12)
            f.glDrawArrays(GL_LINES, 0, count)
            buf.release()
        prog.disableAttributeArray(0)
        prog.release()

    def paintGL(self):
        if self._pending is not None:
            self._upload()
        if self._grid_dirty:
            self._upload_grid()
        f = self.context().functions()
        bg = self.background
        f.glClearColor(bg.redF(), bg.greenF(), bg.blueF(), 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        f.glEnable(GL_DEPTH_TEST)
        if not self._gpu or self._program is None:
            return

        w = max(self.width(), 1)
        h = max(self.height(), 1)
        fov = 30.0
        dist = self._radius / math.sin(math.radians(fov / 2)) * 1.1
        aspect = w / h
        vfov = fov if aspect >= 1 else math.degrees(2 * math.atan(math.tan(math.radians(fov / 2)) / aspect))

        proj = QMatrix4x4()
        proj.perspective(vfov, aspect, dist * 0.05, dist * 4)
        model = QMatrix4x4()
        model.rotate(self._pitch, 1, 0, 0)
        model.rotate(self._yaw, 0, 0, 1)
        view = QMatrix4x4()
        view.translate(self._pan[0] * self._radius, self._pan[1] * self._radius, -dist / self._zoom)
        centered = QMatrix4x4(model)
        centered.translate(-self._center)
        mvp = proj * view * centered

        if self.show_grid:
            self._draw_grid(f, mvp)

        prog = self._program
        prog.bind()
        prog.setUniformValue("u_mvp", mvp)
        prog.setUniformValue("u_model", model)
        clip_on = self.section_on and self._bounds is not None
        # glUniform* diretti: le versioni di setUniformValue con un numero
        # finiscono sull'overload intero e lo shader le ignora
        f.glUniform1f(prog.uniformLocation("u_clip_on"), 1.0 if clip_on else 0.0)
        if clip_on:
            lo, hi = self._bounds
            i = 0 if self.section_axis == "x" else 1
            cut = float(lo[i] + (hi[i] - lo[i]) * self.section_pos)
            n = (1.0, 0.0, 0.0) if i == 0 else (0.0, -1.0, 0.0)
            # per l'asse y si tiene la metà «posteriore»: si guarda dal davanti
            f.glUniform4f(prog.uniformLocation("u_clip"), n[0], n[1], n[2], cut if i == 0 else -cut)
        prog.enableAttributeArray(0)
        prog.enableAttributeArray(1)
        for buf, count, color in self._gpu:
            buf.bind()
            prog.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
            prog.setAttributeBuffer(1, GL_FLOAT, 12, 3, 24)
            prog.setUniformValue("u_color", QVector3D(*color))
            f.glDrawArrays(GL_TRIANGLES, 0, count)
            buf.release()
        prog.disableAttributeArray(0)
        prog.disableAttributeArray(1)
        prog.release()

        if self.show_dimensions and self._bounds is not None:
            f.glDisable(GL_DEPTH_TEST)
            self._draw_dimensions(mvp, w, h)

    # --- quote ---
    def _project(self, mvp: QMatrix4x4, x: float, y: float, z: float, w: int, h: int) -> QPointF:
        v = mvp.map(QVector3D(x, y, z))
        return QPointF((v.x() + 1) / 2 * w, (1 - v.y()) / 2 * h)

    def _draw_dimensions(self, mvp: QMatrix4x4, w: int, h: int):
        """Quote della larghezza (sotto) e dell'altezza (a destra), in mm."""
        lo, hi = self._bounds
        x0, y0, z0 = (float(c) for c in lo)
        x1, y1, _ = (float(c) for c in hi)
        off = max(self._radius * 0.12, 3.0)  # distanza delle quote dal pezzo
        ext = off * 0.35  # quanto le linee di richiamo superano la quota

        def P(x, y):
            return self._project(mvp, x, y, z0, w, h)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        line = QPen(QColor(*self.theme["dim_line"]), 1.2)
        painter.setPen(line)
        # larghezza: richiami verticali sotto il pezzo + quota orizzontale
        yq = y0 - off
        painter.drawLine(P(x0, y0), P(x0, yq - ext))
        painter.drawLine(P(x1, y0), P(x1, yq - ext))
        painter.drawLine(P(x0, yq), P(x1, yq))
        # altezza: richiami orizzontali a destra + quota verticale
        xq = x1 + off
        painter.drawLine(P(x1, y0), P(xq + ext, y0))
        painter.drawLine(P(x1, y1), P(xq + ext, y1))
        painter.drawLine(P(xq, y0), P(xq, y1))

        self._label(painter, P((x0 + x1) / 2, yq), self.format_length(x1 - x0))
        self._label(painter, P(xq, (y0 + y1) / 2), self.format_length(y1 - y0))
        painter.end()

    def _label(self, painter: QPainter, at: QPointF, text: str):
        font = QFont(self.font())
        font.setPointSizeF(max(font.pointSizeF(), 9.0))
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text) + 12
        th = fm.height() + 4
        rect = QRectF(at.x() - tw / 2, at.y() - th / 2, tw, th)
        painter.setPen(QPen(QColor(*self.theme["label_border"]), 1))
        painter.setBrush(QColor(*self.theme["label_bg"]))
        painter.drawRoundedRect(rect, 4, 4)
        painter.setPen(QColor(*self.theme["label_text"]))
        painter.drawText(rect, Qt.AlignCenter, text)

    # --- mouse ---
    def mousePressEvent(self, e):
        self._last = e.position().toPoint()

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        dx = pos.x() - self._last.x()
        dy = pos.y() - self._last.y()
        self._last = pos
        if e.buttons() & Qt.LeftButton:
            self._yaw += dx * 0.5
            self._pitch = max(-180.0, min(0.0, self._pitch + dy * 0.5))
        elif e.buttons() & (Qt.RightButton | Qt.MiddleButton):
            s = 2.0 / max(self.height(), 1) / self._zoom
            self._pan[0] += dx * s
            self._pan[1] -= dy * s
        self.update()

    def wheelEvent(self, e):
        self._zoom = max(0.2, min(20.0, self._zoom * 1.15 ** (e.angleDelta().y() / 120)))
        self.update()

    def mouseDoubleClickEvent(self, e):
        self.reset_view()
