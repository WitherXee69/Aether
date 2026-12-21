from __future__ import annotations

import math
from itertools import combinations

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ui.motion import motion
from ui.painting import clamp
from ui.styles.theme import font
from .aether_core import CoreState


# ---------------------------------------------------------------------------
# 3D wireframe geometry (unit sphere, rotated + perspective projected)
# ---------------------------------------------------------------------------


def _normalize(v: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / length, v[1] / length, v[2] / length)


def _distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


_PHI = (1.0 + math.sqrt(5.0)) / 2.0
_ICO_VERTS: tuple[tuple[float, float, float], ...] = tuple(
    _normalize(v)
    for v in (
        (-1, _PHI, 0),
        (1, _PHI, 0),
        (-1, -_PHI, 0),
        (1, -_PHI, 0),
        (0, -1, _PHI),
        (0, 1, _PHI),
        (0, -1, -_PHI),
        (0, 1, -_PHI),
        (_PHI, 0, -1),
        (_PHI, 0, 1),
        (-_PHI, 0, -1),
        (-_PHI, 0, 1),
    )
)
_ICO_EDGE_LEN = _distance(_ICO_VERTS[0], _ICO_VERTS[1])
_ICO_EDGES: tuple[tuple[int, int], ...] = tuple(
    (i, j)
    for i, j in combinations(range(len(_ICO_VERTS)), 2)
    if abs(_distance(_ICO_VERTS[i], _ICO_VERTS[j]) - _ICO_EDGE_LEN) < 0.05
)
_ICO_EDGE_SET = set(_ICO_EDGES)
_ICO_FACES: tuple[tuple[int, int, int], ...] = tuple(
    (i, j, k)
    for i, j, k in combinations(range(len(_ICO_VERTS)), 3)
    if (i, j) in _ICO_EDGE_SET and (i, k) in _ICO_EDGE_SET and (j, k) in _ICO_EDGE_SET
)

_OCT_VERTS: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0, 0.0),
    (-1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, -1.0, 0.0),
    (0.0, 0.0, 1.0),
    (0.0, 0.0, -1.0),
)
_OCT_EDGES: tuple[tuple[int, int], ...] = tuple(
    (i, j)
    for i, j in combinations(range(len(_OCT_VERTS)), 2)
    if not (
        _OCT_VERTS[i][0] + _OCT_VERTS[j][0] == 0
        and _OCT_VERTS[i][1] + _OCT_VERTS[j][1] == 0
        and _OCT_VERTS[i][2] + _OCT_VERTS[j][2] == 0
    )
)

_FOV = 4.2
_TAU = math.pi * 2.0


def _rotate(v: tuple[float, float, float], rx: float, ry: float, rz: float) -> tuple[float, float, float]:
    x, y, z = v
    c, s = math.cos(ry), math.sin(ry)
    x, z = x * c + z * s, -x * s + z * c
    c, s = math.cos(rx), math.sin(rx)
    y, z = y * c - z * s, y * s + z * c
    c, s = math.cos(rz), math.sin(rz)
    x, y = x * c - y * s, x * s + y * c
    return x, y, z


def _project(
    v: tuple[float, float, float], cx: float, cy: float, scale: float
) -> tuple[QPointF, float]:
    x, y, z = v
    k = _FOV / (_FOV - z)
    return QPointF(cx + x * scale * k, cy + y * scale * k), z


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _alpha(color: QColor, alpha: float) -> QColor:
    c = QColor(color)
    c.setAlpha(int(clamp(alpha) * 255))
    return c


def _ring_paths(
    cx: float,
    cy: float,
    scale: float,
    *,
    mul: float,
    rx: float,
    ry: float,
    rz: float,
    bands: tuple[tuple[float, float], ...],
) -> tuple[QPainterPath, QPainterPath]:
    """Project a broken 3D orbital ring into front and back halves."""
    front = QPainterPath()
    back = QPainterPath()
    steps = 64
    for start, end in bands:
        prev_q: QPointF | None = None
        prev_z = 0.0
        current: QPainterPath | None = None
        for i in range(steps + 1):
            angle = _TAU * (start + (end - start) * i / steps)
            local = (math.cos(angle) * mul, 0.0, math.sin(angle) * mul)
            q, z = _project(_rotate(local, rx, ry, rz), cx, cy, scale)
            if prev_q is not None:
                target = front if (z + prev_z) * 0.5 >= 0.0 else back
                if target is not current:
                    target.moveTo(prev_q)
                    current = target
                target.lineTo(q)
            prev_q, prev_z = q, z
    return front, back


# ---------------------------------------------------------------------------
# Widget
# ---------------------------------------------------------------------------


class HoloCore(QWidget):
    """Floating holographic icosahedron that responds to Aether's core state.

    - ``IDLE``: slow, calm rotation with soft breathing glow.
    - ``LISTENING`` (user typing/focused): brighter pink, energy ticks and
      expanding pulses driven by keystroke input.
    - ``THINKING`` (assistant composing/responding): fast teal/violet spin,
      morphing geometry, scan sweep and transmitting ripple rings.
    - ``EXECUTING``: fastest amber/violet spin.
    """

    TICK_MS = 16

    def __init__(self, size: int = 180, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._state = CoreState.IDLE
        self._companion_name = "Aether"
        self._t = 0.0
        self._ry = 0.62
        self._rx = 0.36
        self._rz = -0.14
        self._inner_ry = 0.4
        self._inner_rx = 0.72
        self._ring_a = 0.3
        self._ring_b = 1.25
        self._energy = 0.0
        self._blend_listen = 0.0
        self._blend_think = 0.0
        self._blend_exec = 0.0

        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(self.TICK_MS)
        self._timer.timeout.connect(self._tick)
        motion.enabledChanged.connect(self._on_motion_changed)

    # ------------------------------------------------------------- public API

    def core_state(self) -> CoreState:
        return self._state

    def energy(self) -> float:
        return self._energy

    def set_core_size(self, size: int) -> None:
        size = max(48, int(size))
        if size != self.width():
            self.setFixedSize(size, size)
            self.update()

    def set_companion_name(self, name: str) -> None:
        cleaned = " ".join(str(name or "").split()) or "Aether"
        if cleaned != self._companion_name:
            self._companion_name = cleaned
            self.update()

    def companion_name(self) -> str:
        return self._companion_name

    def set_state(self, state: CoreState | str) -> None:
        try:
            resolved = state if isinstance(state, CoreState) else CoreState(str(state).lower())
        except ValueError:
            return
        if resolved == self._state:
            return
        self._state = resolved
        if not self._timer.isActive():
            self._snap_blends()
            self.update()

    def pulse(self, amount: float = 0.55) -> None:
        """Feed a keystroke-scale energy pulse into the structure."""
        self._energy = clamp(min(1.0, self._energy + amount))
        self.update()

    # -------------------------------------------------------------- internals

    def _targets(self) -> tuple[float, float, float]:
        return (
            1.0 if self._state == CoreState.LISTENING else 0.0,
            1.0 if self._state == CoreState.THINKING else 0.0,
            1.0 if self._state == CoreState.EXECUTING else 0.0,
        )

    def _snap_blends(self) -> None:
        self._blend_listen, self._blend_think, self._blend_exec = self._targets()

    def _start(self) -> None:
        if not self._timer.isActive():
            self._elapsed.restart()
            self._timer.start()

    def _stop(self) -> None:
        self._timer.stop()

    def _on_motion_changed(self, enabled: bool) -> None:
        if enabled:
            if self.isVisible():
                self._start()
        else:
            self._stop()
            self._energy = 0.0
            self._snap_blends()
            self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if motion.enabled:
            self._start()
        else:
            self._snap_blends()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._stop()
        super().hideEvent(event)

    def _tick(self) -> None:
        elapsed = self._elapsed.restart()
        dt = clamp(elapsed / 1000.0, 0.0, 0.05)
        if dt <= 0.0:
            return
        listen_t, think_t, exec_t = self._targets()
        ease = min(1.0, dt * 5.5)
        self._blend_listen += (listen_t - self._blend_listen) * ease
        self._blend_think += (think_t - self._blend_think) * ease
        self._blend_exec += (exec_t - self._blend_exec) * ease

        if self._energy > 0.0:
            decay = 1.15 + 0.55 * self._blend_think + 0.25 * self._blend_listen
            self._energy = max(0.0, self._energy - dt * decay)

        self._t += dt
        t = self._t
        lst, thk, exe, energy = self._blend_listen, self._blend_think, self._blend_exec, self._energy

        spin = 0.42 + 1.35 * lst + 2.9 * thk + 2.5 * exe + 2.3 * energy
        self._ry += dt * spin
        self._rx = (
            0.34
            + 0.10 * math.sin(t * 0.37)
            + 0.16 * lst * math.sin(t * 1.9)
            + 0.28 * thk * math.sin(t * 1.4)
            + 0.22 * exe * math.sin(t * 2.3)
        )
        self._rz += dt * (0.07 + 0.24 * thk + 0.16 * exe)
        self._inner_ry -= dt * (0.9 + 2.2 * lst + 4.4 * thk + 3.2 * exe + 2.0 * energy)
        self._inner_rx += dt * (0.5 + 1.4 * thk + 0.9 * exe + 0.5 * lst)
        self._ring_a += dt * (0.45 + 0.75 * lst + 2.1 * thk + 1.6 * exe + 0.85 * energy)
        self._ring_b -= dt * (0.32 + 0.5 * lst + 1.7 * thk + 1.2 * exe + 0.6 * energy)
        self.update()

    # --------------------------------------------------------------- painting

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        s = min(w, h)
        cx, cy = w * 0.5, h * 0.5 - s * 0.015
        t = self._t
        lst, thk, exe, energy = self._blend_listen, self._blend_think, self._blend_exec, self._energy
        if not motion.enabled:
            energy = 0.0
        ambient_think = 0.5 + 0.5 * math.sin(t * 2.7)

        # ---- state palette ------------------------------------------------
        primary = _mix(QColor("#FF7FBC"), QColor("#FFC4DE"), lst)
        primary = _mix(primary, QColor("#6FF2EA"), thk)
        primary = _mix(primary, QColor("#FFD27A"), exe)
        secondary = _mix(QColor("#5FE7E0"), QColor("#FFE3F1"), lst)
        secondary = _mix(secondary, QColor("#B884FF"), thk)
        secondary = _mix(secondary, QColor("#F29BFF"), exe)
        tertiary = _mix(QColor("#B884FF"), QColor("#FF9AC9"), lst)
        tertiary = _mix(tertiary, QColor("#8FF7F1"), thk)
        tertiary = _mix(tertiary, QColor("#FFE2A8"), exe)

        activity = min(1.0, energy + 0.38 * lst + 0.30 * thk * (0.55 + 0.45 * ambient_think) + 0.34 * exe)
        radius = s * 0.245 * (1.0 + 0.055 * energy + 0.03 * lst * (0.5 + 0.5 * math.sin(t * 4.4)))

        # ---- ambient halo -------------------------------------------------
        halo_r = s * (0.46 + 0.04 * thk + 0.03 * energy)
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        halo.setColorAt(0.0, _alpha(_mix(primary, secondary, 0.45), 0.22 + 0.20 * activity))
        halo.setColorAt(0.42, _alpha(primary, 0.09 + 0.10 * activity))
        halo.setColorAt(1.0, _alpha(primary, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # ---- holographic projector base ----------------------------------
        base_y = cy + s * 0.345
        base_rx = s * 0.235
        base_ry = s * 0.043
        p.save()
        p.translate(cx, base_y)
        p.scale(1.0, base_ry / base_rx)
        floor = QRadialGradient(QPointF(0.0, 0.0), base_rx)
        floor.setColorAt(0.0, _alpha(_mix(primary, secondary, 0.3), 0.26 + 0.22 * activity))
        floor.setColorAt(0.55, _alpha(primary, 0.10 + 0.08 * activity))
        floor.setColorAt(1.0, _alpha(primary, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(floor)
        p.drawEllipse(QPointF(0.0, 0.0), base_rx, base_rx)
        p.restore()

        # Faint projection beam from base up into the core.
        beam = QPainterPath()
        beam.moveTo(cx - s * 0.07, cy + s * 0.12)
        beam.lineTo(cx + s * 0.07, cy + s * 0.12)
        beam.lineTo(cx + base_rx * 0.86, base_y)
        beam.lineTo(cx - base_rx * 0.86, base_y)
        beam.closeSubpath()
        beam_grad = QLinearGradient(0.0, cy, 0.0, base_y)
        beam_grad.setColorAt(0.0, _alpha(primary, 0.0))
        beam_grad.setColorAt(1.0, _alpha(primary, 0.07 + 0.09 * activity))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(beam_grad)
        p.drawPath(beam)

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(_mix(primary, secondary, 0.4), 0.38 + 0.30 * activity), 1.0))
        p.drawEllipse(QPointF(cx, base_y), base_rx, base_ry)

        # Rotating segmented projector arcs.
        arc_rx, arc_ry = base_rx * 1.12, base_ry * 1.12
        arc_rect = QRectF(cx - arc_rx, base_y - arc_ry, arc_rx * 2.0, arc_ry * 2.0)
        for index in range(3):
            start = (t * (26.0 + index * 9.0) + index * 118.0) % 360.0
            span = 62.0 + 14.0 * index
            arc_color = _mix(primary, secondary, 0.35 + 0.3 * index)
            p.setPen(QPen(_alpha(arc_color, 0.32 + 0.28 * activity), 1.25))
            p.drawArc(arc_rect, int(start * 16), int(span * 16))

        # ---- orbital ring geometry ---------------------------------------
        ring_specs = (
            {
                "mul": 1.30,
                "rx": 1.06,
                "ry": self._ring_a,
                "rz": 0.30,
                "color": secondary,
                "width": 1.25,
                "glow": 0.22,
                "bands": ((0.0, 0.40), (0.50, 0.84)),
            },
            {
                "mul": 1.12,
                "rx": 0.36,
                "ry": -self._ring_b,
                "rz": -0.72,
                "color": primary,
                "width": 1.15,
                "glow": 0.20,
                "bands": ((0.06, 0.34), (0.46, 0.74)),
            },
        )
        ring_paths = []
        for spec in ring_specs:
            front, back = _ring_paths(
                cx,
                cy,
                radius,
                mul=spec["mul"],
                rx=spec["rx"],
                ry=spec["ry"],
                rz=spec["rz"],
                bands=spec["bands"],
            )
            ring_paths.append((spec, front, back))

        for spec, _front, back in ring_paths:
            col = spec["color"]
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(
                QPen(
                    _alpha(col, (spec["glow"] + 0.10 * activity) * 0.75),
                    spec["width"] + 3.2,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawPath(back)
            p.setPen(QPen(_alpha(col, 0.34 + 0.24 * activity), spec["width"], Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(back)

        # Expanding ripples (voice pulse while listening / transmission while thinking).
        p.setBrush(Qt.BrushStyle.NoBrush)
        if lst > 0.02 and energy > 0.04:
            phase = clamp(1.0 - energy)
            ring_r = radius * (1.0 + 0.85 * phase)
            p.setPen(QPen(_alpha(_mix(primary, secondary, 0.35), (1.0 - phase) ** 1.6 * 0.55 * lst), 1.5))
            p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)
        if thk > 0.02:
            for k in range(2):
                phase = (t * 0.62 + k * 0.5) % 1.0
                ring_r = radius * (1.12 + 0.92 * phase)
                p.setPen(
                    QPen(
                        _alpha(_mix(secondary, tertiary, k), (1.0 - phase) ** 2 * 0.52 * thk),
                        1.4,
                    )
                )
                p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # ---- outer icosahedron -------------------------------------------
        pulse_scale = 1.0 + 0.055 * energy + 0.03 * lst * math.sin(t * 4.4)
        verts: list[tuple[QPointF, float]] = []
        for index, base in enumerate(_ICO_VERTS):
            jitter = 1.0
            if thk > 0.01:
                jitter += 0.06 * thk * math.sin(t * 2.6 + index * 1.9)
            if lst > 0.01:
                jitter += 0.032 * lst * (0.35 + energy) * math.sin(t * 5.4 + index * 2.3)
            v = _rotate(
                (base[0] * jitter, base[1] * jitter, base[2] * jitter),
                self._rx,
                self._ry,
                self._rz,
            )
            verts.append(_project(v, cx, cy, radius * pulse_scale))

        face_boost = 0.35 * lst + 0.95 * thk + 0.55 * exe + 0.45 * energy
        face_list = []
        for fidx, (a, b, c) in enumerate(_ICO_FACES):
            zavg = (verts[a][1] + verts[b][1] + verts[c][1]) / 3.0
            face_list.append((zavg, fidx, (a, b, c)))
        face_list.sort(key=lambda item: item[0])
        p.setPen(Qt.PenStyle.NoPen)
        for zavg, fidx, (a, b, c) in face_list:
            frontness = clamp((zavg + 0.93) / 1.86)
            shimmer = 1.0
            if thk > 0.01:
                shimmer = 0.82 + 0.18 * math.sin(t * 3.1 + fidx * 1.7)
            base_alpha = 0.065 + 0.11 * frontness + face_boost * (0.07 + 0.20 * frontness) * shimmer
            col = _mix(secondary, primary, frontness)
            col = _alpha(col, min(0.74, base_alpha))
            path = QPainterPath()
            path.moveTo(verts[a][0])
            path.lineTo(verts[b][0])
            path.lineTo(verts[c][0])
            path.closeSubpath()
            p.setBrush(col)
            p.drawPath(path)

        # ---- inner counter-rotating octahedron + seed --------------------
        inner_scale = radius * (0.47 + 0.055 * thk * (0.5 + 0.5 * math.sin(t * 2.2)) + 0.04 * energy)
        oct_pts: list[tuple[QPointF, float]] = []
        for index, base in enumerate(_OCT_VERTS):
            spin = self._inner_ry + (0.4 * thk * math.sin(t * 3.3 + index) if thk > 0.01 else 0.0)
            v = _rotate(base, self._inner_rx, spin, 0.5 * math.sin(t * 0.6))
            oct_pts.append(_project(v, cx, cy, inner_scale))

        p.setBrush(Qt.BrushStyle.NoBrush)
        for a, b in _OCT_EDGES:
            (qa, za), (qb, zb) = oct_pts[a], oct_pts[b]
            frontness = clamp(((za + zb) * 0.5 + 1.0) / 2.0)
            col = _mix(tertiary, QColor("#FFFFFF"), 0.18 * frontness + 0.15 * activity)
            p.setPen(QPen(_alpha(col, 0.26 + 0.42 * frontness + 0.16 * thk), 1.05, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(qa, qb)
        for q, z in oct_pts:
            frontness = clamp((z + 1.0) / 2.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_alpha(_mix(tertiary, QColor("#FFFFFF"), 0.4), 0.35 + 0.45 * frontness))
            p.drawEllipse(q, 1.1 + 0.7 * frontness, 1.1 + 0.7 * frontness)

        orb_r = radius * (0.17 + 0.06 * energy + 0.035 * thk * (0.5 + 0.5 * math.sin(t * 3.6)))
        orb = QRadialGradient(QPointF(cx, cy), orb_r)
        orb.setColorAt(0.0, QColor(255, 255, 255, 235))
        orb.setColorAt(0.35, _alpha(_mix(primary, secondary, 0.4), 0.85))
        orb.setColorAt(1.0, _alpha(primary, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(orb)
        p.drawEllipse(QPointF(cx, cy), orb_r, orb_r)

        # ---- outer edges: glow pass + crisp core pass --------------------
        edge_boost = 0.55 * lst + 0.85 * thk + 0.65 * exe + 0.70 * energy
        frontnesses: list[float] = []
        flicks: list[float] = []
        for idx, (a, b) in enumerate(_ICO_EDGES):
            (qa, za), (qb, zb) = verts[a], verts[b]
            zavg = (za + zb) * 0.5
            frontness = clamp((zavg + 1.0) / 2.0)
            flick = 1.0
            if thk > 0.01:
                flick = 0.72 + 0.28 * math.sin(t * 5.6 + idx * 1.3)
            frontnesses.append(frontness)
            flicks.append(flick)
            col = _mix(secondary, primary, frontness)
            glow_alpha = (0.06 + 0.18 * frontness) * (0.55 + edge_boost) * flick
            p.setPen(
                QPen(
                    _alpha(col, min(0.48, glow_alpha)),
                    3.4 + 1.2 * activity,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawLine(qa, qb)

        core_width = 1.15 + 0.35 * min(1.0, lst + thk + exe + energy)
        for idx, (a, b) in enumerate(_ICO_EDGES):
            (qa, _za), (qb, _zb) = verts[a], verts[b]
            frontness = frontnesses[idx]
            flick = flicks[idx]
            col = _mix(secondary, primary, frontness)
            col = _mix(col, QColor("#FFFFFF"), frontness * (0.12 + 0.26 * energy + 0.14 * thk))
            core_alpha = min(0.98, (0.28 + 0.58 * frontness) + 0.24 * edge_boost * frontness)
            p.setPen(
                QPen(
                    _alpha(col, core_alpha * flick),
                    core_width,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawLine(qa, qb)

        # Vertex nodes.
        for index, (q, z) in enumerate(verts):
            frontness = clamp((z + 1.0) / 2.0)
            shimmer = 1.0 + (0.45 * lst * energy + 0.25 * thk) * math.sin(t * 6.2 + index * 1.4)
            node_r = max(0.8, (1.25 + 1.05 * frontness) * shimmer + 0.8 * energy * frontness)
            p.setPen(Qt.PenStyle.NoPen)
            if frontness > 0.42 or activity > 0.12:
                p.setBrush(_alpha(primary, 0.12 + 0.16 * frontness + 0.12 * energy))
                p.drawEllipse(q, node_r * 2.7, node_r * 2.7)
            node_col = _mix(primary, QColor("#FFFFFF"), 0.25 + 0.42 * frontness)
            p.setBrush(_alpha(node_col, 0.5 + 0.46 * frontness))
            p.drawEllipse(q, node_r, node_r)

        # ---- orbital ring fronts + orbiting beads ------------------------
        for spec, front, _back in ring_paths:
            col = spec["color"]
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(
                QPen(
                    _alpha(col, (spec["glow"] + 0.10 * activity) * 0.85),
                    spec["width"] + 3.2,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawPath(front)
            p.setPen(QPen(_alpha(col, 0.46 + 0.30 * activity), spec["width"], Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(front)

        # Beads riding the rings.
        for index, spec in enumerate(ring_specs):
            theta = t * (0.85 + 0.35 * index) + index * 2.1
            local = (math.cos(theta) * spec["mul"], 0.0, math.sin(theta) * spec["mul"])
            q, z = _project(_rotate(local, spec["rx"], spec["ry"], spec["rz"]), cx, cy, radius)
            bead_r = s * (0.014 + 0.006 * activity)
            bead = QRadialGradient(q, bead_r * 2.6)
            bead.setColorAt(0.0, _alpha(QColor("#FFFFFF"), 0.9))
            bead.setColorAt(0.35, _alpha(spec["color"], 0.75))
            bead.setColorAt(1.0, _alpha(spec["color"], 0.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bead)
            p.drawEllipse(q, bead_r * 2.6, bead_r * 2.6)
            p.setBrush(_alpha(QColor("#FFFFFF"), 0.88))
            p.drawEllipse(q, bead_r * 0.7, bead_r * 0.7)

        # ---- scan sweep while the assistant is composing -----------------
        if thk > 0.02:
            phase = 0.5 + 0.5 * math.sin(t * 2.6)
            scan_y = cy - radius * 1.25 + radius * 2.5 * phase
            half_w = radius * (1.05 + 0.12 * math.sin(t * 1.7))
            scan_grad = QLinearGradient(cx - half_w, 0.0, cx + half_w, 0.0)
            scan_grad.setColorAt(0.0, _alpha(secondary, 0.0))
            scan_grad.setColorAt(0.5, _alpha(_mix(secondary, QColor("#FFFFFF"), 0.35), 0.75 * thk))
            scan_grad.setColorAt(1.0, _alpha(secondary, 0.0))
            p.setPen(QPen(scan_grad, 1.4))
            p.drawLine(QPointF(cx - half_w, scan_y), QPointF(cx + half_w, scan_y))
            band = QLinearGradient(0.0, scan_y - 11.0, 0.0, scan_y)
            band.setColorAt(0.0, _alpha(secondary, 0.0))
            band.setColorAt(1.0, _alpha(secondary, 0.10 * thk))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(band)
            p.drawRect(cx - half_w * 0.8, scan_y - 11.0, half_w * 1.6, 11.0)

        # ---- keystroke / voice tick ring ---------------------------------
        tick_alpha = min(1.0, energy * 0.85 + lst * 0.30 + thk * 0.16)
        if tick_alpha > 0.03:
            tick_count = 44
            inner_r = radius * 1.46
            for i in range(tick_count):
                angle = _TAU * i / tick_count
                wave = 0.5 + 0.5 * math.sin(t * (6.2 + 3.5 * lst) + i * 1.65)
                strength = tick_alpha * (0.22 + 0.78 * wave)
                length = radius * (0.03 + 0.19 * strength)
                ca, sa = math.cos(angle), math.sin(angle)
                col = _mix(primary, secondary, 0.5 + 0.5 * math.sin(i * 0.9))
                p.setPen(QPen(_alpha(col, 0.14 + 0.62 * strength), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(
                    QPointF(cx + ca * inner_r, cy + sa * inner_r),
                    QPointF(cx + ca * (inner_r + length), cy + sa * (inner_r + length)),
                )

        # ---- state caption under the projector base ----------------------
        if s >= 140.0:
            label = f"{self._companion_name.upper()} CORE  //  {self._state.value.upper()}"
            caption_font = font(8.8, 700, spacing=1.8)
            caption_fm = QFontMetricsF(caption_font)
            label = caption_fm.elidedText(label, Qt.TextElideMode.ElideRight, w - 12.0)
            p.setFont(caption_font)
            p.setPen(_alpha(_mix(primary, QColor("#FFFFFF"), 0.3), 0.62 + 0.28 * activity))
            p.drawText(
                QRectF(0.0, h - 19.0, w, 14.0),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

        p.end()
