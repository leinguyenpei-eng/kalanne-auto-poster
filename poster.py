#!/usr/bin/env python3
"""Kalanne by Le — branded quote poster generator.

Creates 1200x1200 cream/gold posters (Facebook + Telegram square format).

NHAT's poster format (2026-11-28), top to bottom:
    QUOTE (large serif, hero)
    famous person's name — only for verified real quotes
        ("Vietnamese proverb" for proverbs; nothing for original aphorisms)
    (Book Title) — in parentheses
    kalannestudio.com
    Kalanne LOGO (image at the bottom)

NO "Kalanne by Le" TEXT anywhere on the poster — the logo alone carries
the brand. If the logo file is missing, the poster is rendered without it
(no text fallback).

Usage:
    python poster.py --text "Some books find you." --out posters/sample-1.jpg
    python poster.py --samples            # generate the 5 built-in samples
    python poster.py --text "..." --attribution "Vietnamese proverb" \
        --book-title "The Resilience Equation" --out out.jpg

Only dependency: Pillow. No network access needed.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

# Brand palette (Kalanne by Le)
CREAM = (247, 241, 230)
BROWN_DARK = (74, 50, 32)
BROWN = (122, 82, 48)
TERRACOTTA = (217, 93, 43)
GOLD = (242, 176, 78)
GOLD_DARK = (196, 141, 58)
MUTED = (120, 102, 84)

# Mindset Reading style (copied from the model channel, 2026-11-28):
# cream paper background, black serif quote, yellow highlight on the key
# phrase, red underline on key words, small kalannestudio.com watermark.
PAPER = (246, 241, 227)
INK = (26, 26, 26)
HIGHLIGHT = (255, 224, 138)
RED = (192, 57, 43)
WATERMARK_GREY = (140, 130, 115)

SIZE = 1200  # square poster, works for Facebook + Telegram


def find_font(bold: bool = False, italic: bool = False) -> str | None:
    """Return the path of a serif font available on this system, or None."""
    candidates = []
    if bold:
        candidates += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ]
    elif italic:
        candidates += [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        ]
    else:
        candidates += [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return path
    found = glob.glob("/usr/share/fonts/**/DejaVuSerif*.ttf", recursive=True)
    if found:
        return found[0]
    return None


def load_font(size: int, bold: bool = False, italic: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = find_font(bold=bold, italic=italic)
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
              max_width: int) -> list[str]:
    """Greedy word-wrap that fits the given pixel width."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if draw.textlength(trial, font=font) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def fit_quote(draw: ImageDraw.ImageDraw, text: str, max_width: int,
              max_height: int, bold: bool = False) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Pick the largest serif size (84 -> 36) whose wrapped text fits."""
    for size in range(84, 35, -2):
        font = load_font(size, bold=bold)
        lines = wrap_text(draw, text, font, max_width)
        line_height = int(size * 1.45)
        if len(lines) * line_height <= max_height:
            return lines, font
    font = load_font(36, bold=bold)
    return wrap_text(draw, text, font, max_width), font


def _norm_word(word: str) -> str:
    return word.strip(".,;:!?\"'“”()").lower()


def _phrase_spans(line_words: list[str], phrase: str) -> list[tuple[int, int]]:
    """(start, end) word-index spans where `phrase` occurs in the line."""
    pw = [_norm_word(w) for w in phrase.split() if _norm_word(w)]
    if not pw:
        return []
    lw = [_norm_word(w) for w in line_words]
    spans = []
    for i in range(len(lw) - len(pw) + 1):
        if lw[i:i + len(pw)] == pw:
            spans.append((i, i + len(pw)))
    return spans


def _flat_phrase_spans(lines: list[list[str]], phrase: str) -> dict[int, list[tuple[int, int]]]:
    """Find `phrase` in the flat word stream across wrapped lines.

    Returns {line_index: [(start_word, end_word), ...]} so a phrase that
    wraps across two lines is highlighted on both.
    """
    pw = [_norm_word(w) for w in phrase.split() if _norm_word(w)]
    if not pw:
        return {}
    flat = [(li, wi, _norm_word(w)) for li, words in enumerate(lines)
            for wi, w in enumerate(words)]
    out: dict[int, list[tuple[int, int]]] = {}
    for i in range(len(flat) - len(pw) + 1):
        if [f[2] for f in flat[i:i + len(pw)]] == pw:
            for j in range(len(pw)):
                li, wi, _ = flat[i + j]
                out.setdefault(li, []).append((wi, wi + 1))
    # Merge adjacent single-word spans on the same line into one span.
    merged: dict[int, list[tuple[int, int]]] = {}
    for li, spans in out.items():
        spans = sorted(set(spans))
        cur = list(spans[0])
        res = []
        for s, e in spans[1:]:
            if s == cur[1]:
                cur[1] = e
            else:
                res.append(tuple(cur))
                cur = [s, e]
        res.append(tuple(cur))
        merged[li] = res
    return merged


def default_logo_path() -> str | None:
    """Find the Kalanne logo: repo-local copy first, workspace fallback."""
    base = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(base, "assets", "logo.jpg"),
                 os.path.join(base, "..", "redesign", "logo.jpg")):
        if os.path.exists(cand):
            return cand
    return None


def load_logo(logo_path: str | None, max_w: int, max_h: int):
    """Load the logo, white margins trimmed, scaled to fit max_w x max_h."""
    if not logo_path or not os.path.exists(logo_path):
        return None
    try:
        raw = Image.open(logo_path).convert("RGB")
    except OSError:
        return None
    grey = raw.convert("L")
    bbox = grey.point(lambda p: 0 if p > 245 else 255).getbbox()
    if bbox:
        pad = 12
        bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                min(raw.width, bbox[2] + pad),
                min(raw.height, bbox[3] + pad))
        logo = raw.crop(bbox)
    else:
        logo = raw
    scale = min(max_w / logo.width, max_h / logo.height)
    new_w, new_h = int(logo.width * scale), int(logo.height * scale)
    return logo.resize((new_w, new_h), Image.LANCZOS)


def make_poster(quote: str, out_path: str, attribution: str | None = None,
                book_title: str | None = None, logo_path: str | None = None,
                subline: str | None = None, style: str = "kalanne",
                highlight: str | None = None,
                underline: str | None = None) -> str:
    """Render one poster and save it. Returns the output path.

    Layout (top to bottom): quote (hero) -> attribution ("— author" or
    "— Vietnamese proverb", only when given) -> "(Book Title)" ->
    kalannestudio.com -> Kalanne logo. No brand text anywhere.
    `subline` is a backwards-compatible alias for `book_title`.

    Styles:
      kalanne (default) — cream/gold Kalanne look, double gold border.
      mindset — Mindset Reading look: cream paper background, black bold
        serif quote, yellow highlight behind `highlight` phrase, red
        underline under each word in `underline` (comma-separated), small
        kalannestudio.com watermark at the very bottom centre.
    """
    if book_title is None and subline is not None:
        book_title = subline
    if logo_path is None:
        logo_path = default_logo_path()
    mindset = (style == "mindset")
    bg = PAPER if mindset else CREAM
    quote_fill = INK if mindset else BROWN_DARK
    img = Image.new("RGB", (SIZE, SIZE), bg)
    draw = ImageDraw.Draw(img)

    if mindset:
        # Paper texture: faint fibre speckles (fixed seed, deterministic).
        import random
        rng = random.Random(7)
        for _ in range(900):
            x = rng.randint(40, SIZE - 40)
            y = rng.randint(40, SIZE - 40)
            draw.point((x, y), fill=(232, 226, 208))
        draw.rectangle([28, 28, SIZE - 28, SIZE - 28], outline=(90, 80, 60),
                       width=2)
    else:
        # Double gold border.
        draw.rectangle([28, 28, SIZE - 28, SIZE - 28], outline=GOLD_DARK, width=3)
        draw.rectangle([44, 44, SIZE - 44, SIZE - 44], outline=GOLD, width=2)

    # Logo at the bottom (brand mark; max 460 x 250).
    # Kalanne: bottom edge at SIZE-64. Mindset: bottom edge at SIZE-92 so
    # the watermark fits between the logo and the border.
    logo = load_logo(logo_path, max_w=460, max_h=250)
    logo_bottom = SIZE - 92 if mindset else SIZE - 64
    logo_top = logo_bottom
    if logo is not None:
        logo_top -= logo.height
        img.paste(logo, ((SIZE - logo.width) // 2, logo_top))

    if mindset:
        # Small watermark at the very bottom centre, below the logo.
        wm_font = load_font(28)
        draw.text((SIZE // 2, SIZE - 56), "kalannestudio.com", font=wm_font,
                  fill=WATERMARK_GREY, anchor="mm")
        website_y = None
        rule_y = logo_top - 40
    else:
        # Website line above the logo.
        foot_font = load_font(40, bold=True)
        website_y = logo_top - 52
        draw.text((SIZE // 2, website_y), "kalannestudio.com", font=foot_font,
                  fill=BROWN, anchor="mm")

        # Gold rule above the website.
        rule_y = website_y - 72
    rule_w = 180
    draw.line([(SIZE // 2 - rule_w // 2, rule_y),
               (SIZE // 2 + rule_w // 2, rule_y)],
              fill=TERRACOTTA if not mindset else (90, 80, 60), width=4)

    # Book title line "(Title)" above the rule.
    book_lines: list[str] = []
    book_font = load_font(40, bold=True)
    if book_title:
        book_lines = wrap_text(draw, f"({book_title})", book_font, max_width=920)
    book_block_h = len(book_lines) * int(40 * 1.4) if book_lines else 0
    book_y = rule_y - 68 - book_block_h // 2  # centre of the book block
    if book_lines:
        by = book_y - book_block_h // 2
        for b in book_lines:
            draw.text((SIZE // 2, by), b, font=book_font, fill=BROWN_DARK,
                      anchor="ma")
            by += int(40 * 1.4)

    # Attribution line ("— author" / "— Vietnamese proverb") above the book.
    attr_lines: list[str] = []
    attr_font = load_font(36, italic=True)
    if attribution:
        attr_lines = wrap_text(draw, f"— {attribution}", attr_font,
                               max_width=920)
    attr_block_h = len(attr_lines) * int(36 * 1.4) if attr_lines else 0
    attr_y = book_y - book_block_h // 2 - 66 - attr_block_h // 2
    if attr_lines:
        ay = attr_y - attr_block_h // 2
        for a in attr_lines:
            draw.text((SIZE // 2, ay), a, font=attr_font, fill=BROWN,
                      anchor="ma")
            ay += int(36 * 1.4)

    # Quote: hero, auto-fit serif, centred in the space above the
    # attribution (or the book title when there is no attribution).
    # Mindset style: black bold serif; yellow highlight behind the
    # `highlight` phrase and a red underline under each `underline` word.
    quote_bottom = (attr_y - attr_block_h // 2 - 48) if attr_lines \
        else (book_y - book_block_h // 2 - 48)
    quote_top = 120
    lines, font = fit_quote(draw, quote, max_width=920,
                            max_height=quote_bottom - quote_top,
                            bold=mindset)
    line_height = int(font.size * 1.45)
    total_h = len(lines) * line_height
    text_y = quote_top + max(0, ((quote_bottom - quote_top) - total_h) // 2)
    underline_words = {_norm_word(w) for w in (underline or "").split(",")
                       if _norm_word(w)}
    # Cross-line highlight spans: {line_index: [(start_word, end_word)]}.
    hl_spans = _flat_phrase_spans([ln.split() for ln in lines], highlight) \
        if highlight else {}
    for li, line in enumerate(lines):
        words = line.split()
        # True bounding box of the rendered line (anchor "ma" = ascender
        # middle), so highlight/underline sit on the real glyphs.
        bbox = draw.textbbox((SIZE // 2, text_y), line, font=font,
                             anchor="ma")
        line_x0, line_y0, line_x1, line_y1 = bbox
        # Word x-offsets within the line (from the true left edge).
        offsets = []
        x = line_x0
        for w in words:
            offsets.append(x)
            x += draw.textlength(w + " ", font=font)
        # Yellow highlight behind the key phrase (may span lines).
        for (s, e) in hl_spans.get(li, []):
            hx0 = offsets[s] - 6
            hx1 = (offsets[e - 1]
                   + draw.textlength(words[e - 1], font=font) + 6)
            draw.rectangle([hx0, line_y0 - 4, hx1, line_y1 + 4],
                           fill=HIGHLIGHT)
        draw.text((SIZE // 2, text_y), line, font=font, fill=quote_fill,
                  anchor="ma")
        # Red underline just below the baseline of key words.
        if underline_words:
            for i, w in enumerate(words):
                if _norm_word(w) in underline_words:
                    ux0 = offsets[i] - 2
                    ux1 = offsets[i] + draw.textlength(w, font=font) + 2
                    draw.line([(ux0, line_y1 + 6),
                               (ux1, line_y1 + 6)],
                              fill=RED, width=4)
        text_y += line_height

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, "JPEG", quality=92)
    return out_path


# (quote, attribution, book_title, filename, style, highlight, underline)
SAMPLES = [
    ("Some books find you.", None, "The Kalanne Library", "sample-1.jpg",
     "kalanne", None, None),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-2.jpg",
     "kalanne", None, None),
    ("Waste no more time arguing what a good man should be. Be one.",
     "Marcus Aurelius, Meditations 10.16",
     "Think Like a Stoic, Live Like One", "sample-3.jpg",
     "kalanne", None, None),
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-4.jpg", "kalanne", None, None),
    ("When the mind is at peace, all things are at peace.",
     "Vietnamese proverb", "The Four Elements — Air", "sample-5.jpg",
     "kalanne", None, None),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-6.jpg",
     "mindset", "Hardship tests strength", "gold"),
    ("When the mind is at peace, all things are at peace.",
     "Vietnamese proverb", "The Four Elements — Air", "sample-7.jpg",
     "mindset", "mind is at peace", "peace"),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kalanne branded poster generator")
    parser.add_argument("--text", help="Quote text to render on the poster")
    parser.add_argument("--attribution", default=None,
                        help="Author line, e.g. 'Marcus Aurelius, Meditations 10.16' "
                             "or 'Vietnamese proverb'")
    parser.add_argument("--book-title", default=None,
                        help="Book title shown in parentheses under the quote")
    parser.add_argument("--subline", default=None,
                        help="Alias for --book-title (backwards compatible)")
    parser.add_argument("--style", default="kalanne",
                        choices=["kalanne", "mindset"],
                        help="Poster style: kalanne (gold/cream) or mindset "
                             "(paper, black serif, yellow highlight, red "
                             "underline, watermark)")
    parser.add_argument("--highlight", default=None,
                        help="Phrase to highlight yellow (mindset style)")
    parser.add_argument("--underline", default=None,
                        help="Comma-separated words to underline red "
                             "(mindset style)")
    parser.add_argument("--out", default=None, help="Output JPEG path")
    parser.add_argument("--logo", default=None,
                        help="Logo image path (default: assets/logo.jpg)")
    parser.add_argument("--samples", action="store_true",
                        help="Generate the 7 built-in sample posters into posters/")
    args = parser.parse_args(argv)

    base = os.path.dirname(os.path.abspath(__file__))
    logo = args.logo or default_logo_path()

    if args.samples:
        out_dir = os.path.join(base, "posters")
        for quote, attribution, book_title, name, style, hl, ul in SAMPLES:
            path = make_poster(quote, os.path.join(out_dir, name),
                               attribution=attribution, book_title=book_title,
                               logo_path=logo, style=style,
                               highlight=hl, underline=ul)
            print(f"wrote {path}")
        return 0

    if not args.text or not args.out:
        parser.error("--samples or both --text and --out are required")
    path = make_poster(args.text, args.out, attribution=args.attribution,
                       book_title=args.book_title or args.subline,
                       logo_path=logo, style=args.style,
                       highlight=args.highlight, underline=args.underline)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
