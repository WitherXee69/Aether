from __future__ import annotations

import math
import random

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from ui.motion import motion
from ui.painting import clamp, clear_translucent

_WRAP = 1.14
_FADE = 0.085

_PETAL_TINTS: dict[str, tuple[int, int, int]] = {
    "pink": (255, 168, 208),
    "pale": (255, 218, 236),
    "teal": (116, 232, 226),
}


def _build_dynamic_specs() -> tuple[dict, ...]:
    """Deterministic drift specs for petals and glowing motes."""
    rng = random.Random(2024)
    petals: list[dict] = []
    for _ in range(18):
        tint = rng.choice(("pink", "pale", "teal")) if rng.random() < 0.6 else rng.choice(("pink", "pale"))
        petals.append(
            {
                "kind": "petal",
                "tint": tint,
                "x0": rng.uniform(0.0, _WRAP),
                "y0": rng.uniform(0.0, _WRAP),
                "vx": rng.uniform(-0.011, 0.015),
                "vy": rng.uniform(0.010, 0.026),
                "size": rng.uniform(14.0, 27.0),
                "alpha": rng.uniform(0.15, 0.36),
                "sway": rng.uniform(7.0, 22.0),
                "sway_freq": rng.uniform(0.35, 0.95),
                "phase": rng.uniform(0.0, math.tau),
                "rot0": rng.uniform(-180.0, 180.0),
                "spin": rng.uniform(-16.0, 16.0),
            }
        )
    motes: list[dict] = []
    for _ in range(10):
        motes.append(
            {
                "kind": "mote",
                "tint": rng.choice(("teal", "pink", "teal")),
                "x0": rng.uniform(0.0, _WRAP),
                "y0": rng.uniform(0.0, _WRAP),
                "vx": rng.uniform(-0.006, 0.006),
                "vy": rng.uniform(-0.024, -0.010),
                "size": rng.uniform(7.0, 14.0),
                "alpha": rng.uniform(0.30, 0.62),
                "sway": rng.uniform(9.0, 26.0),
                "sway_freq": rng.uniform(0.22, 0.62),
                "phase": rng.uniform(0.0, math.tau),
                "rot0": 0.0,
                "spin": 0.0,
            }
        )
    return tuple(petals + motes)


_DYNAMIC = _build_dynamic_specs()


def _make_petal_sprite(rgb: tuple[int, int, int]) -> QPixmap:
    size = 128
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    cx = size * 0.5
    base_y = size * 0.88
    length = size * 0.76
    half_w = size * 0.31
    path = QPainterPath()
    path.moveTo(cx, base_y)
    path.cubicTo(
        cx - half_w * 1.05, base_y - length * 0.34,
        cx - half_w * 0.98, base_y - length * 0.76,
        cx - half_w * 0.30, base_y - length * 0.98,
    )
    path.quadTo(cx - half_w * 0.10, base_y - length * 0.86, cx, base_y - length * 0.78)
    path.quadTo(cx + half_w * 0.10, base_y - length * 0.86, cx + half_w * 0.30, base_y - length * 0.98)
    path.cubicTo(
        cx + half_w * 0.98, base_y - length * 0.76,
        cx + half_w * 1.05, base_y - length * 0.34,
        cx, base_y,
    )
    path.closeSubpath()

    r, g, b = rgb
    grad = QLinearGradient(0.0, base_y, 0.0, base_y - length)
    grad.setColorAt(0.0, QColor(int(r * 0.86), int(g * 0.76), int(b * 0.86), 205))
    grad.setColorAt(0.45, QColor(r, g, b, 232))
    grad.setColorAt(0.82, QColor(int(r + (255 - r) * 0.45), int(g + (255 - g) * 0.45), int(b + (255 - b) * 0.45), 238))
    grad.setColorAt(1.0, QColor(255, 246, 251, 240))
    p.setPen(QPen(QColor(255, 255, 255, 50), 1.2))
    p.setBrush(grad)
    p.drawPath(path)

    vein = QLinearGradient(0.0, base_y, 0.0, base_y - length * 0.8)
    vein.setColorAt(0.0, QColor(255, 255, 255, 0))
    vein.setColorAt(0.55, QColor(255, 255, 255, 66))
    p.setPen(QPen(vein, 1.0))
    p.drawLine(QPointF(cx, base_y - length * 0.12), QPointF(cx, base_y - length * 0.74))
    p.end()
    return pm


def _make_mote_sprite(rgb: tuple[int, int, int]) -> QPixmap:
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QPointF(size * 0.5, size * 0.5)
    r, g, b = rgb
    grad = QRadialGradient(c, size * 0.5)
    grad.setColorAt(0.0, QColor(255, 255, 255, 220))
    grad.setColorAt(0.28, QColor(r, g, b, 170))
    grad.setColorAt(1.0, QColor(r, g, b, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawEllipse(c, size * 0.5, size * 0.5)
    p.end()
    return pm


class WindowShell(QWidget):
    """Paints the animated window backdrop above a cached static base."""

    FRAME_MS = 33
    INSET = 0.8

    def __init__(self, parent: QWidget | None = None, radius: float = 20.0) -> None:
        super().__init__(parent)
        self._radius = radius
        self._framed = radius > 0.5
        self._base: QPixmap | None = None
        self._glow: QPixmap | None = None
        self._glow_pad: float = 0.0
        self._frame: QPixmap | None = None
        self._cache_key: tuple[int, int, float, float] | None = None
        self._sprites: dict[str, QPixmap] | None = None
        self._t = 0.0

        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(self.FRAME_MS)
        self._timer.timeout.connect(self._tick)
        motion.enabledChanged.connect(self._on_motion_changed)

    # -------------------------------------------------------------- public

    def set_radius(self, radius: float) -> None:
        if radius != self._radius:
            self._radius = radius
            self._framed = radius > 0.5
            self._invalidate()
            self.update()

    def animation_running(self) -> bool:
        return self._timer.isActive()

    # ---------------------------------------------------------- lifecycle

    def _invalidate(self) -> None:
        self._cache_key = None
        self._base = None
        self._glow = None
        self._glow_pad = 0.0
        self._frame = None

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._invalidate()
        super().resizeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if motion.enabled:
            self._start()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def _start(self) -> None:
        if not self._timer.isActive():
            self._elapsed.restart()
            self._timer.start()

    def _on_motion_changed(self, enabled: bool) -> None:
        if enabled:
            if self.isVisible():
                self._start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        elapsed = self._elapsed.restart()
        dt = clamp(elapsed / 1000.0, 0.0, 0.1)
        if dt <= 0.0:
            return
        self._t += dt
        self.update()

    # ------------------------------------------------------------- painting

    def _ensure_sprites(self) -> None:
        if self._sprites is None:
            self._sprites = {
                **{f"petal_{name}": _make_petal_sprite(rgb) for name, rgb in _PETAL_TINTS.items()},
                **{f"mote_{name}": _make_mote_sprite(rgb) for name, rgb in _PETAL_TINTS.items()},
            }

    def paintEvent(self, event) -> None:  # noqa: N802
        w, h = self.width(), self.height()
        if w < 4 or h < 4:
            return
        dpr = float(self.devicePixelRatioF())
        key = (w, h, dpr, self._radius)
        if self._base is None or self._cache_key != key:
            self._build_caches(w, h, dpr)
            self._cache_key = key
        self._ensure_sprites()

        W, H = float(w), float(h)
        p = QPainter(self)
        clear_translucent(p, QRectF(0.0, 0.0, W, H))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        clip = QPainterPath()
        if self._framed:
            clip.addRoundedRect(QRectF(0.0, 0.0, W, H), self._radius, self._radius)
        else:
            clip.addRect(QRectF(0.0, 0.0, W, H))
        p.setClipPath(clip)

        p.drawPixmap(0, 0, self._base)

        t = self._t if motion.enabled else 0.0
        breath = 0.86 + 0.14 * math.sin(t * 0.42)
        drift_x = math.sin(t * 0.16) * W * 0.006
        drift_y = math.cos(t * 0.12) * H * 0.008
        pad = self._glow_pad
        p.save()
        p.setOpacity(breath)
        p.drawPixmap(QPointF(drift_x - pad, drift_y - pad), self._glow)
        p.restore()

        self._draw_dynamic(p, W, H, t)
        p.setOpacity(1.0)
        if self._frame is not None:
            p.drawPixmap(0, 0, self._frame)
        p.end()

    def _new_layer(self, w: int, h: int, dpr: float) -> QPixmap:
        pm = QPixmap(int(math.ceil(w * dpr)), int(math.ceil(h * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        return pm

    def _build_caches(self, w: int, h: int, dpr: float) -> None:
        W, H = float(w), float(h)
        inset = self.INSET
        r = self._radius

        # ---- static base: deep plum gradient, violet depth, silk sheen, floor
        base = self._new_layer(w, h, dpr)
        p = QPainter(base)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = QLinearGradient(0, 0, W * 0.35, H)
        bg.setColorAt(0.0, QColor("#2B1036"))
        bg.setColorAt(0.34, QColor("#1C0C27"))
        bg.setColorAt(0.68, QColor("#120719"))
        bg.setColorAt(1.0, QColor("#0A0410"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRect(QRectF(0, 0, W, H))

        violet = QRadialGradient(QPointF(W * 0.34, H * 0.96), W * 0.46)
        violet.setColorAt(0.0, QColor(150, 76, 232, 46))
        violet.setColorAt(0.5, QColor(110, 56, 200, 18))
        violet.setColorAt(1.0, QColor(90, 44, 170, 0))
        p.setBrush(violet)
        p.drawRect(QRectF(0, 0, W, H))

        sheen = QLinearGradient(W * 0.74, 0, W * 0.06, H * 0.68)
        sheen.setColorAt(0.0, QColor(255, 214, 234, 0))
        sheen.setColorAt(0.44, QColor(255, 214, 234, 18))
        sheen.setColorAt(0.62, QColor(255, 214, 234, 0))
        p.setBrush(sheen)
        p.drawRect(QRectF(0, 0, W, H))

        floor = QLinearGradient(0, H * 0.52, 0, H)
        floor.setColorAt(0.0, QColor(8, 3, 12, 0))
        floor.setColorAt(0.55, QColor(8, 3, 12, 72))
        floor.setColorAt(1.0, QColor(6, 2, 10, 198))
        p.setBrush(floor)
        p.drawRect(QRectF(0, H * 0.52, W, H * 0.48))
        p.end()
        self._base = base

        # ---- animated glow layer: sakura bloom, hot spot, cyber teal glows
        # Pad the layer past the shell bounds so the drifting bloom never
        # uncovers the dark base along the edges or rounded corners.
        pad = float(math.ceil(max(W * 0.006, H * 0.008)) + 2.0)
        self._glow_pad = pad
        glow = QPixmap(
            int(math.ceil((w + 2.0 * pad) * dpr)),
            int(math.ceil((h + 2.0 * pad) * dpr)),
        )
        glow.setDevicePixelRatio(dpr)
        glow.fill(Qt.GlobalColor.transparent)
        p = QPainter(glow)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(pad, pad)
        extended = QRectF(-pad, -pad, W + 2.0 * pad, H + 2.0 * pad)
        bloom_radius = max(W * 0.56, H * 0.78)
        bloom = QRadialGradient(QPointF(W * 0.74, H * 0.06), bloom_radius)
        bloom.setColorAt(0.0, QColor(255, 111, 174, 200))
        bloom.setColorAt(0.20, QColor(238, 86, 162, 136))
        bloom.setColorAt(0.46, QColor(172, 58, 150, 60))
        bloom.setColorAt(0.74, QColor(98, 36, 112, 18))
        bloom.setColorAt(1.0, QColor(80, 30, 100, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bloom)
        p.drawRect(extended)

        hot = QRadialGradient(QPointF(W * 0.76, H * 0.05), W * 0.25)
        hot.setColorAt(0.0, QColor(255, 194, 224, 80))
        hot.setColorAt(0.55, QColor(255, 150, 198, 30))
        hot.setColorAt(1.0, QColor(255, 150, 198, 0))
        p.setBrush(hot)
        p.drawRect(extended)

        teal = QRadialGradient(QPointF(W * 0.04, H * 0.86), W * 0.44)
        teal.setColorAt(0.0, QColor(72, 224, 218, 58))
        teal.setColorAt(0.38, QColor(58, 190, 188, 20))
        teal.setColorAt(1.0, QColor(50, 170, 170, 0))
        p.setBrush(teal)
        p.drawRect(extended)

        corner = QRadialGradient(QPointF(W * 0.98, H * 0.99), W * 0.30)
        corner.setColorAt(0.0, QColor(80, 224, 220, 40))
        corner.setColorAt(0.55, QColor(60, 176, 190, 13))
        corner.setColorAt(1.0, QColor(50, 150, 170, 0))
        p.setBrush(corner)
        p.drawRect(extended)
        p.end()
        self._glow = glow

        # ---- static frame: pink-to-teal border and top hairline
        if not self._framed:
            self._frame = None
            return
        frame = self._new_layer(w, h, dpr)
        border_path = QPainterPath()
        border_path.addRoundedRect(
            QRectF(inset, inset, W - 2 * inset, H - 2 * inset),
            max(0.0, r - inset),
            max(0.0, r - inset),
        )
        p = QPainter(frame)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setBrush(Qt.BrushStyle.NoBrush)
        border = QLinearGradient(0, 0, W, H)
        border.setColorAt(0.0, QColor(255, 206, 230, 176))
        border.setColorAt(0.24, QColor(255, 122, 182, 138))
        border.setColorAt(0.52, QColor(150, 98, 214, 92))
        border.setColorAt(0.80, QColor(96, 226, 222, 96))
        border.setColorAt(1.0, QColor(130, 240, 234, 118))
        p.setPen(QPen(border, 1.25))
        p.drawPath(border_path)

        top = QLinearGradient(W * 0.04, 0, W * 0.96, 0)
        top.setColorAt(0.0, QColor(255, 226, 240, 0))
        top.setColorAt(0.16, QColor(255, 226, 240, 92))
        top.setColorAt(0.5, QColor(255, 240, 247, 138))
        top.setColorAt(0.84, QColor(210, 246, 244, 74))
        top.setColorAt(1.0, QColor(210, 246, 244, 0))
        p.setPen(QPen(top, 1.2))
        p.drawLine(QPointF(W * 0.04, inset + 1.2), QPointF(W * 0.96, inset + 1.2))
        p.end()
        self._frame = frame

    def _draw_dynamic(self, p: QPainter, W: float, H: float, t: float) -> None:
        sprites = self._sprites or {}
        scale = W / 1536.0
        for spec in _DYNAMIC:
            cyc_x = (spec["x0"] + spec["vx"] * t) % _WRAP
            cyc_y = (spec["y0"] + spec["vy"] * t) % _WRAP
            edge = min(cyc_x, _WRAP - cyc_x, cyc_y, _WRAP - cyc_y)
            fade = clamp(edge / _FADE)
            if fade <= 0.01:
                continue
            x = (cyc_x - 0.07) * W + math.sin(t * spec["sway_freq"] + spec["phase"]) * spec["sway"] * scale
            y = (cyc_y - 0.07) * H
            alpha = spec["alpha"] * fade
            size = spec["size"] * scale
            if spec["kind"] == "mote":
                alpha *= 0.72 + 0.28 * math.sin(t * 1.6 + spec["phase"])
                sprite = sprites.get(f"mote_{spec['tint']}")
                if sprite is None:
                    continue
                p.save()
                p.setOpacity(clamp(alpha))
                p.drawPixmap(QRectF(x - size * 0.5, y - size * 0.5, size, size), sprite, QRectF(sprite.rect()))
                p.restore()
            else:
                sprite = sprites.get(f"petal_{spec['tint']}")
                if sprite is None:
                    continue
                p.save()
                p.translate(x, y)
                p.rotate(spec["rot0"] + spec["spin"] * t)
                p.setOpacity(clamp(alpha))
                p.drawPixmap(QRectF(-size * 0.5, -size * 0.5, size, size), sprite, QRectF(sprite.rect()))
                p.restore()
