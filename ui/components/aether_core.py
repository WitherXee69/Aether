"""Aether Core — the holographic geometric visualizer.

A self contained widget that paints a rotating wireframe polyhedron, orbital
rings, a glowing base and drifting particles.  It is completely independent
from the rest of the application and exposes a small public API::

    core.set_state("thinking")          # or CoreState.THINKING
    core.state = CoreState.LISTENING    # property setter

States: idle, listening, thinking, executing.  Parameter changes between
states are eased so transitions never snap.
"""

from __future__ import annotations

import math
import random
import time
from enum import Enum

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from ui.motion import motion
from ui.painting import clamp, draw_dot, qc


class CoreState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    EXECUTING = "executing"


# Visual targets: energy, violet share, rotation speed, particle speed,
# pulse rate and overall glow.
_STATE_TARGETS: dict[CoreState, tuple[float, float, float, float, float, float]] = {
    CoreState.IDLE: (0.55, 0.10, 1.00, 1.00, 1.00, 1.00),
    CoreState.LISTENING: (1.00, 0.08, 1.25, 1.45, 1.65, 1.22),
    CoreState.THINKING: (0.85, 0.85, 1.50, 2.10, 1.25, 1.10),
    CoreState.EXECUTING: (1.30, 0.22, 1.85, 1.90, 2.20, 1.38),
}

_CYAN = QColor("#36D8FF")
_CYAN_LIGHT = QColor("#9FEDFF")
_BLUE = QColor("#3C7BFF")
_VIOLET = QColor("#9B6DFF")

_PHI = (1.0 + math.sqrt(5.0)) / 2.0


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = clamp(t)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _with_alpha(color: QColor, alpha: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(clamp(alpha) * color.alphaF())
    return c


def _rotation(ax: float, ay: float, az: float) -> tuple[tuple[float, float, float], ...]:
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def _rotate(v: tuple[float, float, float], m: tuple[tuple[float, float, float], ...]) -> tuple[float, float, float]:
    x, y, z = v
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z,
        m[1][0] * x + m[1][1] * y + m[1][2] * z,
        m[2][0] * x + m[2][1] * y + m[2][2] * z,
    )


def _build_icosahedron() -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    raw: list[tuple[float, float, float]] = []
    for s1 in (-1.0, 1.0):
        for s2 in (-1.0, 1.0):
            raw.append((0.0, s1, s2 * _PHI))
            raw.append((s1, s2 * _PHI, 0.0))
            raw.append((s1 * _PHI, 0.0, s2))
    length = math.sqrt(1.0 + _PHI * _PHI)
    verts = [(x / length, y / length, z / length) for x, y, z in raw]
    edges: list[tuple[int, int]] = []
    threshold = 2.0 / length + 1e-6
    for i in range(len(verts)):
        for j in range(i + 1, len(verts)):
            a, b = verts[i], verts[j]
            dist = math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)
            if dist <= threshold:
                edges.append((i, j))
    return verts, edges


_ICO_VERTS, _ICO_EDGES = _build_icosahedron()

_OCTA_VERTS: list[tuple[float, float, float]] = [
    (1.0, 0.0, 0.0),
    (-1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, -1.0, 0.0),
    (0.0, 0.0, 1.0),
    (0.0, 0.0, -1.0),
]
_OCTA_FACES: list[tuple[int, int, int]] = [
    (0, 2, 4),
    (2, 1, 4),
    (1, 3, 4),
    (3, 0, 4),
    (2, 0, 5),
    (1, 2, 5),
    (3, 1, 5),
    (0, 3, 5),
]


class _Particle:
    __slots__ = ("angle", "radius", "squash", "bob", "speed", "phase", "size", "bias", "vy")

    def __init__(self, rng: random.Random) -> None:
        self.angle = rng.uniform(0.0, math.tau)
        self.radius = rng.uniform(1.05, 2.35)
        self.squash = rng.uniform(0.55, 1.05)
        self.bob = rng.uniform(0.0, math.tau)
        self.speed = rng.uniform(0.25, 0.75) * rng.choice((-1.0, 1.0))
        self.phase = rng.uniform(0.0, math.tau)
        self.size = rng.uniform(0.8, 2.1)
        self.bias = rng.uniform(0.0, 1.0)
        self.vy = rng.uniform(0.25, 0.8)


class AetherCore(QWidget):
    """Reusable holographic core visualizer."""

    stateChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, compact: bool = False) -> None:
        super().__init__(parent)
        self._compact = compact
        self._state = CoreState.IDLE
        self._time = 0.0
        self._last_tick = time.monotonic()

        # Start directly on the idle target values.
        energy, violet, speed, particle_speed, pulse_rate, glow = _STATE_TARGETS[CoreState.IDLE]
        self._energy = energy
        self._violet = violet
        self._speed = speed
        self._particle_speed = particle_speed
        self._pulse_rate = pulse_rate
        self._glow = glow
        self._target = (energy, violet, speed, particle_speed, pulse_rate, glow)

        rng = random.Random(11)
        count = 16 if compact else 46
        self._particles = [_Particle(rng) for _ in range(count)]

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if compact:
            self.setMinimumSize(112, 88)
            self.setMaximumHeight(132)
            self.setFixedWidth(158)
        else:
            self.setMinimumSize(280, 260)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        motion.enabledChanged.connect(self._on_motion_changed)
        self._sync_timer()

    # ------------------------------------------------------------------ API

    @property
    def state(self) -> CoreState:
        """Current visual state of the core."""
        return self._state

    @state.setter
    def state(self, state: "CoreState | str") -> None:
        self.set_state(state)

    def set_state(self, state: "CoreState | str") -> None:
        """Switch the visual state. Accepts a :class:`CoreState` or its name."""
        try:
            new_state = state if isinstance(state, CoreState) else CoreState(str(state).lower())
        except ValueError:
            raise ValueError(f"Unknown Aether Core state: {state!r}") from None
        if new_state == self._state:
            return
        self._state = new_state
        self._target = _STATE_TARGETS[new_state]
        if not motion.enabled:
            self._apply_targets()
        self.stateChanged.emit(new_state.value)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(132, 104) if self._compact else QSize(470, 430)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    # -------------------------------------------------------------- internals

    def _apply_targets(self) -> None:
        self._energy, self._violet, self._speed, self._particle_speed, self._pulse_rate, self._glow = self._target

    def _on_motion_changed(self, enabled: bool) -> None:
        if not enabled:
            self._apply_targets()
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if motion.enabled and self.isVisible():
            if not self._timer.isActive():
                self._last_tick = time.monotonic()
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, now - self._last_tick)
        self._last_tick = now
        self._time += dt * max(0.2, self._speed)
        blend = min(1.0, dt * 3.2)
        self._energy += (self._target[0] - self._energy) * blend
        self._violet += (self._target[1] - self._violet) * blend
        self._speed += (self._target[2] - self._speed) * blend
        self._particle_speed += (self._target[3] - self._particle_speed) * blend
        self._pulse_rate += (self._target[4] - self._pulse_rate) * blend
        self._glow += (self._target[5] - self._glow) * blend
        self.update()

    # --------------------------------------------------------------- painting

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        if w < 8 or h < 8:
            return

        if self._compact:
            self._paint_compact(painter, w, h)
            return

        t = self._time
        energy, violet, glow = self._energy, self._violet, self._glow
        breath = 0.5 + 0.5 * math.sin(t * 1.25 * self._pulse_rate)

        u = min(w * 0.94, h * 1.08)
        radius = u * 0.218 * (1.0 + 0.03 * math.sin(t * 1.25 * self._pulse_rate))
        cx = w * 0.5
        cy = h * 0.41
        floor_y = min(cy + radius * 2.38, h * 0.915)

        self._paint_atmosphere(painter, w, h, cx, cy, radius, violet, glow, breath, t)
        self._paint_floor(painter, cx, cy, floor_y, radius, violet, energy, glow, breath, t)
        self._paint_halo_rings(painter, cx, cy, radius, violet, t, glow)
        self._paint_orbits(painter, cx, cy, radius, violet, energy, t)
        self._paint_polyhedron(painter, cx, cy, radius, violet, energy, glow, t)
        self._paint_floor_spark(painter, cx, cy, floor_y, radius, energy, glow, breath)
        self._paint_particles(painter, cx, cy, radius, violet, t, glow)
        self._paint_state_fx(painter, cx, cy, radius, t, breath)
        painter.end()

    # -- compact variant (used in the conversation header) ------------------

    def _paint_compact(self, painter: QPainter, w: float, h: float) -> None:
        t = self._time
        energy, violet, glow = self._energy, self._violet, self._glow
        radius = min(w * 0.2, h * 0.25)
        cx, cy = w * 0.5, h * 0.46
        floor_y = h * 0.9
        breath = 0.5 + 0.5 * math.sin(t * 1.25 * self._pulse_rate)

        halo = QRadialGradient(QPointF(cx, cy), radius * 3.4)
        halo.setColorAt(0.0, QColor(0, 190, 255, int(72 * glow)))
        halo.setColorAt(0.45, QColor(70, 110, 255, int(34 * glow)))
        halo.setColorAt(1.0, QColor(40, 80, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), radius * 3.4, radius * 3.4)

        self._paint_floor(painter, cx, cy, floor_y, radius, violet, energy, glow, breath, t, compact=True)
        self._paint_orbits(painter, cx, cy, radius, violet, energy, t, compact=True)
        self._paint_polyhedron(painter, cx, cy, radius, violet, energy, glow, t, compact=True)
        painter.end()

    # -- layers ---------------------------------------------------------------

    def _paint_atmosphere(
        self, p: QPainter, w: float, h: float, cx: float, cy: float, radius: float,
        violet: float, glow: float, breath: float, t: float,
    ) -> None:
        reach = radius * 4.3
        halo = QRadialGradient(QPointF(cx, cy), reach)
        core_tint = _mix(QColor("#1D7DFF"), QColor("#7C4DFF"), violet * 0.75)
        halo.setColorAt(0.0, _with_alpha(core_tint, (0.30 + 0.08 * breath) * glow))
        halo.setColorAt(0.22, _with_alpha(_mix(QColor("#0F5BD8"), QColor("#5B3BD8"), violet), 0.15 * glow))
        halo.setColorAt(0.48, _with_alpha(_mix(QColor("#0C3C9E"), QColor("#3F2C9E"), violet), 0.06 * glow))
        halo.setColorAt(0.74, QColor(14, 36, 110, int(10 * glow)))
        halo.setColorAt(1.0, QColor(10, 20, 60, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), reach, reach)

        # Faint diagonal light shafts.
        p.save()
        p.setPen(QPen(qc("#3BB8FF", 0.07), 1.0))
        for offset, length in ((-radius * 2.6, radius * 1.2), (radius * 2.2, radius * 0.9), (-radius * 1.5, radius * 0.7)):
            x0 = cx + offset
            p.drawLine(QPointF(x0, cy - length * 1.4), QPointF(x0 + radius * 0.9, cy - length * 0.1))
        p.restore()

    def _paint_floor(
        self, p: QPainter, cx: float, cy: float, floor_y: float, radius: float,
        violet: float, energy: float, glow: float, breath: float, t: float,
        compact: bool = False,
    ) -> None:
        rx = radius * 2.05
        ry = rx * (0.25 if not compact else 0.22)
        p.save()

        # Soft pool of light under the core.
        pool = QRadialGradient(QPointF(cx, floor_y), rx * 1.15)
        pool.setColorAt(0.0, QColor(0, 200, 255, int((80 + 25 * breath) * glow * energy)))
        pool.setColorAt(0.35, _with_alpha(_mix(_CYAN, _VIOLET, violet), 0.22 * glow))
        pool.setColorAt(1.0, QColor(30, 80, 200, 0))
        p.save()
        p.translate(cx, floor_y)
        p.scale(1.0, ry / (rx * 1.15))
        p.translate(-cx, -floor_y)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pool)
        p.drawEllipse(QPointF(cx, floor_y), rx * 1.15, rx * 1.15)
        p.restore()

        # Vertical light beam rising from the base to the core.  Three nested
        # cones fake a soft horizontal falloff without a per-pixel gradient.
        p.setPen(Qt.PenStyle.NoPen)
        for spread, top_w, alpha in ((1.0, 0.14, 14), (0.7, 0.11, 18), (0.42, 0.08, 24)):
            beam = QLinearGradient(cx, cy + radius * 0.5, cx, floor_y)
            beam.setColorAt(0.0, QColor(60, 190, 255, 0))
            beam.setColorAt(0.6, QColor(60, 190, 255, int(alpha * glow)))
            beam.setColorAt(1.0, QColor(86, 220, 255, int(alpha * 2.1 * glow)))
            p.setBrush(beam)
            beam_path = QPainterPath()
            beam_path.moveTo(cx - rx * top_w, cy + radius * 0.5)
            beam_path.lineTo(cx + rx * top_w, cy + radius * 0.5)
            beam_path.lineTo(cx + rx * 0.62 * spread, floor_y)
            beam_path.lineTo(cx - rx * 0.62 * spread, floor_y)
            beam_path.closeSubpath()
            p.drawPath(beam_path)

        # Concentric holographic rings.
        rings = ((1.00, 1.7, 0.50), (0.86, 1.2, 0.32), (0.70, 1.4, 0.46), (0.54, 1.1, 0.30), (0.36, 1.8, 0.78), (0.20, 1.4, 0.85))
        for scale, width, alpha in rings:
            k = scale * rx
            grad = QLinearGradient(cx - k, 0, cx + k, 0)
            a = alpha * (0.72 + 0.28 * energy) * glow
            grad.setColorAt(0.0, _with_alpha(_CYAN, a))
            grad.setColorAt(0.5, _with_alpha(_mix(_BLUE, _CYAN, 0.55), a))
            grad.setColorAt(1.0, _with_alpha(_mix(_VIOLET, _BLUE, 0.35 - violet * 0.35), a * (0.75 + violet * 0.35)))
            w_px = width if not compact else max(1.0, width * 0.7)
            # glow
            glow_pen = QPen(QBrush(_with_alpha(_CYAN, a * 0.16)), w_px * 4.0)
            glow_pen.setCosmetic(True)
            p.setPen(glow_pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, floor_y), k, k * (ry / rx))
            pen = QPen(QBrush(grad), w_px)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.drawEllipse(QPointF(cx, floor_y), k, k * (ry / rx))

        # Slowly rotating sweep ticks on the outer ring.
        if not compact:
            p.setPen(QPen(qc("#7FE4FF", 0.5 * glow), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for i in range(48):
                ang = i * math.tau / 48 + t * 0.12
                inner = 0.965 if i % 4 else 0.945
                x1 = cx + math.cos(ang) * rx * inner
                y1 = floor_y + math.sin(ang) * rx * (ry / rx) * inner
                x2 = cx + math.cos(ang) * rx * 1.01
                y2 = floor_y + math.sin(ang) * rx * (ry / rx) * 1.01
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        p.restore()

    def _paint_floor_spark(
        self, p: QPainter, cx: float, cy: float, floor_y: float, radius: float,
        energy: float, glow: float, breath: float,
    ) -> None:
        # Bright filament linking the bottom vertex of the crystal to its base.
        bottom = floor_y - radius * 0.9
        grad = QLinearGradient(cx, cy + radius * 0.7, cx, floor_y)
        grad.setColorAt(0.0, qc("#9FEAFF", 0.0))
        grad.setColorAt(0.45, qc("#9FEAFF", 0.55 * glow))
        grad.setColorAt(1.0, qc("#FFFFFF", 0.95 * glow))
        p.setPen(QPen(QBrush(grad), 1.6))
        p.drawLine(QPointF(cx, bottom), QPointF(cx, floor_y))
        p.setPen(QPen(qc("#36D8FF", 0.12 * glow), 7.0))
        p.drawLine(QPointF(cx, bottom + radius * 0.15), QPointF(cx, floor_y))

        # Hot spot where the filament meets the floor.
        hot = QRadialGradient(QPointF(cx, floor_y), radius * 0.62)
        hot.setColorAt(0.0, QColor(220, 250, 255, int(210 * glow)))
        hot.setColorAt(0.25, QColor(90, 220, 255, int(120 * glow)))
        hot.setColorAt(1.0, QColor(40, 140, 255, 0))
        p.save()
        p.translate(cx, floor_y)
        p.scale(1.0, 0.42)
        p.translate(-cx, -floor_y)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(hot)
        p.drawEllipse(QPointF(cx, floor_y), radius * 0.62, radius * 0.62)
        p.restore()

    def _paint_halo_rings(
        self, p: QPainter, cx: float, cy: float, radius: float, violet: float, t: float, glow: float,
    ) -> None:
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Fine concentric circles.
        for k, alpha, dash in ((1.62, 0.22, False), (1.9, 0.14, False), (2.16, 0.16, True)):
            color = _with_alpha(_mix(_CYAN, _VIOLET, violet * 0.6), alpha * glow)
            pen = QPen(color, 1.1)
            if dash:
                pen.setDashPattern([2.0, 7.0])
                pen.setDashOffset(t * 2.0)
            p.setPen(pen)
            r = radius * k
            p.drawEllipse(QPointF(cx, cy), r, r)

        # Rotating segmented arcs.
        for base_angle, r_k, span, alpha in ((t * 7.0, 1.76, 62, 0.50), (-t * 5.0 + 130, 2.02, 46, 0.36), (t * 9.0 + 240, 2.24, 30, 0.28)):
            r = radius * r_k
            rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
            pen = QPen(_with_alpha(_mix(_CYAN, _VIOLET, violet * 0.8), alpha * glow), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, int(base_angle * 16), int(span * 16))

        # Tick ring.
        p.setPen(QPen(qc("#69DCFF", 0.28 * glow), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        r_in, r_out = radius * 1.90, radius * 1.935
        for i in range(72):
            ang = i * math.tau / 72 - t * 0.05
            if i % 6 in (0, 1):
                continue
            p.drawLine(
                QPointF(cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in),
                QPointF(cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out),
            )
        p.restore()

    def _paint_orbits(
        self, p: QPainter, cx: float, cy: float, radius: float, violet: float,
        energy: float, t: float, compact: bool = False,
    ) -> None:
        orbits = (
            (-24.0, 0.30, 1.46, _CYAN, _BLUE, 0.42, 1.0),
            (27.0, 0.34, 1.36, _mix(_BLUE, _VIOLET, 0.55 + violet * 0.3), _VIOLET, -0.34, 0.9),
            (-7.0, 0.20, 1.82, _BLUE, _CYAN, 0.22, 0.55),
        )
        px = max(1.0, radius / 78.0)
        for index, (angle_deg, squash, r_k, col_a, col_b, speed, alpha) in enumerate(orbits):
            if compact and index == 2:
                continue
            p.save()
            p.translate(cx, cy)
            p.rotate(angle_deg)
            p.scale(1.0, squash)
            r = radius * r_k
            rect = QRectF(-r, -r, 2 * r, 2 * r)

            base = QPen(_with_alpha(_mix(col_a, col_b, 0.5), 0.32 * alpha), 1.3 * px)
            base.setCosmetic(True)
            p.setPen(base)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(rect)

            # Comet trail following a bright head around the ring.
            head = (t * speed * 70.0 + index * 120.0) % 360.0
            segments = 14
            for s in range(segments):
                frac = 1.0 - s / segments
                seg_span = 5.2
                start = head - (s + 1) * seg_span
                color = _mix(col_a, col_b, 1.0 - frac)
                trail_alpha = (frac ** 1.8) * 0.9 * alpha * (0.7 + 0.3 * energy)
                pen = QPen(_with_alpha(color, trail_alpha), (1.4 + 2.4 * frac) * px, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                pen.setCosmetic(True)
                p.setPen(pen)
                p.drawArc(rect, int(start * 16), int((seg_span + 0.8) * 16))
            p.restore()

            # Bright head dot (unscaled coordinates).
            rad = math.radians(angle_deg)
            hx_local = math.cos(math.radians(head)) * r
            hy_local = math.sin(math.radians(head)) * r * squash
            hx = cx + hx_local * math.cos(rad) - hy_local * math.sin(rad)
            hy = cy + hx_local * math.sin(rad) + hy_local * math.cos(rad)
            head_color = _mix(col_a, col_b, 0.3)
            glow_r = (5.0 + 2.0 * energy) * px
            halo = QRadialGradient(QPointF(hx, hy), glow_r * 2.2)
            halo.setColorAt(0.0, _with_alpha(head_color, 0.75))
            halo.setColorAt(1.0, _with_alpha(head_color, 0.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(hx, hy), glow_r * 2.2, glow_r * 2.2)
            p.setBrush(QColor("#F2FDFF"))
            p.drawEllipse(QPointF(hx, hy), 2.1 * px, 2.1 * px)

    def _project(
        self, v: tuple[float, float, float], matrix: tuple[tuple[float, float, float], ...],
        cx: float, cy: float, radius: float,
    ) -> tuple[float, float, float]:
        x, y, z = _rotate(v, matrix)
        persp = 3.6 / (3.6 - z)
        return cx + x * radius * persp * 0.86, cy + y * radius * persp * 0.86, z

    def _paint_polyhedron(
        self, p: QPainter, cx: float, cy: float, radius: float, violet: float,
        energy: float, glow: float, t: float, compact: bool = False,
    ) -> None:
        px = max(1.0, radius / 80.0)
        pulse_rate = self._pulse_rate

        outer_matrix = _rotation(0.36 + 0.06 * math.sin(t * 0.4), t * 0.30, 0.10 * math.sin(t * 0.23))
        inner_matrix = _rotation(-0.30, -t * 0.52, 0.2)

        outer_proj = [self._project(v, outer_matrix, cx, cy, radius) for v in _ICO_VERTS]
        inner_proj = [self._project((v[0] * 0.52, v[1] * 0.52, v[2] * 0.52), inner_matrix, cx, cy, radius) for v in _OCTA_VERTS]

        edge_colors: list[QColor] = []
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)

        # 1. Outer wireframe, back edges first.
        outer_edges = []
        for i, j in _ICO_EDGES:
            depth = (outer_proj[i][2] + outer_proj[j][2]) * 0.5
            outer_edges.append((depth, i, j))
        outer_edges.sort(key=lambda item: item[0])

        front_edges: list[tuple[float, int, int]] = []
        for depth, i, j in outer_edges:
            front_factor = clamp((depth + 1.0) * 0.5)
            if depth >= -0.05:
                front_edges.append((depth, i, j))
                continue
            self._draw_lattice_edge(p, outer_proj[i], outer_proj[j], front_factor, violet, energy, glow, px, t, back=True)

        # 2. Inner octahedron: translucent crystal faces + bright ribs.
        faces = []
        for a, b, c in _OCTA_FACES:
            ax, ay, az = inner_proj[a]
            bx, by, bz = inner_proj[b]
            cx2, cy2, cz2 = inner_proj[c]
            normal_z = (bx - ax) * (cy2 - ay) - (by - ay) * (cx2 - ax)
            faces.append((normal_z, a, b, c))
        faces.sort(key=lambda item: item[0])

        for normal_z, a, b, c in faces:
            if normal_z <= 0:
                continue
            facing = clamp(normal_z / (radius * radius * 0.16))
            fill = _mix(_CYAN, _VIOLET, violet * 0.82)
            alpha = (0.07 + 0.10 * facing) * (0.8 + 0.35 * energy) * glow
            poly = QPolygonF([QPointF(*inner_proj[k][:2]) for k in (a, b, c)])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_with_alpha(fill, alpha))
            p.drawPolygon(poly)

        inner_edge_color = _mix(_CYAN_LIGHT, _VIOLET, 0.25 + violet * 0.55)
        for a, b, c in _OCTA_FACES:
            for u, v in ((a, b), (b, c), (c, a)):
                p.setPen(QPen(_with_alpha(inner_edge_color, 0.13 * glow), 4.5 * px, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(*inner_proj[u][:2]), QPointF(*inner_proj[v][:2]))
                p.setPen(QPen(_with_alpha(inner_edge_color, 0.72), 1.15 * px, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(*inner_proj[u][:2]), QPointF(*inner_proj[v][:2]))

        # 3. Central energy glow.
        breath = 0.5 + 0.5 * math.sin(t * 1.6 * pulse_rate)
        glow_radius = radius * (0.50 + 0.07 * breath) * (0.9 + 0.16 * energy)
        heat = QRadialGradient(QPointF(cx, cy), glow_radius)
        center_col = _mix(QColor("#E9FBFF"), QColor("#E3D8FF"), violet * 0.6)
        heat.setColorAt(0.0, _with_alpha(center_col, (0.92 + 0.08 * breath) * min(1.0, glow * 0.85)))
        heat.setColorAt(0.28, _with_alpha(_mix(_CYAN_LIGHT, _VIOLET, violet * 0.7), 0.58 * glow))
        heat.setColorAt(0.62, _with_alpha(_mix(_CYAN, _VIOLET, violet), 0.20 * glow))
        heat.setColorAt(1.0, _with_alpha(_CYAN, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(heat)
        p.drawEllipse(QPointF(cx, cy), glow_radius, glow_radius)

        # 4. Outer wireframe front edges.
        for depth, i, j in front_edges:
            front_factor = clamp((depth + 1.0) * 0.5)
            self._draw_lattice_edge(p, outer_proj[i], outer_proj[j], front_factor, violet, energy, glow, px, t, back=False)

        # 5. Vertices.
        for x, y, z in outer_proj:
            depth = clamp((z + 1.0) * 0.5)
            vertex_color = _mix(_CYAN_LIGHT, QColor("#FFFFFF"), 0.35 + 0.45 * depth)
            draw_dot(p, QPointF(x, y), (1.55 + 1.15 * depth) * px, _with_alpha(vertex_color, 0.55 + 0.45 * depth), glow=0.7 * depth * glow)

        # 6. Lens flare star at the very centre.
        self._draw_flare(p, cx, cy, radius, energy, glow, breath, violet)
        p.restore()

    def _draw_lattice_edge(
        self, p: QPainter, a: tuple[float, float, float], b: tuple[float, float, float],
        front_factor: float, violet: float, energy: float, glow: float, px: float, t: float, *, back: bool,
    ) -> None:
        tint = clamp(violet * 0.9 + (1.0 - front_factor) * 0.16)
        base = _mix(_CYAN, _VIOLET, tint)
        if front_factor > 0.55:
            base = _mix(base, QColor("#C9F4FF"), (front_factor - 0.55) * 0.55)

        shimmer = 0.88 + 0.12 * math.sin(t * 2.3 + (a[0] + b[1]) * 0.05)
        if back:
            alpha = (0.20 + 0.16 * front_factor) * (0.7 + 0.35 * energy) * glow
            core_w = 0.85 * px
            glow_w = 3.0 * px
        else:
            alpha = (0.55 + 0.45 * front_factor) * shimmer * min(1.15, 0.72 + 0.3 * energy + 0.12 * glow)
            core_w = (1.15 + 0.55 * front_factor) * px
            glow_w = (4.2 + 2.6 * front_factor) * px

        pt_a = QPointF(a[0], a[1])
        pt_b = QPointF(b[0], b[1])
        p.setPen(QPen(_with_alpha(base, alpha * 0.20), glow_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(pt_a, pt_b)
        p.setPen(QPen(_with_alpha(base, alpha), core_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(pt_a, pt_b)

    def _draw_flare(
        self, p: QPainter, cx: float, cy: float, radius: float, energy: float, glow: float, breath: float, violet: float,
    ) -> None:
        strength = (0.55 + 0.25 * breath) * min(1.25, glow) * (0.8 + 0.2 * energy)
        px = max(1.0, radius / 80.0)
        long = radius * 1.65
        short = radius * 0.55
        tint = _mix(QColor("#E8FBFF"), QColor("#E8DCFF"), violet * 0.5)

        for length, width, alpha, horizontal in (
            (long, 1.5 * px, 0.75 * strength, True),
            (long * 0.86, 1.5 * px, 0.65 * strength, False),
            (short, 1.0 * px, 0.35 * strength, True),
            (short * 0.7, 1.0 * px, 0.3 * strength, False),
        ):
            if horizontal:
                grad = QLinearGradient(cx - length, cy, cx + length, cy)
            else:
                grad = QLinearGradient(cx, cy - length, cx, cy + length)
            grad.setColorAt(0.0, _with_alpha(tint, 0.0))
            grad.setColorAt(0.5, _with_alpha(tint, alpha))
            grad.setColorAt(1.0, _with_alpha(tint, 0.0))
            p.setPen(QPen(QBrush(grad), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if horizontal:
                p.drawLine(QPointF(cx - length, cy), QPointF(cx + length, cy))
            else:
                p.drawLine(QPointF(cx, cy - length), QPointF(cx, cy + length))

        core = QRadialGradient(QPointF(cx, cy), radius * 0.16)
        core.setColorAt(0.0, QColor(255, 255, 255, int(245 * min(1.0, strength))))
        core.setColorAt(0.4, QColor(160, 236, 255, int(140 * min(1.0, strength))))
        core.setColorAt(1.0, QColor(0, 180, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core)
        rr = radius * 0.16
        p.drawEllipse(QPointF(cx, cy), rr, rr)

    def _paint_particles(
        self, p: QPainter, cx: float, cy: float, radius: float, violet: float, t: float, glow: float,
    ) -> None:
        p.save()
        for particle in self._particles:
            ang = particle.angle + t * particle.speed * self._particle_speed * 0.55
            r = radius * particle.radius * (1.0 + 0.06 * math.sin(t * 0.5 + particle.phase))
            x = cx + math.cos(ang) * r
            y = cy + math.sin(ang) * r * particle.squash * 0.78 + math.sin(t * particle.vy + particle.phase) * radius * 0.06
            twinkle = 0.5 + 0.5 * math.sin(t * particle.vy * 1.8 * self._particle_speed + particle.phase)
            alpha = (0.18 + 0.62 * twinkle) * clamp(glow, 0.6, 1.2)
            # In thinking state violet particles become dominant.
            mix = clamp(particle.bias * 0.5 + violet * 0.85 + 0.08)
            color = _mix(_CYAN_LIGHT, _VIOLET, mix)
            size = particle.size * max(0.85, radius / 95.0)
            draw_dot(p, QPointF(x, y), size, _with_alpha(color, alpha), glow=0.45 if particle.size > 1.4 else 0.0)
        p.restore()

    def _paint_state_fx(self, p: QPainter, cx: float, cy: float, radius: float, t: float, breath: float) -> None:
        state = self._state
        if state == CoreState.LISTENING:
            # Calm expanding sonar rings.
            period = 1.7
            for offset in (0.0, 0.5):
                phase = (t / period + offset) % 1.0
                r = radius * (1.15 + phase * 1.15)
                alpha = (1.0 - phase) ** 1.6 * 0.42 * (phase ** 0.35)
                pen = QPen(qc("#3FDCFF", alpha), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), r, r)
        elif state == CoreState.EXECUTING:
            # Quick energy ripples.
            period = 0.85
            for offset in (0.0, 0.33, 0.66):
                phase = (t / period + offset) % 1.0
                r = radius * (1.05 + phase * 0.95)
                alpha = (1.0 - phase) ** 1.4 * 0.5
                pen = QPen(qc("#8FEAFF", alpha), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), r, r)
        elif state == CoreState.THINKING:
            # Three faint violet motes circling tightly for a contemplative feel.
            for k in range(3):
                ang = t * 1.7 + k * math.tau / 3
                r = radius * 0.82
                x = cx + math.cos(ang) * r
                y = cy + math.sin(ang) * r * 0.42
                draw_dot(p, QPointF(x, y), max(1.6, radius * 0.022), qc("#C3A8FF", 0.85), glow=1.0)
