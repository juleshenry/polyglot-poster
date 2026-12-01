"""Layout checks. They need the fonts on disk and never download them."""

import io

import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from polyglot_poster import emoji, poster
from polyglot_poster.fonts import FILES, FONT_DIR
from polyglot_poster.lexicon import CATEGORIES, LANGS

pytestmark = pytest.mark.skipif(
    not all((FONT_DIR / name).exists() for name in FILES),
    reason="fonts not downloaded yet; run the poster command once",
)


def _blank():
    poster._register_fonts()
    return canvas.Canvas(io.BytesIO(), pagesize=(poster.PAGE_W, poster.PAGE_H))


@pytest.fixture(scope="module")
def grid_top():
    """Where the cards start on the phrases sheet."""
    return poster._draw_header(_blank())


@pytest.fixture(scope="module")
def words_top():
    """Where the cards start on the words sheet, under its taller header."""
    return poster._draw_words_header(_blank())


def test_every_character_has_a_glyph(grid_top):
    for cat in CATEGORIES:
        drawn = [
            (row[lang], poster._vocab_face(lang, 10)[0]) for row in cat["vocab"] for lang in LANGS
        ]
        drawn += [
            (row[lang], "KR" if lang == "ko" else "NS") for row in cat["phrases"] for lang in LANGS
        ]
        for bar in (poster._words_bar(cat), poster.Bar(None, None, None)):
            drawn.append((poster._bar_title(cat["titles"], "en", bar), bar.font))
            drawn += [(text, font) for font, text in poster._subtitle_pieces(cat["titles"], bar)]
        for text, font in drawn:
            glyphs = pdfmetrics.getFont(font).face.charToGlyph
            missing = [ch for ch in poster._typo(text) + " " if ord(ch) not in glyphs]
            assert not missing, (cat["id"], font, text, missing)


def _hue_gap(a, b):
    """Degrees between two tones on the colour wheel; a grey is far from everything."""
    if min(a[1], b[1]) < 0.05:
        return 180.0
    gap = abs(a[2] - b[2]) % 360
    return min(gap, 360 - gap)


def test_every_title_is_lettered_in_ink_that_reads():
    assert set(poster.WORDS_TONE) == {cat["id"] for cat in CATEGORIES}
    ink = poster._luminance(poster.INK)
    for cat in CATEGORIES:
        bar = poster._words_bar(cat)
        assert bar.ink is poster.INK and bar.sub_ink is poster.INK, cat["id"]
        contrast = (poster._luminance(bar.fill) + 0.05) / (ink + 0.05)
        assert contrast >= 4.5, (cat["id"], bar.fill.hexval(), round(contrast, 2))


def test_every_tile_is_its_own_vivid_colour():
    tones = list(poster.WORDS_TONE.values())
    assert len(set(tones)) == len(tones) == len(poster.WORDS_SPECTRUM)
    hues = [hue for _, _, hue in poster.WORDS_SPECTRUM]
    # Once round the wheel, in order.
    assert sum((b - a) % 360 for a, b in zip(hues, hues[1:] + hues[:1])) == 360
    for lightness, chroma, hue in tones:
        assert chroma >= 0.12, (hue, chroma)  # nothing greyed out


def test_no_card_is_coloured_like_a_card_near_it():
    place = {cat["id"]: divmod(i, 5) for i, cat in enumerate(CATEGORIES)}
    for a, (row_a, col_a) in place.items():
        for b, (row_b, col_b) in place.items():
            # Within reach: side by side, corner to corner, or facing across one card.
            if (abs(row_a - row_b), abs(col_a - col_b)) in ((0, 1), (1, 0), (1, 1), (0, 2), (2, 0)):
                gap = _hue_gap(poster.WORDS_TONE[a], poster.WORDS_TONE[b])
                assert gap >= 40, (a, b, gap)


def test_every_title_emoji_can_be_drawn():
    assert set(poster.WORDS_EMOJI) == {cat["id"] for cat in CATEGORIES}
    names = [name for pair in poster.WORDS_EMOJI.values() for name in pair]
    assert len(set(names)) == len(names) == 2 * len(CATEGORIES)
    c = _blank()
    for name in names:
        assert emoji.layers(name), name
        emoji.draw_emoji(c, name, 0, 0, 36)
        emoji.draw_emoji(c, name, 0, 0, 36, sticker=poster.white)


def test_an_emoji_that_cannot_be_drawn_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(emoji, "EMOJI_DIR", tmp_path)
    svg = '<svg viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">{}</svg>'
    (tmp_path / "arc.svg").write_text(svg.format('<path d="M1 1A5 5 0 0 1 9 9Z" fill="#FF0000"/>'))
    (tmp_path / "ring.svg").write_text(svg.format('<circle cx="16" cy="16" r="9" fill="#FF0000"/>'))
    for name in ("arc", "ring"):
        with pytest.raises(ValueError):
            emoji.layers(name)


def _vocab_cells(words_top):
    """(card id, lang, word, its lines, its squeeze, the card's frame and type size)."""
    edge = poster.WORDS_EDGE
    for cell, cat in zip(poster._cells(5, 3, words_top, edge, edge), CATEGORIES):
        f = poster._vocab_frame(*cell, len(cat["vocab"]))
        size = poster._vocab_size(cat["vocab"], f)
        for row in cat["vocab"]:
            for lang in LANGS:
                lines, squeeze = poster._fit_cell(
                    row[lang], *poster._vocab_face(lang, size), f["text_w"][lang]
                )
                yield cat["id"], lang, row[lang], lines, squeeze, f, size


def test_no_word_spills_out_of_its_row(words_top):
    for card, lang, word, lines, squeeze, f, size in _vocab_cells(words_top):
        assert poster._vocab_cell_fits(word, lang, size, f), (card, lang, word)
        for line in lines:
            width = pdfmetrics.stringWidth(line, *poster._vocab_face(lang, size)) * squeeze
            assert width <= f["text_w"][lang] + 0.01, (card, lang, word)


def test_every_card_is_set_in_the_same_size(words_top):
    assert {size for *_, size in _vocab_cells(words_top)} == {poster.VOCAB_SIZES[0]}


def test_no_word_is_cut_and_no_article_is_stranded(words_top):
    for card, lang, word, lines, *_ in _vocab_cells(words_top):
        # Lines rejoin to the word with a space, or with nothing after a hyphen.
        joined = "".join(
            line if line.endswith("-") else line + " " for line in lines
        ).rstrip()
        assert joined == poster._typo(word), (card, lang, word, lines)
        if len(lines) > 1:
            assert lines[0].lower() not in poster._ORPHANS, (card, lang, word, lines)
            assert not lines[1].startswith("/"), (card, lang, word, lines)


def test_no_phrase_spills_out_of_its_row(grid_top):
    f = poster._phrase_frame(*poster._cells(3, 5, grid_top)[0])
    styles = poster._phrase_styles(f["col_w"], f["row_h"])
    width = f["col_w"] - 2 * poster.PHRASE_PAD_X
    for cat in CATEGORIES:
        for phrase in cat["phrases"]:
            for lang in LANGS:
                _, height = poster._para(phrase[lang], styles[lang], width)
                assert height <= f["row_h"] - 2 * poster.PHRASE_PAD_Y, (cat["id"], lang, phrase[lang])


def test_french_punctuation_stays_with_its_word():
    assert poster._esc("s'il vous plaît ?") == "s’il vous plaît ?"
    assert poster._esc("zut !") == "zut !"
    assert poster._esc("pedir / preguntar") == "pedir / preguntar"


def test_the_words_sheet_embeds_every_font_it_names(tmp_path):
    pdf = poster.render(tmp_path / "words.pdf").read_bytes()
    # ReportLab names Helvetica unless told otherwise, and never embeds it.
    assert b"/BaseFont /Helvetica" not in pdf
    assert pdf.count(b"/FontFile2") == pdf.count(b"/BaseFont /")


def test_bleed_grows_the_paper_and_marks_the_trim(tmp_path):
    pdf = poster.render(tmp_path / "bleed.pdf", bleed=9).read_bytes()
    w, h = poster.PAGE_W, poster.PAGE_H
    assert f"/MediaBox [ 0 0 {w + 18:g} {h + 18:g} ]".encode() in pdf
    assert f"/TrimBox [ 9 9 {w + 9:g} {h + 9:g} ]".encode() in pdf


@pytest.mark.parametrize("render", [poster.render, poster.render_phrases])
def test_same_lexicon_writes_the_same_bytes(tmp_path, render):
    first = render(tmp_path / "a.pdf").read_bytes()
    second = render(tmp_path / "b.pdf").read_bytes()
    assert first == second
