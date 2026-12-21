from __future__ import annotations

import math
import re
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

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


# ---------------------------------------------------------------------------
# Icon definitions (24x24 coordinate space)
# ---------------------------------------------------------------------------

_ICONS: dict[str, list[tuple]] = {
    "chat": [
        (
            "path",
            "M21 14.6a2.4 2.4 0 0 1-2.4 2.4H7.6L3 21V5.4A2.4 2.4 0 0 1 5.4 3h13.2A2.4 2.4 0 0 1 21 5.4z",
        ),
        ("dot", 8.6, 10.6, 1.0),
        ("dot", 12.0, 10.6, 1.0),
        ("dot", 15.4, 10.6, 1.0),
    ],
    "tools": [
        (
            "path",
            "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94"
            "l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z",
        )
    ],
    "memory": [
        (
            "path",
            "M12 4.7C10.8 3.3 8.4 3.2 7 4.6C5.5 4.5 4.2 5.6 4.1 7.1C3.1 8.1 3 9.8 3.9 10.9"
            "C3.4 12.6 4.3 14.3 6 15C6.2 16.8 7.8 18 9.6 17.6C10.2 19.1 11.2 20.1 12 20.5",
        ),
        (
            "path",
            "M12 4.7C13.2 3.3 15.6 3.2 17 4.6C18.5 4.5 19.8 5.6 19.9 7.1C20.9 8.1 21 9.8 20.1 10.9"
            "C20.6 12.6 19.7 14.3 18 15C17.8 16.8 16.2 18 14.4 17.6C13.8 19.1 12.8 20.1 12 20.5",
        ),
        ("path", "M12 4.7v15.8"),
        ("path", "M8.1 8.2c1.2-.1 2.1.7 2.1 1.8"),
        ("path", "M6.2 12.4c1.5-.4 3 .3 3.5 1.7"),
        ("path", "M15.9 8.2c-1.2-.1-2.1.7-2.1 1.8"),
        ("path", "M17.8 12.4c-1.5-.4-3 .3-3.5 1.7"),
    ],
    "permissions": [
        ("path", "M12 22s8-4.2 8-10.2V5.2L12 2 4 4.8v7C4 17.8 12 22 12 22z"),
        ("path", "M8.9 11.8l2.2 2.2 4.1-4.3"),
    ],
    "activity": [("path", "M22 12h-4l-3 9L9 3l-3 9H2")],
    "bell": [
        ("path", "M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"),
        ("path", "M13.73 21a2 2 0 0 1-3.46 0"),
    ],
    "info": [
        ("circle", 12, 12, 9.2),
        ("line", 12, 11, 12, 16.3),
        ("dot", 12, 7.7, 1.05),
    ],
    "clock": [("circle", 12, 12, 9.2), ("path", "M12 6.9v5.3l3.4 2")],
    "more": [("dot", 5.2, 12, 1.5), ("dot", 12, 12, 1.5), ("dot", 18.8, 12, 1.5)],
    "chevron-down": [("path", "M6 9l6 6 6-6")],
    "chevron-up": [("path", "M18 15l-6-6-6 6")],
    "arrow-right": [("path", "M4.5 12h15M13 6l6 6-6 6")],
    "check": [("path", "M20 6L9 17l-5-5")],
    "x": [("path", "M6 6l12 12M18 6L6 18")],
    "minus": [("path", "M5 12h14")],
    "square": [("path", "M5.5 5.5h13v13h-13z")],
    "restore": [("path", "M8 8h11v11H8z"), ("path", "M5 16V5h11v3")],
    "paperclip": [
        (
            "path",
            "M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66"
            "l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48",
        )
    ],
    "mic": [
        ("path", "M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"),
        ("path", "M19 10v1a7 7 0 0 1-14 0v-1"),
        ("line", 12, 18, 12, 22),
    ],
    "send": [("path", "M22 2L11 13"), ("path", "M22 2l-7 20-4-9-9-4 20-7z")],
    "code": [("path", "M16 18l6-6-6-6"), ("path", "M8 6l-6 6 6 6")],
    "bulb": [
        (
            "path",
            "M12 2.8a6.1 6.1 0 0 0-3.9 10.8c.8.6 1.2 1.4 1.4 2.3l.1.8h4.8l.1-.8"
            "c.2-.9.6-1.7 1.4-2.3A6.1 6.1 0 0 0 12 2.8z",
        ),
        ("path", "M9.3 19.2h5.4"),
        ("path", "M10.4 21.6h3.2"),
    ],
    "zap": [("path", "M13 2L4.5 14H11l-.8 8L19.5 10H13l0-8z")],
    "plus": [("path", "M12 5v14M5 12h14")],
    "globe": [
        ("circle", 12, 12, 9.2),
        ("path", "M2.9 12h18.2"),
        ("path", "M12 2.8c2.4 2.6 3.7 5.7 3.7 9.2S14.4 18.6 12 21.2c-2.4-2.6-3.7-5.7-3.7-9.2S9.6 5.4 12 2.8z"),
    ],
    "search": [
        ("circle", 10.8, 10.8, 7.2),
        ("line", 16.2, 16.2, 21, 21),
    ],
    "calendar": [
        (
            "path",
            "M6 5h12a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
        ),
        ("path", "M8 3.2v3.4M16 3.2v3.4M4 9.6h16"),
        ("dot", 8.6, 13.4, 0.95),
        ("dot", 12.0, 13.4, 0.95),
        ("dot", 15.4, 13.4, 0.95),
    ],
    "grid": [
        (
            "path",
            "M5.2 4h3.6A1.2 1.2 0 0 1 10 5.2v3.6a1.2 1.2 0 0 1-1.2 1.2H5.2A1.2 1.2 0 0 1 4 8.8V5.2A1.2 1.2 0 0 1 5.2 4z",
        ),
        (
            "path",
            "M15.2 4h3.6A1.2 1.2 0 0 1 20 5.2v3.6a1.2 1.2 0 0 1-1.2 1.2h-3.6A1.2 1.2 0 0 1 14 8.8V5.2A1.2 1.2 0 0 1 15.2 4z",
        ),
        (
            "path",
            "M5.2 14h3.6a1.2 1.2 0 0 1 1.2 1.2v3.6A1.2 1.2 0 0 1 8.8 20H5.2A1.2 1.2 0 0 1 4 18.8v-3.6A1.2 1.2 0 0 1 5.2 14z",
        ),
        (
            "path",
            "M15.2 14h3.6a1.2 1.2 0 0 1 1.2 1.2v3.6a1.2 1.2 0 0 1-1.2 1.2h-3.6a1.2 1.2 0 0 1-1.2-1.2v-3.6a1.2 1.2 0 0 1 1.2-1.2z",
        ),
    ],
    "link": [
        ("path", "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"),
        ("path", "M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"),
    ],
    "sun": [
        ("circle", 12, 12, 4.1),
        ("path", "M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2"),
        ("path", "M5.35 5.35l1.56 1.56M17.09 17.09l1.56 1.56M18.65 5.35l-1.56 1.56M6.91 17.09l-1.56 1.56"),
    ],
    "refresh": [
        ("path", "M20.5 5.2v5.4h-5.4"),
        ("path", "M3.5 18.8v-5.4h5.4"),
        ("path", "M5.1 9.9a7.4 7.4 0 0 1 12.2-3.1l3.2 3.8"),
        ("path", "M18.9 14.1a7.4 7.4 0 0 1-12.2 3.1l-3.2-3.8"),
    ],
    "folder": [
        (
            "path",
            "M3.5 7A2.5 2.5 0 0 1 6 4.5h3.3l2 2.4H18A2.5 2.5 0 0 1 20.5 9.4v7.1A2.5 2.5 0 0 1 18 19H6"
            "a2.5 2.5 0 0 1-2.5-2.5z",
        ),
        ("path", "M3.5 10.3h17"),
    ],
    "file": [
        (
            "path",
            "M13.6 3.5H7.4A2.4 2.4 0 0 0 5 5.9v12.2a2.4 2.4 0 0 0 2.4 2.4h9.2a2.4 2.4 0 0 0 2.4-2.4V8.8z",
        ),
        ("path", "M13.6 3.5v5.3H19"),
    ],
    "cpu": [
        (
            "path",
            "M7.6 5.5h8.8a2.1 2.1 0 0 1 2.1 2.1v8.8a2.1 2.1 0 0 1-2.1 2.1H7.6a2.1 2.1 0 0 1-2.1-2.1V7.6a2.1 2.1 0 0 1 2.1-2.1z",
        ),
        ("path", "M9.6 9.6h4.8v4.8H9.6z"),
        ("path", "M9 3v2.5M15 3v2.5M9 18.5V21M15 18.5V21M3 9h2.5M3 15h2.5M18.5 9H21M18.5 15H21"),
    ],
}

# Icons that need filled geometry or multi-colour brand treatment.
_CUSTOM = {
    "settings",
    "sparkle",
    "sparkles",
    "ollama",
    "openai",
    "python",
    "minecraft",
}


def _star4(cx: float, cy: float, radius: float, waist: float = 0.24) -> QPainterPath:
    """Four point sparkle with concave sides."""
    path = QPainterPath()
    points = [
        (cx, cy - radius),
        (cx + radius, cy),
        (cx, cy + radius),
        (cx - radius, cy),
    ]
    path.moveTo(*points[0])
    for i in range(4):
        ax, ay = points[i]
        bx, by = points[(i + 1) % 4]
        path.quadTo(
            cx + (ax - cx) * waist,
            cy + (ay - cy) * waist,
            bx,
            by,
        )
    path.closeSubpath()
    return path


def _paint_settings(p: QPainter, color: QColor, stroke: float) -> None:
    pen = QPen(color, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(12, 12), 5.15, 5.15)
    p.drawEllipse(QPointF(12, 12), 2.0, 2.0)
    tooth = QPen(color, stroke * 1.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(tooth)
    for k in range(8):
        angle = math.radians(k * 45)
        p.drawLine(
            QPointF(12 + 6.1 * math.cos(angle), 12 + 6.1 * math.sin(angle)),
            QPointF(12 + 9.2 * math.cos(angle), 12 + 9.2 * math.sin(angle)),
        )


def _paint_sparkle(p: QPainter, color: QColor, stroke: float) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(_star4(12, 12, 9.4, 0.2))


def _paint_sparkles(p: QPainter, color: QColor, stroke: float) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(_star4(9.6, 13.6, 6.8, 0.22))
    p.drawPath(_star4(18.3, 6.6, 3.7, 0.22))
    p.drawPath(_star4(18.7, 17.2, 2.3, 0.22))


def _paint_ollama(p: QPainter, color: QColor, stroke: float) -> None:
    """Simplified llama mark."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#E9F2FF"))
    path = QPainterPath()
    path.moveTo(8.9, 3.1)
    path.cubicTo(9.6, 3.1, 10.0, 3.8, 10.0, 4.7)
    path.lineTo(10.0, 7.4)
    path.cubicTo(10.7, 7.1, 13.3, 7.1, 14.0, 7.4)
    path.lineTo(14.0, 4.7)
    path.cubicTo(14.0, 3.8, 14.4, 3.1, 15.1, 3.1)
    path.cubicTo(15.8, 3.1, 16.2, 3.8, 16.2, 4.7)
    path.lineTo(16.2, 8.2)
    path.cubicTo(16.2, 9.2, 15.8, 9.9, 15.1, 10.3)
    path.cubicTo(16.6, 11.2, 17.6, 12.9, 17.9, 14.9)
    path.lineTo(18.3, 18.1)
    path.cubicTo(18.4, 19.7, 17.4, 21.0, 14.8, 21.0)
    path.lineTo(9.2, 21.0)
    path.cubicTo(6.6, 21.0, 5.6, 19.7, 5.7, 18.1)
    path.lineTo(6.1, 14.9)
    path.cubicTo(6.4, 12.9, 7.4, 11.2, 8.9, 10.3)
    path.cubicTo(8.2, 9.9, 7.8, 9.2, 7.8, 8.2)
    path.lineTo(7.8, 4.7)
    path.cubicTo(7.8, 3.8, 8.2, 3.1, 8.9, 3.1)
    path.closeSubpath()
    p.drawPath(path)
    p.setBrush(QColor("#0E1726"))
    p.drawEllipse(QPointF(9.2, 11.1), 1.0, 1.0)
    p.drawEllipse(QPointF(14.8, 11.1), 1.0, 1.0)
    p.setBrush(QColor("#C3D4EC"))
    p.drawEllipse(QPointF(10.6, 18.0), 0.55, 0.4)
    p.drawEllipse(QPointF(13.4, 18.0), 0.55, 0.4)


_OPENAI_PATH = (
    "M22.28 9.82a5.98 5.98 0 0 0-.52-4.91 6.05 6.05 0 0 0-6.51-2.9A6.07 6.07 0 0 0 4.98 4.18"
    "a5.98 5.98 0 0 0-4 2.9 6.05 6.05 0 0 0 .74 7.1 5.98 5.98 0 0 0 .51 4.91 6.05 6.05 0 0 0 6.51 2.9"
    "A5.98 5.98 0 0 0 13.26 24a6.06 6.06 0 0 0 5.77-4.21 5.98 5.98 0 0 0 3.99-2.9 6.06 6.06 0 0 0-.74-7.07z"
    "m-9.02 12.61a4.48 4.48 0 0 1-2.88-1.04l.14-.08 4.78-2.76a.8.8 0 0 0 .39-.68v-6.74l2.02 1.17"
    "a.07.07 0 0 1 .04.05v5.58a4.5 4.5 0 0 1-4.49 4.5z"
    "m-9.66-4.13a4.47 4.47 0 0 1-.54-3.01l.14.09 4.78 2.76a.77.77 0 0 0 .78 0l5.84-3.37v2.33"
    "a.08.08 0 0 1-.03.06L9.8 19.89a4.5 4.5 0 0 1-6.2-1.59z"
    "M2.34 7.9a4.49 4.49 0 0 1 2.37-1.97V11.6a.77.77 0 0 0 .39.68l5.81 3.35-2.02 1.17"
    "a.08.08 0 0 1-.07 0l-4.83-2.79A4.5 4.5 0 0 1 2.34 7.9z"
    "m16.6 3.86l-5.83-3.39 2.02-1.16a.08.08 0 0 1 .07 0l4.83 2.79a4.5 4.5 0 0 1-.68 8.1v-5.66"
    "a.79.79 0 0 0-.41-.68z"
    "m2.01-3.02l-.14-.09-4.77-2.78a.78.78 0 0 0-.79 0L10.4 9.23V6.9a.07.07 0 0 1 .03-.06l4.83-2.79"
    "a4.5 4.5 0 0 1 6.68 4.67l-.01.02z"
    "M8.31 12.86l-2.02-1.16a.08.08 0 0 1-.04-.06V6.07a4.5 4.5 0 0 1 7.38-3.45l-.14.08L8.7 5.46"
    "a.8.8 0 0 0-.39.68z"
    "m1.1-2.36l2.6-1.5 2.6 1.5v2.99l-2.6 1.5-2.6-1.5z"
)


def _paint_openai(p: QPainter, color: QColor, stroke: float) -> None:
    """Six-fold knot mark."""
    path = parse_svg_path(_OPENAI_PATH)
    path.setFillRule(Qt.FillRule.WindingFill)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#E9F2FF"))
    p.drawPath(path)


_PYTHON_TOP = (
    "M11.9 2C6.8 2 7.1 4.2 7.1 4.2L7.12 6.5H12v.8H5.1S2 7.0 2 12c0 5.1 2.7 4.9 2.7 4.9h1.6v-2.4"
    "c0 0-.1-2.7 2.6-2.7h4.5c0 0 2.5.04 2.5-2.4V4.5S16.4 2 11.9 2z"
)
_PYTHON_BOTTOM = (
    "M12.1 22C17.2 22 16.9 19.8 16.9 19.8L16.88 17.5H12v-.8h6.9S22 17.0 22 12c0-5.1-2.7-4.9-2.7-4.9h-1.6v2.4"
    "c0 0 .1 2.7-2.6 2.7h-4.5c0 0-2.5-.04-2.5 2.4v4.9S7.6 22 12.1 22z"
)


def _paint_python(p: QPainter, color: QColor, stroke: float) -> None:
    """Two interlocking snakes."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#4B9BE8"))
    p.drawPath(parse_svg_path(_PYTHON_TOP))
    p.setBrush(QColor("#FFD45E"))
    p.drawPath(parse_svg_path(_PYTHON_BOTTOM))
    p.setBrush(QColor("#F4FAFF"))
    p.drawEllipse(QPointF(9.6, 5.4), 1.05, 1.05)
    p.drawEllipse(QPointF(14.4, 18.6), 1.05, 1.05)


def _paint_minecraft(p: QPainter, color: QColor, stroke: float) -> None:
    """Isometric grass block."""
    p.setPen(Qt.PenStyle.NoPen)

    top = QPolygonF([QPointF(12, 2.7), QPointF(21.0, 7.2), QPointF(12, 11.7), QPointF(3.0, 7.2)])
    grad_top = QLinearGradient(0, 3, 0, 11)
    grad_top.setColorAt(0.0, QColor("#8ED46A"))
    grad_top.setColorAt(1.0, QColor("#59A845"))
    p.setBrush(grad_top)
    p.drawPolygon(top)

    left = QPolygonF(
        [QPointF(3.0, 7.2), QPointF(12, 11.7), QPointF(12, 21.0), QPointF(3.0, 16.5)]
    )
    grad_left = QLinearGradient(0, 8, 0, 21)
    grad_left.setColorAt(0.0, QColor("#9C6B45"))
    grad_left.setColorAt(1.0, QColor("#6A4530"))
    p.setBrush(grad_left)
    p.drawPolygon(left)

    right = QPolygonF(
        [QPointF(21.0, 7.2), QPointF(12, 11.7), QPointF(12, 21.0), QPointF(21.0, 16.5)]
    )
    grad_right = QLinearGradient(0, 8, 0, 21)
    grad_right.setColorAt(0.0, QColor("#7C5236"))
    grad_right.setColorAt(1.0, QColor("#4D3221"))
    p.setBrush(grad_right)
    p.drawPolygon(right)

    # Grass overhang on the side faces.
    p.setBrush(QColor("#4E9B3C"))
    p.drawPolygon(
        QPolygonF(
            [
                QPointF(3.0, 7.2),
                QPointF(12, 11.7),
                QPointF(12, 14.1),
                QPointF(3.0, 9.6),
            ]
        )
    )
    p.setBrush(QColor("#3C7E2F"))
    p.drawPolygon(
        QPolygonF(
            [
                QPointF(21.0, 7.2),
                QPointF(12, 11.7),
                QPointF(12, 14.1),
                QPointF(21.0, 9.6),
            ]
        )
    )
    # Soft rim so the block reads on dark surfaces.
    p.setPen(QPen(QColor(255, 255, 255, 26), 0.6))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolygon(top)


def paint_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: str | QColor,
    stroke: float = 1.9,
) -> None:
    """Paint a named icon inside ``rect`` (square is recommended)."""
    size = min(rect.width(), rect.height())
    if size <= 0:
        return
    col = color if isinstance(color, QColor) else QColor(color)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.x() + (rect.width() - size) / 2.0, rect.y() + (rect.height() - size) / 2.0)
    painter.scale(size / 24.0, size / 24.0)

    if name in _CUSTOM:
        if name == "settings":
            _paint_settings(painter, col, stroke)
        elif name == "sparkle":
            _paint_sparkle(painter, col, stroke)
        elif name == "sparkles":
            _paint_sparkles(painter, col, stroke)
        elif name == "ollama":
            _paint_ollama(painter, col, stroke)
        elif name == "openai":
            _paint_openai(painter, col, stroke)
        elif name == "python":
            _paint_python(painter, col, stroke)
        elif name == "minecraft":
            _paint_minecraft(painter, col, stroke)
        painter.restore()
        return

    pen = QPen(
        col,
        stroke,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    for op in _ICONS.get(name, []):
        kind = op[0]
        if kind == "path":
            painter.drawPath(parse_svg_path(op[1]))
        elif kind == "circle":
            painter.drawEllipse(QPointF(op[1], op[2]), op[3], op[3])
        elif kind == "dot":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(op[1], op[2]), op[3], op[3])
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "line":
            painter.drawLine(QPointF(op[1], op[2]), QPointF(op[3], op[4]))

    painter.restore()


# ---------------------------------------------------------------------------
# Small widgets
# ---------------------------------------------------------------------------


class IconWidget(QWidget):
    """A lightweight widget that paints a single tinted icon."""

    def __init__(
        self,
        name: str,
        size: int = 20,
        color: str | QColor = "#91A4C3",
        stroke: float = 1.9,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._name = name
        self._color = QColor(color)
        self._stroke = stroke
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_icon(self, name: str) -> None:
        if name != self._name:
            self._name = name
            self.update()

    def set_color(self, color: str | QColor) -> None:
        col = QColor(color)
        if col != self._color:
            self._color = col
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        paint_icon(p, self._name, QRectF(self.rect()), self._color, self._stroke)


class IconButton(QAbstractButton):
    """Round icon button with animated hover wash."""

    def __init__(
        self,
        name: str,
        size: int = 34,
        icon_size: int = 19,
        color: str | QColor = "#C29DB8",
        hover_color: str | QColor = "#FFE8F2",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._name = name
        self._icon_size = icon_size
        self._color = QColor(color)
        self._hover_color = QColor(hover_color)
        self._hover = 0.0
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        from PySide6.QtCore import QVariantAnimation

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._on_hover_value)

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_to(self, target: float) -> None:
        from .motion import dur

        self._anim.stop()
        self._anim.setDuration(dur(150))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_to(1.0)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_to(0.0)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._hover > 0.01 or self._pressed:
            alpha = int((44 if self._pressed else 26) * self._hover)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 130, 188, alpha))
            p.drawRoundedRect(r, 10, 10)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 170, 212, int(56 * self._hover)), 1))
            p.drawRoundedRect(r, 10, 10)

        color = QColor(
            int(self._color.red() + (self._hover_color.red() - self._color.red()) * self._hover),
            int(self._color.green() + (self._hover_color.green() - self._color.green()) * self._hover),
            int(self._color.blue() + (self._hover_color.blue() - self._color.blue()) * self._hover),
        )
        icon_rect = QRectF(0, 0, self._icon_size, self._icon_size)
        icon_rect.moveCenter(QRectF(self.rect()).center())
        paint_icon(p, self._name, icon_rect, color, 1.8)
