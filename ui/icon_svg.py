from __future__ import annotations

import math
import re
from functools import lru_cache

from PySide6.QtGui import QPainterPath


# ---------------------------------------------------------------------------
# SVG path parsing (M L H V C S Q T A Z, absolute and relative)
# ---------------------------------------------------------------------------

_TOKEN = re.compile(
    r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
)


def _vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
    dot = ux * vx + uy * vy
    length = math.hypot(ux, uy) * math.hypot(vx, vy)
    if length == 0:
        return 0.0
    ratio = max(-1.0, min(1.0, dot / length))
    angle = math.acos(ratio)
    if ux * vy - uy * vx < 0:
        angle = -angle
    return angle


def _arc_to_cubics(
    x1: float,
    y1: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: bool,
    sweep: bool,
    x2: float,
    y2: float,
) -> list[tuple[float, float, float, float, float, float]]:
    """Convert an SVG elliptical arc to cubic bezier segments."""
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [(x1, y1, x2, y2, x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg)
    cosphi, sinphi = math.cos(phi), math.sin(phi)

    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cosphi * dx + sinphi * dy
    y1p = -sinphi * dx + cosphi * dy

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1:
        scale = math.sqrt(lam)
        rx *= scale
        ry *= scale

    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large_arc == sweep:
        coef = -coef

    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cosphi * cxp - sinphi * cyp + (x1 + x2) / 2.0
    cy = sinphi * cxp + cosphi * cyp + (y1 + y2) / 2.0

    theta1 = _vec_angle(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    delta = _vec_angle(
        (x1p - cxp) / rx,
        (y1p - cyp) / ry,
        (-x1p - cxp) / rx,
        (-y1p - cyp) / ry,
    )
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi

    segments = max(1, int(math.ceil(abs(delta) / (math.pi / 2))))
    step = delta / segments
    segments_out: list[tuple[float, float, float, float, float, float]] = []

    def point(theta: float) -> tuple[float, float]:
        return (
            cx + rx * math.cos(theta) * cosphi - ry * math.sin(theta) * sinphi,
            cy + rx * math.cos(theta) * sinphi + ry * math.sin(theta) * cosphi,
        )

    def deriv(theta: float) -> tuple[float, float]:
        return (
            -rx * math.sin(theta) * cosphi - ry * math.cos(theta) * sinphi,
            -rx * math.sin(theta) * sinphi + ry * math.cos(theta) * cosphi,
        )

    for i in range(segments):
        t1 = theta1 + i * step
        t2 = t1 + step
        alpha = 4.0 / 3.0 * math.tan((t2 - t1) / 4.0)
        p1x, p1y = point(t1)
        p2x, p2y = point(t2)
        d1x, d1y = deriv(t1)
        d2x, d2y = deriv(t2)
        segments_out.append(
            (
                p1x + alpha * d1x,
                p1y + alpha * d1y,
                p2x - alpha * d2x,
                p2y - alpha * d2y,
                p2x,
                p2y,
            )
        )
    return segments_out


@lru_cache(maxsize=256)
def parse_svg_path(data: str) -> QPainterPath:
    tokens = _TOKEN.findall(data)
    path = QPainterPath()
    i = 0
    cx = cy = sx = sy = 0.0
    prev_ctrl: tuple[float, float] | None = None
    prev_cmd = ""
    cmd: str | None = None

    def number() -> float:
        nonlocal i
        value = float(tokens[i])
        i += 1
        return value

    while i < len(tokens):
        token = tokens[i]
        if token.isalpha():
            cmd = token
            i += 1
            if cmd in "Zz":
                path.closeSubpath()
                cx, cy = sx, sy
                prev_ctrl = None
                prev_cmd = "Z"
                continue
        if cmd is None:
            break
        rel = cmd.islower()
        op = cmd.upper()

        if op == "M":
            x, y = number(), number()
            if rel:
                x, y = x + cx, y + cy
            path.moveTo(x, y)
            cx, cy = sx, sy = x, y
            cmd = "l" if rel else "L"
            prev_ctrl = None
        elif op == "L":
            x, y = number(), number()
            if rel:
                x, y = x + cx, y + cy
            path.lineTo(x, y)
            cx, cy = x, y
            prev_ctrl = None
        elif op == "H":
            x = number() + (cx if rel else 0.0)
            path.lineTo(x, cy)
            cx = x
            prev_ctrl = None
        elif op == "V":
            y = number() + (cy if rel else 0.0)
            path.lineTo(cx, y)
            cy = y
            prev_ctrl = None
        elif op == "C":
            x1, y1 = number(), number()
            x2, y2 = number(), number()
            x, y = number(), number()
            if rel:
                x1, y1 = x1 + cx, y1 + cy
                x2, y2 = x2 + cx, y2 + cy
                x, y = x + cx, y + cy
            path.cubicTo(x1, y1, x2, y2, x, y)
            prev_ctrl = (x2, y2)
            cx, cy = x, y
        elif op == "S":
            x2, y2 = number(), number()
            x, y = number(), number()
            if rel:
                x2, y2 = x2 + cx, y2 + cy
                x, y = x + cx, y + cy
            if prev_cmd in ("C", "S") and prev_ctrl is not None:
                x1, y1 = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
            else:
                x1, y1 = cx, cy
            path.cubicTo(x1, y1, x2, y2, x, y)
            prev_ctrl = (x2, y2)
            cx, cy = x, y
        elif op == "Q":
            x1, y1 = number(), number()
            x, y = number(), number()
            if rel:
                x1, y1 = x1 + cx, y1 + cy
                x, y = x + cx, y + cy
            path.quadTo(x1, y1, x, y)
            prev_ctrl = (x1, y1)
            cx, cy = x, y
        elif op == "T":
            x, y = number(), number()
            if rel:
                x, y = x + cx, y + cy
            if prev_cmd in ("Q", "T") and prev_ctrl is not None:
                x1, y1 = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
            else:
                x1, y1 = cx, cy
            path.quadTo(x1, y1, x, y)
            prev_ctrl = (x1, y1)
            cx, cy = x, y
        elif op == "A":
            rx, ry, rot = number(), number(), number()
            large, sweep = number(), number()
            x, y = number(), number()
            if rel:
                x, y = x + cx, y + cy
            for seg in _arc_to_cubics(cx, cy, rx, ry, rot, large != 0, sweep != 0, x, y):
                path.cubicTo(*seg)
            cx, cy = x, y
            prev_ctrl = None
        else:  # pragma: no cover - defensive
            raise ValueError(f"Unsupported SVG path command: {cmd}")
        prev_cmd = op

    return path
