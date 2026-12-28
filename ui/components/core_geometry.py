from __future__ import annotations

import math
import random

from PySide6.QtGui import QColor

from ui.painting import clamp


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
