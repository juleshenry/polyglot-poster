"""Command line: ocr photos, then print the wall poster."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _cmd_poster(args: argparse.Namespace) -> int:
    from polyglot_poster.poster import render, render_phrases

    out = Path(args.output)
    render(out, bleed=args.bleed * 72)
    print(f"wrote {out}")
    if args.phrases:
        phrases_out = Path(args.phrases)
        render_phrases(phrases_out)
        print(f"wrote {phrases_out}")
    return 0


def _cmd_phrases(args: argparse.Namespace) -> int:
    from polyglot_poster.poster import render_phrases

    out = Path(args.output)
    render_phrases(out)
    print(f"wrote {out}")
    return 0


def _cmd_ocr(args: argparse.Namespace) -> int:
    from polyglot_poster.ocr import ocr_dir

    rows = ocr_dir(Path(args.input), Path(args.output) if args.output else None)
    for row in rows:
        n = len(row["text"])
        extra = ""
        if row.get("flap_upside_down"):
            extra = f"  flap={len(row['flap_upside_down'])} chars"
        print(f"{row['file']}: rot={row['rotation_degrees']}  {n} chars{extra}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="polyglot-poster",
        description="Six-language wall poster: 3 rows of 5, vocabulary + phrases.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_poster = sub.add_parser("poster", help="render the dense vocabulary wall sheet")
    p_poster.add_argument(
        "-o",
        "--output",
        default="output/polyglot-poster.pdf",
        help="PDF path (default: output/polyglot-poster.pdf)",
    )
    p_poster.add_argument(
        "--phrases",
        default="output/polyglot-poster-phrases.pdf",
        help="also write the companion phrases sheet (default: output/polyglot-poster-phrases.pdf)",
    )
    p_poster.add_argument(
        "--bleed",
        type=float,
        default=0.0,
        metavar="INCHES",
        help="extend the words sheet's dark paper this far past each edge for trimming "
        "(print shops usually ask for 0.125); the trim size stays 72 x 42 in",
    )
    p_poster.set_defaults(func=_cmd_poster)

    p_phrases = sub.add_parser("phrases", help="render only the companion phrases sheet")
    p_phrases.add_argument(
        "-o",
        "--output",
        default="output/polyglot-poster-phrases.pdf",
        help="PDF path",
    )
    p_phrases.set_defaults(func=_cmd_phrases)

    p_ocr = sub.add_parser("ocr", help="OCR a folder of HEIC/JPEG chapter photos")
    p_ocr.add_argument("input", help="folder of photos (HEIC, JPEG, PNG)")
    p_ocr.add_argument("-o", "--output", default="data/ocr", help="where to write ocr.json")
    p_ocr.set_defaults(func=_cmd_ocr)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
