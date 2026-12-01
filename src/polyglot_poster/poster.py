"""Six language columns, one colour per situation.

Words sheet: 3 rows of 5 cards, bright tiles on a dark sheet.
Phrases sheet: 5 rows of 3, tinted cards on paper.
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from polyglot_poster.emoji import draw_emoji
from polyglot_poster.flags import draw_flag
from polyglot_poster.fonts import ensure_fonts
from polyglot_poster.lexicon import CATEGORIES, LANGS, validate

PAGE_W = 72 * inch
PAGE_H = 42 * inch

PAPER = HexColor("#F7F4EE")
NIGHT = HexColor("#12141B")  # the words sheet: cards read as lit tiles on it
INK = HexColor("#1A1A1A")
TITLE_SUB = Color(1, 1, 1, alpha=0.72)

# The words sheet's fifteen tile colours, in rainbow order, as OKLCH
# (lightness, chroma, hue). Each is about as vivid as print allows at a
# lightness where an ink title still reads, so every title is lettered in ink.
# Warm hues sit 20 degrees apart and cool ones up to 36, so the sheet leans
# sunny and has a single violet; no greys.
WORDS_SPECTRUM = [
    (0.70, 0.21, 352),  # hot pink
    (0.66, 0.22, 12),  # strawberry
    (0.68, 0.21, 32),  # tomato
    (0.74, 0.19, 52),  # orange
    (0.80, 0.17, 72),  # tangerine
    (0.86, 0.17, 92),  # marigold
    (0.91, 0.19, 112),  # lemon
    (0.86, 0.22, 134),  # lime
    (0.80, 0.20, 156),  # green
    (0.83, 0.15, 180),  # jade
    (0.83, 0.13, 206),  # aqua
    (0.76, 0.13, 234),  # sky
    (0.66, 0.17, 262),  # blue
    (0.67, 0.18, 294),  # violet
    (0.70, 0.22, 330),  # magenta
]
# Where a card's colour sits in the spectrum, from its place on the 5 x 3 grid:
# a card is 3 steps on from the card to its left and 5 from the card above.
# So every row runs round the rainbow the same way (the top one tomato,
# marigold, green, sky, magenta), and cards within reach of each other (side
# by side, corner to corner, or facing across a third card) are never next to
# each other in the spectrum.
WORDS_SPECTRUM_START, WORDS_SPECTRUM_RIGHT, WORDS_SPECTRUM_DOWN = 2, 3, 5
WORDS_TONE = {
    cat["id"]: WORDS_SPECTRUM[
        (WORDS_SPECTRUM_START + WORDS_SPECTRUM_RIGHT * (i % 5) + WORDS_SPECTRUM_DOWN * (i // 5))
        % len(WORDS_SPECTRUM)
    ]
    for i, cat in enumerate(CATEGORIES)
}
# The two emoji that stand either side of each English title (files in ./emoji).
WORDS_EMOJI = {
    "restaurant": ("fork_and_knife_with_plate", "wine_glass"),
    "store": ("shopping_bags", "department_store"),
    "airport": ("airplane", "luggage"),
    "family": ("house_with_garden", "people_hugging"),
    "hotel": ("hotel", "bellhop_bell"),
    "birthday": ("birthday_cake", "balloon"),
    "grocery": ("shopping_cart", "red_apple"),
    "bank": ("bank", "credit_card"),
    "train": ("high_speed_train", "ticket"),
    "body": ("flexed_biceps", "eye"),
    "health": ("pill", "lotion_bottle"),
    "car": ("sport_utility_vehicle", "vertical_traffic_light"),
    "computers": ("mobile_phone", "laptop"),
    "clothes": ("t_shirt", "dress"),
    "weather": ("sun", "cloud_with_rain"),
}
WORDS_RADIUS = 12

# Card title bar: (height, English size, translations size). Phrases are set
# far larger than words, so their titles scale up to stay above the body.
WORDS_TITLE = (1.08 * inch, 38.0, 14.0)
# How far the words sheet keeps its title and cards from the sheet's edge. It
# prints at 36 x 21 in (this sheet at 50%) behind a frame whose lip hides about
# 1/4 in, so 1 in here prints as 1/2 in: 1/4 in under the lip, 1/4 in showing.
WORDS_EDGE = 1.0 * inch
PHRASES_TITLE = (0.90 * inch, 30.0, 14.0)

# Type sizes to try, largest first. The first one where nothing spills wins.
VOCAB_SIZES = [10.5 - 0.25 * i for i in range(16)]  # 10.5 … 6.75
# Hangul fills its em where Latin lowercase fills half of it. Set a touch
# smaller, the Korean column looks the same size as the other five.
VOCAB_KO_SCALE = 0.95
PHRASE_SIZES = [30.0 - 0.5 * i for i in range(39)]  # 30.0 … 11.0
VOCAB_LEADING = 1.15
PHRASE_LEADING = 1.22
PHRASE_PAD_X = 14
PHRASE_PAD_Y = 5

# Share of a stack each language takes, sized to what its words need on one
# line. Korean runs about half as wide as the rest; Spanish and French widest.
VOCAB_SHARE = {"en": 0.156, "es": 0.184, "pt": 0.173, "it": 0.179, "fr": 0.188, "ko": 0.120}
VOCAB_GUTTER = 6  # clear paper between one column's longest word and the next column
# A cell a little too wide is set narrower instead of wrapping: unseen down to
# VOCAB_SQUEEZE, and never past VOCAB_SQUEEZE_FLOOR (the card drops a size first).
VOCAB_SQUEEZE = 0.92
VOCAB_SQUEEZE_FLOOR = 0.85
# Visual middle of a line above its baseline, in ems. Hangul sits higher than
# lowercase Latin, so it is dropped to share the row's centre line.
_MIDLINE = {"FT": 0.29, "KRM": 0.34}

# French sets ? ! ; : off with a space. Glue it so the mark never wraps alone.
_SPACED_PUNCT = re.compile(r" (?=[?!;:])")
# A line may not be one of these alone: "la / correspondance" reads as a mistake.
_ORPHANS = frozenset(
    "el la los las o a os as il lo i gli le les un una um uma une to".split()
)
# A first line should end before one of these, not on it: "el cinturón / de seguridad".
_DANGLERS = _ORPHANS | frozenset(
    "de di da do du des del dos das al en em in per por para pour con com of an the".split()
)


def _register_fonts() -> None:
    paths = ensure_fonts()
    pdfmetrics.registerFont(TTFont("NS", str(paths["NotoSans-Regular.ttf"])))
    pdfmetrics.registerFont(TTFont("NSB", str(paths["NotoSans-Bold.ttf"])))
    pdfmetrics.registerFont(TTFont("KR", str(paths["NotoSansKR-Regular.ttf"])))
    pdfmetrics.registerFont(TTFont("KRB", str(paths["NotoSansKR-Bold.ttf"])))
    pdfmetrics.registerFont(TTFont("KRM", str(paths["NotoSansKR-Medium.ttf"])))
    pdfmetrics.registerFont(TTFont("FT", str(paths["Figtree-Medium.ttf"])))
    pdfmetrics.registerFont(TTFont("FTB", str(paths["Figtree-SemiBold.ttf"])))
    pdfmetrics.registerFont(TTFont("BG", str(paths["BricolageGrotesque-ExtraBold.ttf"])))


def _typo(text: str) -> str:
    return _SPACED_PUNCT.sub("\u00a0", text.replace("'", "’"))


def _esc(text: str) -> str:
    return _typo(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _tint(hex_color: str, paper_mix: float) -> Color:
    c = HexColor(hex_color)
    m = paper_mix
    return Color(
        c.red * (1 - m) + PAPER.red * m,
        c.green * (1 - m) + PAPER.green * m,
        c.blue * (1 - m) + PAPER.blue * m,
    )


def _oklch(lightness: float, chroma: float, hue: float) -> Color:
    """The sRGB colour at this OKLCH point, giving up chroma until it is printable."""
    a, b = math.cos(math.radians(hue)), math.sin(math.radians(hue))
    while True:
        l, m, s = (
            (lightness + chroma * (ka * a + kb * b)) ** 3
            for ka, kb in (
                (0.3963377774, 0.2158037573),
                (-0.1055613458, -0.0638541728),
                (-0.0894841775, -1.2914855480),
            )
        )
        linear = (
            4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
        )
        if chroma <= 0 or all(-1e-4 <= v <= 1 + 1e-4 for v in linear):
            break
        chroma -= 0.002
    # Whole 8-bit steps, so the same tone is the same bytes on every machine.
    return Color(
        *(
            round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)) / 255
            for v in (min(max(v, 0.0), 1.0) for v in linear)
        )
    )


def _luminance(color: Color) -> float:
    """WCAG relative luminance: 0 black, 1 white."""
    r, g, b = (
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in (color.red, color.green, color.blue)
    )
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _style(name: str, font: str, size: float, leading: float, color=INK) -> ParagraphStyle:
    return ParagraphStyle(
        name=name,
        fontName=font,
        fontSize=size,
        leading=leading,
        textColor=color,
        alignment=0,
        encoding="utf-8",
    )


def _styles(tag: str, size: float, leading: float) -> dict[str, ParagraphStyle]:
    latin = _style(f"{tag}lat", "NS", size, leading)
    korean = _style(f"{tag}ko", "KR", size, leading + 0.2)
    return {lang: korean if lang == "ko" else latin for lang in LANGS}


def _para(text: str, style: ParagraphStyle, width: float) -> tuple[Paragraph, float]:
    p = Paragraph(_esc(text), style)
    _, h = p.wrap(max(width, 8), 800)
    return p, h


def _largest_fit(
    rows: list[dict[str, str]],
    width: float,
    max_h: float,
    sizes: list[float],
    leading: float,
    tag: str,
) -> dict[str, ParagraphStyle]:
    """Styles at the largest of `sizes` where no cell is taller than `max_h`."""
    for size in sizes:
        styles = _styles(tag, size, size * leading)
        if all(_para(row[lang], styles[lang], width)[1] <= max_h for row in rows for lang in LANGS):
            break
    return styles


def _draw_tracked(
    c: canvas.Canvas, text: str, x: float, y: float, font: str, size: float, tracking: float
) -> None:
    c.setFont(font, size)
    for ch in text:
        c.drawString(x, y, ch)
        x += c.stringWidth(ch, font, size) + tracking


def _tracked_width(c: canvas.Canvas, text: str, font: str, size: float, tracking: float) -> float:
    return sum(c.stringWidth(ch, font, size) for ch in text) + tracking * max(len(text) - 1, 0)


def _draw_header(
    c: canvas.Canvas,
    font: str = "NSB",
    size: float = 40,
    tracking: float = 4.0,
    color: Color = INK,
    drop: float = 0.34 * inch + 34,
    gap: float = 0.24 * inch,
    title: str = "POLYGLOT POSTER",
    flags_around: bool = False,
) -> float:
    """The poster's name and one flag per column in column order: the sheet's only key.

    The flags follow the name, or with `flags_around` the name sits centred on
    the sheet with half the flags before it and half after, still in column order.
    The baseline sits `drop` below the sheet's top edge; the cards start `gap` under it.
    """
    baseline = PAGE_H - drop
    # Flags stand on the baseline and reach the top of the capitals.
    flag_h = pdfmetrics.getFont(font).face.capHeight / 1000 * size
    flag_gap = 0.28 * flag_h
    title_gap = 0.9 * flag_h
    title_w = _tracked_width(c, title, font, size, tracking)

    def flags_width(langs) -> float:
        return len(langs) * 1.5 * flag_h + (len(langs) - 1) * flag_gap

    def draw_flags(langs, x: float) -> None:
        for lang in langs:
            x += draw_flag(c, lang, x, baseline, flag_h) + flag_gap

    c.setFillColor(color)
    if flags_around:
        before, after = LANGS[: len(LANGS) // 2], LANGS[len(LANGS) // 2 :]
        x = (PAGE_W - title_w) / 2
        _draw_tracked(c, title, x, baseline, font, size, tracking)
        draw_flags(before, x - title_gap - flags_width(before))
        draw_flags(after, x + title_w + title_gap)
    else:
        x = (PAGE_W - title_w - title_gap - flags_width(LANGS)) / 2
        _draw_tracked(c, title, x, baseline, font, size, tracking)
        draw_flags(LANGS, x + title_w + title_gap)
    return baseline - gap


def _draw_words_header(c: canvas.Canvas) -> float:
    """The same header at wall size: white display lowercase on the dark sheet,
    centred, with three flags either side."""
    size = 108
    cap_h = pdfmetrics.getFont("BG").face.capHeight / 1000 * size
    return _draw_header(
        c,
        "BG",
        size,
        0.5,
        white,
        WORDS_EDGE + cap_h,
        0.40 * inch,
        "polyglot poster",
        flags_around=True,
    )


def _darken(hex_color: str, amount: float = 0.38) -> Color:
    c = HexColor(hex_color)
    f = 1 - amount
    return Color(c.red * f, c.green * f, c.blue * f)


def _round_card(c: canvas.Canvas, x, y, w, h, fill, stroke=None, radius: float = 7) -> None:
    c.setFillColor(fill)
    if stroke is None:
        c.roundRect(x, y, w, h, radius, fill=1, stroke=0)
        return
    c.setStrokeColor(stroke)
    c.setLineWidth(0.7)
    c.roundRect(x, y, w, h, radius, fill=1, stroke=1)


class Bar(NamedTuple):
    """How a card's title bar is dressed."""

    fill: Color
    ink: Color  # the English title
    sub_ink: Color  # the other five languages
    font: str = "NSB"  # the English title
    sub_font: str = "NSB"
    ko_font: str = "KRB"
    radius: float = 7
    lower: bool = False  # set every title without capitals
    emoji: tuple[str, str] | None = None  # one each side of the English title


def _bar_title(titles, lang: str, bar: Bar) -> str:
    text = titles[lang].replace("'", "’")
    return text.lower() if bar.lower else text


def _subtitle_pieces(titles, bar: Bar) -> list[tuple[str, str]]:
    sep = "  ·  "
    pieces = []
    for lang in LANGS:
        if lang == "en":
            continue
        if pieces:
            pieces.append((bar.sub_font, sep))
        font = bar.ko_font if lang == "ko" else bar.sub_font
        pieces.append((font, _bar_title(titles, lang, bar)))
    return pieces


def _draw_title_banner(c, x, y, w, h, cat, title: tuple[float, float, float], bar: Bar) -> None:
    """Accent bar across the card's top: English title, then the other five languages."""
    title_h, en_size, sub_size = title
    c.saveState()
    path = c.beginPath()
    path.roundRect(x, y, w, h, bar.radius)
    c.clipPath(path, stroke=0, fill=0)
    c.setFillColor(bar.fill)
    c.rect(x, y + h - title_h, w, title_h, fill=1, stroke=0)
    c.restoreState()

    pad = 14
    max_w = w - 2 * pad
    en = _bar_title(cat["titles"], "en", bar)
    # Emoji stand as tall as the title's letters, a little clear of them.
    emoji_size = en_size if bar.emoji else 0.0
    emoji_gap = 0.42 * emoji_size
    en_room = max_w - 2 * (emoji_size + emoji_gap)
    while en_size > 12.0 and c.stringWidth(en, bar.font, en_size) > en_room:
        en_size -= 0.25

    pieces = _subtitle_pieces(cat["titles"], bar)
    while sub_size > 6.0:
        total = sum(c.stringWidth(text, font, sub_size) for font, text in pieces)
        if total <= max_w:
            break
        sub_size -= 0.25
    total = sum(c.stringWidth(text, font, sub_size) for font, text in pieces)

    banner_top = y + h
    gap = en_size * 0.22
    block = en_size + gap + sub_size
    top_pad = (title_h - block) / 2
    en_base = banner_top - top_pad - en_size * 0.82
    sub_base = en_base - gap - sub_size * 0.78

    c.setFillColor(bar.ink)
    c.setFont(bar.font, en_size)
    c.drawCentredString(x + w / 2, en_base, en)
    if bar.emoji:
        # Centred on the middle of the lowercase letters, like emoji typed in the line.
        reach = c.stringWidth(en, bar.font, en_size) / 2 + emoji_gap
        emoji_y = en_base + 0.33 * en_size - emoji_size / 2
        # White die-cut edges, so an emoji never melts into a tile its own colour.
        draw_emoji(c, bar.emoji[0], x + w / 2 - reach - emoji_size, emoji_y, emoji_size, white)
        draw_emoji(c, bar.emoji[1], x + w / 2 + reach, emoji_y, emoji_size, white)

    c.setFillColor(bar.sub_ink)
    tx = x + (w - total) / 2
    for font, text in pieces:
        c.setFont(font, sub_size)
        c.drawString(tx, sub_base, text)
        tx += c.stringWidth(text, font, sub_size)


def _vocab_face(lang: str, size: float) -> tuple[str, float]:
    """The font and size a words-sheet cell is set in when the card's type is `size`."""
    return ("KRM", size * VOCAB_KO_SCALE) if lang == "ko" else ("FT", size)


def _breaks(text: str) -> list[tuple[str, str, str]]:
    """(kind, first line, second line) for each place a cell may break.

    A joint is the natural seam: after a slash or before a bracket.
    """
    out = []
    for i in range(1, len(text) - 1):
        if text[i] == " ":
            head, tail = text[:i], text[i + 1 :]
            kind = "joint" if head.endswith("/") or tail.startswith("(") else "space"
        elif text[i] == "-" and text[i + 1] != " " and text[i - 1] != " ":
            head, tail, kind = text[: i + 1], text[i + 1 :], "hyphen"
        else:
            continue
        if tail.startswith("/") or head.lower() in _ORPHANS:
            continue
        out.append((kind, head, tail))
    return out


@lru_cache(maxsize=None)
def _fit_cell(text: str, font: str, size: float, width: float) -> tuple[tuple[str, ...], float]:
    """Lines for one cell and how far they are squeezed (1.0 is not at all).

    One line when it fits or nearly does. Otherwise two, split at a joint if
    there is one, else at the space that leaves the lines most even without
    stranding a preposition, else at a hyphen. A lone article is never left
    on a line of its own.
    """
    text = _typo(text)
    full = pdfmetrics.stringWidth(text, font, size)
    if full * VOCAB_SQUEEZE <= width:
        return (text,), min(1.0, width / full)
    splits = []
    for kind, head, tail in _breaks(text):
        widest = max(pdfmetrics.stringWidth(part, font, size) for part in (head, tail))
        dangles = head.rsplit(" ", 1)[-1].lower() in _DANGLERS
        splits.append((dangles, widest, kind, head, tail))
    if not splits:
        return (text,), width / full
    for kind in ("joint", "space", "hyphen"):
        fitting = [s for s in splits if s[2] == kind and s[1] * VOCAB_SQUEEZE <= width]
        if fitting:
            _, widest, _, head, tail = min(fitting)
            break
    else:
        # Nothing fits unsqueezed enough: take the split that needs the least.
        widest, head, tail = min((s[1], s[3], s[4]) for s in splits)
    return (head, tail), min(1.0, width / widest)


def _draw_stack(c, x, entries, f, size):
    """The words of one six-language stack, each centred on its row."""
    pitch = size * VOCAB_LEADING
    c.setFillColor(INK)
    for r, entry in enumerate(entries):
        row_mid = f["top"] - (r + 0.5) * f["row_h"]
        for lang in LANGS:
            font, em = _vocab_face(lang, size)
            lines, squeeze = _fit_cell(entry[lang], font, em, f["text_w"][lang])
            base = row_mid - _MIDLINE[font] * em + (len(lines) - 1) * pitch / 2
            for line in lines:
                text = c.beginText(x + f["col_x"][lang], base)
                text.setFont(font, em)
                text.setHorizScale(100 * squeeze)
                text.textOut(line)
                c.drawText(text)
                base -= pitch


def _vocab_frame(x: float, y: float, w: float, h: float, n_words: int) -> dict:
    """Where the two stacks sit inside a words card, and how tall a row is."""
    pad = 0.08 * inch
    gap = 0.09 * inch
    inner_x = x + pad
    stack_w = (w - 2 * pad - gap) / 2
    # The rows tile the body exactly: first under the title bar, last on the card's edge.
    stack_top = y + h - WORDS_TITLE[0]
    stack_bot = y
    n_rows = max((n_words + 1) // 2, 1)
    col_x, text_w, offset = {}, {}, 0.0
    for lang in LANGS:
        col_w = stack_w * VOCAB_SHARE[lang]
        col_x[lang] = offset + VOCAB_GUTTER / 2
        text_w[lang] = col_w - VOCAB_GUTTER
        offset += col_w
    return {
        "left_x": inner_x,
        "right_x": inner_x + stack_w + gap,
        "rule_x": inner_x + stack_w + gap / 2,
        "stack_w": stack_w,
        "top": stack_top,
        "bot": stack_bot,
        "n_rows": n_rows,
        "row_h": (stack_top - stack_bot) / n_rows,
        "col_x": col_x,
        "text_w": text_w,
    }


def _vocab_cell_fits(text: str, lang: str, size: float, f: dict) -> bool:
    lines, squeeze = _fit_cell(text, *_vocab_face(lang, size), f["text_w"][lang])
    height = (len(lines) - 1) * size * VOCAB_LEADING + size
    return squeeze >= VOCAB_SQUEEZE_FLOOR and height <= f["row_h"]


def _vocab_size(rows: list[dict[str, str]], f: dict) -> float:
    """The largest of VOCAB_SIZES at which every cell fits its column and row."""
    for size in VOCAB_SIZES:
        if all(_vocab_cell_fits(row[lang], lang, size, f) for row in rows for lang in LANGS):
            break
    return size


def _words_bar(cat: dict) -> Bar:
    """A words card's title bar: its tone, lettered in ink."""
    tone = _oklch(*WORDS_TONE[cat["id"]])
    return Bar(
        tone, INK, INK, "BG", "FTB", "KRM", WORDS_RADIUS, lower=True, emoji=WORDS_EMOJI[cat["id"]]
    )


def _draw_card(c: canvas.Canvas, x: float, y: float, w: float, h: float, cat: dict) -> None:
    """A tile: the situation's colour across the top, its hue in pale stripes under the words."""
    _, chroma, hue = WORDS_TONE[cat["id"]]
    wash = _oklch(0.985, min(chroma, 0.010), hue)
    stripe = _oklch(0.945, min(chroma, 0.050), hue)
    rule = _oklch(0.80, min(chroma, 0.10), hue)

    _round_card(c, x, y, w, h, wash, radius=WORDS_RADIUS)
    vocab = cat["vocab"]
    f = _vocab_frame(x, y, w, h, len(vocab))
    left, right = vocab[: f["n_rows"]], vocab[f["n_rows"] :]
    size = _vocab_size(vocab, f)

    # Stripes run off the card's edges and stop either side of the centre rule,
    # so the two stacks stay two.
    half_w = f["left_x"] + f["stack_w"] - x
    c.saveState()
    clip = c.beginPath()
    clip.roundRect(x, y, w, h, WORDS_RADIUS)
    c.clipPath(clip, stroke=0, fill=0)
    c.setFillColor(stripe)
    for r in range(1, f["n_rows"], 2):
        row_y = f["top"] - (r + 1) * f["row_h"]
        c.rect(x, row_y, half_w, f["row_h"], fill=1, stroke=0)
        c.rect(x + w - half_w, row_y, half_w, f["row_h"], fill=1, stroke=0)
    c.restoreState()
    c.setStrokeColor(rule)
    c.setLineWidth(0.8)
    c.line(f["rule_x"], f["bot"], f["rule_x"], f["top"])

    for stack_x, entries in ((f["left_x"], left), (f["right_x"], right)):
        _draw_stack(c, stack_x, entries, f, size)
    _draw_title_banner(c, x, y, w, h, cat, WORDS_TITLE, _words_bar(cat))


def _phrase_frame(x: float, y: float, w: float, h: float) -> dict:
    """Where the three phrase columns sit inside a phrases card."""
    pad = 0.10 * inch
    top = y + h - PHRASES_TITLE[0] - 0.05 * inch
    bot = y + pad * 0.4
    inner_w = w - 2 * pad
    return {
        "x": x + pad,
        "w": inner_w,
        "col_w": inner_w / 3,
        "top": top,
        "bot": bot,
        "row_h": (top - bot) / len(LANGS),
    }


@lru_cache(maxsize=None)
def _phrase_styles(col_w: float, row_h: float) -> dict[str, ParagraphStyle]:
    """One type size for the sheet: the largest at which every phrase fits its row."""
    rows = [phrase for cat in CATEGORIES for phrase in cat["phrases"]]
    return _largest_fit(
        rows, col_w - 2 * PHRASE_PAD_X, row_h - 2 * PHRASE_PAD_Y, PHRASE_SIZES, PHRASE_LEADING, "p"
    )


def _draw_phrase_card(c: canvas.Canvas, x: float, y: float, w: float, h: float, cat: dict) -> None:
    """Three phrase columns, six languages stacked. One type size for the sheet."""
    wash = _tint(cat["color"], 0.88)
    stripe = _tint(cat["color"], 0.78)
    edge = _tint(cat["color"], 0.52)

    _round_card(c, x, y, w, h, wash, edge)
    bar = Bar(_darken(cat["color"], 0.40), white, TITLE_SUB)
    _draw_title_banner(c, x, y, w, h, cat, PHRASES_TITLE, bar)

    f = _phrase_frame(x, y, w, h)
    styles = _phrase_styles(f["col_w"], f["row_h"])

    for r, lang in enumerate(LANGS):
        row_top = f["top"] - r * f["row_h"]
        if r % 2 == 1:
            c.setFillColor(stripe)
            c.rect(f["x"], row_top - f["row_h"], f["w"], f["row_h"], fill=1, stroke=0)
        for i, entry in enumerate(cat["phrases"]):
            p, ph = _para(entry[lang], styles[lang], f["col_w"] - 2 * PHRASE_PAD_X)
            draw_y = (row_top - f["row_h"]) + max(PHRASE_PAD_Y, (f["row_h"] - ph) / 2)
            p.drawOn(c, f["x"] + i * f["col_w"] + PHRASE_PAD_X, draw_y)

    c.setStrokeColor(edge)
    c.setLineWidth(0.45)
    for i in range(1, 3):
        rx = f["x"] + i * f["col_w"]
        c.line(rx, f["bot"], rx, f["top"])


def _cells(
    cols: int,
    rows: int,
    grid_top: float,
    margin: float = 0.42 * inch,
    grid_bot: float = 0.30 * inch,
) -> list[tuple[float, float, float, float]]:
    """(x, y, w, h) of every card, reading order, `margin` in from the sides and
    `grid_bot` up from the bottom edge."""
    gutter = 0.14 * inch
    cell_w = (PAGE_W - 2 * margin - (cols - 1) * gutter) / cols
    cell_h = (grid_top - grid_bot - (rows - 1) * gutter) / rows
    return [
        (
            margin + (i % cols) * (cell_w + gutter),
            grid_top - (i // cols + 1) * cell_h - (i // cols) * gutter,
            cell_w,
            cell_h,
        )
        for i in range(cols * rows)
    ]


def _render(
    path: Path,
    draw_fn,
    sheet: str,
    cols: int,
    rows: int,
    paper=PAPER,
    header=_draw_header,
    base_font: str | None = None,
    bleed: float = 0,
    edge: tuple[float, float] = (0.42 * inch, 0.30 * inch),
) -> Path:
    validate()
    _register_fonts()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # invariant: the same lexicon always writes the same bytes, so the
    # checked-in PDFs only change when the poster does.
    # base_font: the font the canvas starts in. Left as None, ReportLab names
    # Helvetica, which it never embeds, and print preflight flags the sheet.
    # bleed: paper colour carried this far past each edge, for a print shop
    # that trims. The TrimBox marks the 72 x 42 in sheet inside it.
    boxes = {}
    if bleed:
        boxes = {
            "trimBox": (bleed, bleed, bleed + PAGE_W, bleed + PAGE_H),
            "bleedBox": (0, 0, PAGE_W + 2 * bleed, PAGE_H + 2 * bleed),
        }
    c = canvas.Canvas(
        str(path),
        pagesize=(PAGE_W + 2 * bleed, PAGE_H + 2 * bleed),
        invariant=1,
        initialFontName=base_font,
        **boxes,
    )
    c.setTitle(f"Polyglot Poster — {sheet} — EN / ES / PT / IT / FR / KO")
    c.setAuthor("polyglot-poster")
    c.setFillColor(paper)
    c.rect(0, 0, PAGE_W + 2 * bleed, PAGE_H + 2 * bleed, fill=1, stroke=0)
    if bleed:
        c.translate(bleed, bleed)

    grid_top = header(c)
    for (x, y, w, h), cat in zip(_cells(cols, rows, grid_top, *edge), CATEGORIES):
        draw_fn(c, x, y, w, h, cat)
    c.save()
    return path


def render(path: Path, bleed: float = 0) -> Path:
    """The words sheet. `bleed`, in points, extends the dark paper past the trim."""
    return _render(
        path,
        _draw_card,
        "words",
        cols=5,
        rows=3,
        paper=NIGHT,
        header=_draw_words_header,
        base_font="FT",
        bleed=bleed,
        edge=(WORDS_EDGE, WORDS_EDGE),
    )


def render_phrases(path: Path) -> Path:
    return _render(path, _draw_phrase_card, "phrases", cols=3, rows=5)
