from __future__ import annotations

import math
from itertools import combinations

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainterPath

from ui.painting import clamp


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
