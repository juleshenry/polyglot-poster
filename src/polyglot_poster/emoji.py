"""Flat vector emoji for the card titles, read from the SVGs in ./emoji.

PDF fonts can't carry color emoji, so each one is drawn as filled paths, the
way the flags are. The art is Microsoft's Fluent Emoji, flat style (MIT). Its
SVGs are stacks of filled paths on a 32-unit square that use only the absolute
commands M L H V C Z, and that is all this reads: anything else is an error,
not a blank.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.pdfgen import canvas
from reportlab.pdfgen.canvas import FILL_EVEN_ODD, FILL_NON_ZERO

EMOJI_DIR = Path(__file__).resolve().parents[2] / "emoji"

BOX = 32  # every drawing's viewBox is 0 0 32 32
_NAMED = {"white": white, "black": black}
_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Z": 0}

# One layer of a drawing: its fill, whether it fills even-odd, and its path as
# (command, numbers) steps.
Layer = tuple[Color, bool, tuple[tuple[str, tuple[float, ...]], ...]]


def _steps(d: str, name: str) -> tuple[tuple[str, tuple[float, ...]], ...]:
    tokens = _TOKEN.findall(d)
    steps, i = [], 0
    while i < len(tokens):
        cmd = tokens[i]
        if cmd not in _ARITY:
            raise ValueError(f"{name}: path command {cmd!r} is not supported")
        i += 1
        n = _ARITY[cmd]
        if n == 0:
            steps.append((cmd, ()))
            continue
        # A command's numbers may repeat; after M the repeats are line-tos.
        while True:
            steps.append((cmd, tuple(float(t) for t in tokens[i : i + n])))
            i += n
            if i >= len(tokens) or tokens[i].isalpha():
                break
            cmd = "L" if cmd == "M" else cmd
    return tuple(steps)


@lru_cache(maxsize=None)
def layers(name: str) -> tuple[Layer, ...]:
    """The filled paths of one emoji, bottom layer first."""
    root = ElementTree.parse(EMOJI_DIR / f"{name}.svg").getroot()
    if root.get("viewBox") != f"0 0 {BOX} {BOX}":
        raise ValueError(f"{name}: expected a {BOX}-unit viewBox, got {root.get('viewBox')!r}")
    out = []
    for node in root:
        tag = node.tag.rsplit("}", 1)[-1]
        fill = node.get("fill", "")
        if tag != "path" or not (fill in _NAMED or fill.startswith("#")):
            what = f"<{tag} fill={fill!r}>"
            raise ValueError(f"{name}: can only draw filled <path> layers, not {what}")
        color = _NAMED.get(fill) or HexColor(fill)
        out.append((color, node.get("fill-rule") == "evenodd", _steps(node.get("d"), name)))
    return tuple(out)


def draw_emoji(
    c: canvas.Canvas,
    name: str,
    x: float,
    y: float,
    size: float,
    sticker: Color | None = None,
    sticker_edge: float = 3.2,
) -> None:
    """The emoji in a `size` square with its bottom-left at (x, y).

    With `sticker`, it is first laid on a die-cut backing of that colour,
    `sticker_edge` drawing units wide (the square is 32), so it stands out on
    any tile, even one its own colour.
    """
    drawing = layers(name)  # read first: a bad file must not leave the canvas half-transformed
    c.saveState()
    # SVG counts y downward from the top-left corner.
    c.translate(x, y + size)
    c.scale(size / BOX, -size / BOX)
    paths = [(color, even_odd, _path(c, steps)) for color, even_odd, steps in drawing]
    if sticker is not None:
        c.setFillColor(sticker)
        c.setStrokeColor(sticker)
        c.setLineWidth(sticker_edge)
        c.setLineJoin(1)  # round, so the backing has no spikes at sharp corners
        for _, _, path in paths:
            c.drawPath(path, fill=1, stroke=1)
    for color, even_odd, path in paths:
        c.setFillColor(color)
        c.drawPath(path, fill=1, stroke=0, fillMode=FILL_EVEN_ODD if even_odd else FILL_NON_ZERO)
    c.restoreState()


def _path(c: canvas.Canvas, steps):
    """One layer's outline as a canvas path, in drawing units."""
    path = c.beginPath()
    px = py = start_x = start_y = 0.0
    for cmd, nums in steps:
        if cmd == "M":
            px, py = start_x, start_y = nums
            path.moveTo(px, py)
        elif cmd == "C":
            path.curveTo(*nums)
            px, py = nums[4:]
        elif cmd == "Z":
            path.close()
            px, py = start_x, start_y
        else:
            if cmd == "L":
                px, py = nums
            elif cmd == "H":
                px = nums[0]
            else:
                py = nums[0]
            path.lineTo(px, py)
    return path
