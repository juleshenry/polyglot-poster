"""Emoji-style flags, drawn as vectors because PDF fonts can't carry color emoji.

One flag per column, in column order. Every flag fills the same 3:2 box with
rounded corners, the way emoji flags line up at one size.
"""

from __future__ import annotations

import math

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.pdfgen import canvas

FLAG_OF = {"en": "us", "es": "es", "pt": "br", "it": "it", "fr": "fr", "ko": "kr"}

EDGE = Color(0, 0, 0, alpha=0.18)


def _star(c: canvas.Canvas, cx: float, cy: float, r: float) -> None:
    p = c.beginPath()
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.381966
        a = math.pi / 2 + i * math.pi / 5
        px, py = cx + rad * math.cos(a), cy + rad * math.sin(a)
        if i == 0:
            p.moveTo(px, py)
        else:
            p.lineTo(px, py)
    p.close()
    c.drawPath(p, fill=1, stroke=0)


def _us(c, x, y, w, h):
    stripe = h / 13
    c.setFillColor(white)
    c.rect(x, y, w, h, fill=1, stroke=0)
    c.setFillColor(HexColor("#B22234"))
    for i in range(0, 13, 2):
        c.rect(x, y + h - (i + 1) * stripe, w, stripe, fill=1, stroke=0)
    # Canton: seven stripes tall, 0.76 of the hoist wide; 50 stars in 9 rows of 6 and 5.
    cw, ch = 0.76 * h, 7 * stripe
    cy = y + h - ch
    c.setFillColor(HexColor("#3C3B6E"))
    c.rect(x, cy, cw, ch, fill=1, stroke=0)
    c.setFillColor(white)
    gx, gy = cw / 12, ch / 10
    for row in range(9):
        for col in range(1, 12, 2) if row % 2 == 0 else range(2, 11, 2):
            _star(c, x + col * gx, cy + ch - (row + 1) * gy, 0.0308 * h)


def _es(c, x, y, w, h):
    # Red, yellow twice as tall, red. The plain civil flag, without the arms.
    c.setFillColor(HexColor("#AA151B"))
    c.rect(x, y, w, h, fill=1, stroke=0)
    c.setFillColor(HexColor("#F1BF00"))
    c.rect(x, y + h / 4, w, h / 2, fill=1, stroke=0)


def _br(c, x, y, w, h):
    # Law 5.700 geometry: a 20 x 14 module grid, stretched to the box.
    mx, m = w / 20, h / 14
    cx, cy = x + w / 2, y + h / 2
    c.setFillColor(HexColor("#009739"))
    c.rect(x, y, w, h, fill=1, stroke=0)
    p = c.beginPath()
    p.moveTo(x + 1.7 * mx, cy)
    p.lineTo(cx, y + h - 1.7 * m)
    p.lineTo(x + w - 1.7 * mx, cy)
    p.lineTo(cx, y + 1.7 * m)
    p.close()
    c.setFillColor(HexColor("#FEDD00"))
    c.drawPath(p, fill=1, stroke=0)
    blue = HexColor("#012169")
    c.setFillColor(blue)
    c.circle(cx, cy, 3.5 * m, fill=1, stroke=0)
    # The white band: arcs of radius 8 and 8.5 modules, centered 2 modules
    # left of where the circle's vertical diameter meets the bottom edge.
    c.saveState()
    disk = c.beginPath()
    disk.circle(cx, cy, 3.5 * m)
    c.clipPath(disk, stroke=0, fill=0)
    c.setFillColor(white)
    c.circle(cx - 2 * m, y, 8.5 * m, fill=1, stroke=0)
    c.setFillColor(blue)
    c.circle(cx - 2 * m, y, 8 * m, fill=1, stroke=0)
    c.restoreState()


def _tricolor(c, x, y, w, h, colors):
    for i, color in enumerate(colors):
        c.setFillColor(HexColor(color))
        c.rect(x + i * w / 3, y, w / 3, h, fill=1, stroke=0)


def _it(c, x, y, w, h):
    _tricolor(c, x, y, w, h, ("#009246", "#FFFFFF", "#CE2B37"))


def _fr(c, x, y, w, h):
    _tricolor(c, x, y, w, h, ("#0055A4", "#FFFFFF", "#EF4135"))


# Trigram bars in the official 72 x 48 construction (y pointing down), per
# diagonal: bar position -> broken? The -y end of the first diagonal is ☰ at
# top left, its +y end ☷ at bottom right; the second diagonal holds ☲ and ☵.
_KR_DIAGONALS = (
    (-56.3099325, {-25: False, -22: False, -19: False, 19: True, 22: True, 25: True}),
    (-123.6900675, {-25: False, -22: True, -19: False, 19: True, 22: False, 25: True}),
)


def _kr(c, x, y, w, h):
    c.setFillColor(white)
    c.rect(x, y, w, h, fill=1, stroke=0)
    c.saveState()
    c.translate(x + w / 2, y + h / 2)
    c.scale(w / 72, -w / 72)
    c.setFillColor(black)
    for angle, bars in _KR_DIAGONALS:
        c.saveState()
        c.rotate(angle)
        for bar_y, broken in bars.items():
            if broken:
                c.rect(-6, bar_y - 1, 5.5, 2, fill=1, stroke=0)
                c.rect(0.5, bar_y - 1, 5.5, 2, fill=1, stroke=0)
            else:
                c.rect(-6, bar_y - 1, 12, 2, fill=1, stroke=0)
        c.restoreState()
    # Taegeuk: red over blue, red head at upper left, blue head at lower right.
    c.rotate(_KR_DIAGONALS[0][0])
    red, blue = HexColor("#CD2E3A"), HexColor("#0047A0")
    c.setFillColor(red)
    c.circle(0, 0, 12, fill=1, stroke=0)
    c.setFillColor(blue)
    c.wedge(-12, -12, 12, 12, 90, 180, fill=1, stroke=0)
    c.circle(0, 6, 6, fill=1, stroke=0)
    c.setFillColor(red)
    c.circle(0, -6, 6, fill=1, stroke=0)
    c.restoreState()


_DRAW = {"us": _us, "es": _es, "br": _br, "it": _it, "fr": _fr, "kr": _kr}


def draw_flag(c: canvas.Canvas, lang: str, x: float, y: float, h: float) -> float:
    """The flag for `lang` in a 3:2 box with its bottom-left at (x, y). Returns its width."""
    w = 1.5 * h
    radius = 0.12 * h
    c.saveState()
    clip = c.beginPath()
    clip.roundRect(x, y, w, h, radius)
    c.clipPath(clip, stroke=0, fill=0)
    _DRAW[FLAG_OF[lang]](c, x, y, w, h)
    c.restoreState()
    # A hairline keeps the white fields from melting into the paper.
    c.saveState()
    c.setStrokeColor(EDGE)
    c.setLineWidth(0.6)
    c.roundRect(x, y, w, h, radius, fill=0, stroke=1)
    c.restoreState()
    return w
