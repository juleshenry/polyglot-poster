# Polyglot Poster

Fifteen everyday situations on a wall sheet. Six columns:

```
English  ·  Spanish  ·  Portuguese  ·  Italian  ·  French  ·  Korean
```

Titles are translated across all six languages.
Six flags beside the title give the column order, read left to right (on the
words sheet, three before the centred title and three after).

The vocabulary sheet is a checkerboard of colour on a near-black sheet: a
deep tile with a white title, then a bright tile with an ink title, each
with its own hue and that hue again in pale stripes under the words. No card
shares a colour with a card near it. Titles are lowercase, with an emoji
either side that says what the card is about. Titles are set in Bricolage
Grotesque, the words in Figtree and Noto Sans KR.

The phrases sheet is tinted cards on paper, in Noto Sans.

Two sheets, each 72 × 42 in:

1. **Vocabulary** — one card per situation, **3 rows of 5**
2. **Phrases** — three everyday sentences per situation, **5 rows of 3**,
   set in the largest type at which every sentence still fits its row

## The grid

| | | | | |
|---|---|---|---|---|
| Restaurant | Department Store | Airport | Family | Hotel |
| Birthday | Grocery | Bank | Train | Body |
| Health | Car | Phones and computers | Clothes | Weather |

## Setup

Python 3.10+ and [Tesseract](https://github.com/tesseract-ocr/tesseract)
if you want to OCR chapter photos.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
brew install tesseract          # macOS; optional, for OCR
```

The fonts (Noto Sans, Noto Sans KR, Figtree, Bricolage Grotesque; all OFL)
download into `fonts/` on the first poster build. The title emoji are vector
drawings in `emoji/`, checked in.

The same lexicon always writes the same bytes, so the PDFs in `output/`
only show up in `git status` when the poster itself changed.

## Commands

```bash
python -m polyglot_poster poster -o output/polyglot-poster.pdf \
  --phrases output/polyglot-poster-phrases.pdf

python -m polyglot_poster ocr "/path/to/photos" -o data/ocr
```

## Printing

The words sheet is 72 × 42 in, all vector, with every font embedded. It is
printed at 50%, 36 × 21 in, and framed. At that size the words print at
5.25 pt.

Its title and cards stay 1 in from the edge, which prints as ½ in: about ¼ in
hides under a frame's lip and ¼ in of dark border still shows. The background
runs to the edge, so a shop that trims needs bleed:

```bash
python -m polyglot_poster poster --bleed 0.5 -o output/polyglot-poster-bleed.pdf
```

That carries the dark paper 0.5 in past each edge, ¼ in once printed at 50%,
and marks the sheet in the PDF's TrimBox. Print it at 50% and trim to
36 × 21 in.

The colours are RGB. A wide-gamut large-format inkjet prints them close to the
screen; a press that converts to plain CMYK dulls eight of them (hotel, bank,
birthday, airport, health, weather, car, grocery). Ask for RGB printing
without conversion, and a test strip first.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

They check the lexicon (six languages everywhere, nothing listed twice), the
layout (every character has a glyph, nothing spills out of its row) and the
colours (titles alternate white and ink like a checkerboard and read on their
tile; no card is coloured like a card near it).

Portuguese is Brazilian. Spanish is Latin American; where the region
itself disagrees (*ejotes*, *cajuela*, *cobija*) it takes the Mexican word.
Korean is polite informal (해요체). Service phrases use the formal “you”;
family and birthday use the familiar.

Every card holds 64 words, so one row grid runs across the sheet. Inside a
card the words run by theme: things first, then describing words, verbs and
phrases.

No headword appears twice: each of the 960 rows is a different word. Where
one French word has two meanings (*la glace*, *voler*, *la serviette*) each
meaning gets its own row.

## License

MIT. The emoji in `emoji/` are Microsoft's
[Fluent Emoji](https://github.com/microsoft/fluentui-emoji), also MIT
(`emoji/LICENSE`).
