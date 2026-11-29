#!/usr/bin/env python3
"""Kalanne by Le — branded quote poster generator (v2, 2026-11-29).

Creates 1200x1200 cream/gold posters (Facebook + Telegram square format).

NHAT's poster format (2026-11-28), top to bottom:
    QUOTE (large bold serif, hero)
    famous person's name — only for verified real quotes
        ("Vietnamese proverb" for proverbs; nothing for original aphorisms)
    (Book Title) — small caps, letter-spaced, in parentheses
    kalannestudio.com
    Kalanne LOGO (image at the bottom)

NO "Kalanne by Le" TEXT anywhere on the poster — the logo alone carries
the brand. If the logo file is missing, the poster is rendered without it
(no text fallback).

v2 design (2026-11-29, truth-mode redesign — NHAT: "clean but too quiet,
does not stop the scroll"):
  * The whole content block (quote -> attribution -> book -> rule ->
    website -> logo, plus an optional cover) is ONE group, vertically
    centred, with tight fixed gaps — no more dead cream between the quote
    and the book line.
  * The quote is the hero: bold serif in BOTH styles, scaled up for short
    quotes (up to 118 pt) so a one-liner fills the poster instead of
    floating in empty space.
  * A thin ELEMENT SPINE on the left edge colour-codes the book's element
    (Earth warm brown / Water deep teal / Fire terracotta / Air slate
    grey; gold for library/community items with no book element). One
    system, both styles.
  * Mindset style keeps cream paper + red underline + watermark, with a
    crisper underline; it shares the same spine and centred-group layout.
  * Optional real book-cover thumbnail above the quote (--cover), using
    the verified covers from kalannestudio.com/covers/<slug>.webp.

v2.1 design (2026-11-29, NHAT's wish after seeing v2 — cover + logo on
EVERY poster):
  * Bottom strip: a white footer card at the bottom of the poster holds
    the real book cover on one side and the Kalanne logo on the other,
    with kalannestudio.com centred between them. The cover is ALWAYS
    present for book items (170 px tall); the quote never shrinks below
    56 pt to make room — the strip is fixed and the quote block lives
    above it.
  * The logo's white background blends into the white card, so the
    white-box artifact is gone (the logo file itself is untouched).
  * Same system for both styles. Non-book items (tools, newsletter,
    library, digest, poll, element) get the card with logo + website
    and no cover.

v2.2 design (2026-11-29, NHAT: no white card — one background only):
  * The white footer card is REMOVED entirely. The bottom strip (cover
    left, kalannestudio.com centred, logo right) sits directly on the
    cream background #f7f1e6 — a single background, no second colour
    anywhere. The cover keeps a thin gold outline.
  * The logo's white box is fixed properly: assets/logo.png is a
    transparent-background version of the logo (min-channel alpha +
    un-multiply + 1 px alpha erosion, both candidate sources were
    byte-identical), composited with its alpha mask on both styles.
    logo.jpg stays untouched as the fallback.

v2.3 design (2026-11-29, NHAT: no yellow highlight):
  * The yellow highlight is REMOVED entirely — no yellow behind any
    words, on either style. All text is bold on the cream background;
    that is the whole look. The red underline stays (NHAT did not ask
    to remove it). The `highlight` parameter is accepted but ignored.

Usage:
    python poster.py --text "Some books find you." --out posters/sample-1.jpg
    python poster.py --samples            # generate the 7 built-in samples
    python poster.py --v2-samples         # generate the v2 samples 8-11
    python poster.py --v21-samples        # generate the v2.1 samples 12-15
    python poster.py --v22-samples        # generate the v2.2 samples 16-19
    python poster.py --v23-samples        # generate the v2.3 samples 20-23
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
# cream paper background, black serif quote, red underline on key words,
# small kalannestudio.com watermark. (The yellow highlight was removed
# 2026-11-29, v2.3, per NHAT — bold text on cream is enough.)
PAPER = (246, 241, 227)
INK = (26, 26, 26)
RED = (192, 57, 43)
WATERMARK_GREY = (140, 130, 115)

# Four Elements spine colours (v2 anchor). Earth = warm brown, Water =
# deep teal-blue, Fire = terracotta, Air = slate grey.
ELEMENT_COLORS = {
    "earth": (122, 74, 33),
    "water": (37, 107, 110),
    "fire": (201, 79, 30),
    "air": (95, 114, 133),
}

BOOK_ELEMENTS = {
    "Metabolic Sabotage": "earth",
    "In Sync With Yourself": "earth",
    "Quietly Rich": "earth",
    "When Love Becomes Chains": "water",
    "The Geyser Effect": "water",
    "The Woman He Cannot Possess": "water",
    "Borrowed Death": "water",
    "Burned Out and Still Standing": "fire",
    "The Resilience Equation": "fire",
    "The Three Non-Negotiables": "fire",
    "Hired by Friday": "fire",
    "The Time You Actually Control": "fire",
    "The Mindset You Inherited": "fire",
    "The No You Keep": "fire",
    "The Winning Illusion": "air",
    "Think Like a Stoic, Live Like One": "air",
    "The Last Thirty-Four Seconds": "air",
    "Cracking the Baccarat Code": "air",
}


def element_for(book_title: str | None) -> str | None:
    """Element ("earth"/"water"/"fire"/"air") for a book title, or None.

    Handles the 18 books plus the "The Four Elements — <Element>" items.
    Library/community/newsletter items have no element (gold spine).
    """
    if not book_title:
        return None
    for element in ("earth", "water", "fire", "air"):
        if f"— {element.capitalize()}" in book_title:
            return element
    return BOOK_ELEMENTS.get(book_title)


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
              max_height: int, bold: bool = True) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Pick the largest serif size (118 -> 40) whose wrapped text fits.

    Short quotes get the biggest sizes, so a one-liner fills the poster
    instead of floating in empty cream.
    """
    for size in range(118, 39, -2):
        font = load_font(size, bold=bold)
        lines = wrap_text(draw, text, font, max_width)
        line_height = int(size * 1.42)
        if len(lines) * line_height <= max_height:
            return lines, font
    font = load_font(40, bold=bold)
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


def tracked_width(draw: ImageDraw.ImageDraw, text: str,
                  font: ImageFont.FreeTypeFont, tracking: int) -> int:
    """Pixel width of `text` drawn with `tracking` px between characters."""
    if not text:
        return 0
    return int(draw.textlength(text, font=font)) + tracking * (len(text) - 1)


def wrap_tracked(draw: ImageDraw.ImageDraw, text: str,
                 font: ImageFont.FreeTypeFont, tracking: int,
                 max_width: int) -> list[str]:
    """Word-wrap for letter-spaced (small-caps) text."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if tracked_width(draw, trial, font, tracking) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_tracked(draw: ImageDraw.ImageDraw, cx: int, y: int, text: str,
                 font: ImageFont.FreeTypeFont, tracking: int,
                 fill: tuple[int, int, int]) -> None:
    """Draw `text` centred on `cx`, with `tracking` px between characters."""
    total = tracked_width(draw, text, font, tracking)
    x = cx - total // 2
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += int(draw.textlength(ch, font=font)) + tracking


def derive_transparent_logo() -> str | None:
    """Build assets/logo.png (transparent background) from logo.jpg.

    The repo cannot carry the binary PNG through the snapshot push (UTF-8
    files only), so the transparent logo is derived at runtime from the
    JPG that ships in the repo — same method that produced the verified
    local assets/logo.png (2026-11-29): trim the white margins, alpha
    from the min RGB channel (background is pure white 255; every logo
    colour has min <= 68), linear ramp 232->248, un-multiply to recover
    the true colours from white-blended edge pixels, 0.8 px Gaussian
    blur on the alpha channel only, 1 px alpha erosion to cut the JPEG
    halo. Returns the PNG path, or None on any failure (caller then
    falls back to the JPG, white box and all — never a crash).
    """
    base = os.path.dirname(os.path.abspath(__file__))
    dst = os.path.join(base, "assets", "logo.png")
    if os.path.exists(dst):
        return dst
    src_path = None
    for cand in (os.path.join(base, "assets", "logo.jpg"),
                 os.path.join(base, "..", "redesign", "logo.jpg")):
        if os.path.exists(cand):
            src_path = cand
            break
    if not src_path:
        return None
    try:
        from PIL import ImageChops, ImageFilter, ImageMath
        src = Image.open(src_path).convert("RGB")
        grey = src.convert("L")
        bbox = grey.point(lambda p: 0 if p > 245 else 255).getbbox()
        if not bbox:
            return None
        pad = 12
        bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                min(src.width, bbox[2] + pad),
                min(src.height, bbox[3] + pad))
        rgb = src.crop(bbox)
        r, g, b = rgb.split()
        mn = ImageChops.darker(ImageChops.darker(r, g), b)
        lut = [255 if v <= 232 else
               (0 if v >= 248 else int(255 * (248 - v) / 16))
               for v in range(256)]
        alpha = mn.point(lut)
        af = alpha.convert("F")

        def _unmult(band):
            return ImageMath.eval(
                "convert((a - 255*(1-b/255.0))/max(b/255.0,0.004), 'L')",
                a=band.convert("F"), b=af)

        r2, g2, b2 = _unmult(r), _unmult(g), _unmult(b)
        alpha = alpha.filter(ImageFilter.GaussianBlur(0.8))
        alpha = alpha.filter(ImageFilter.MinFilter(3))
        out = Image.merge("RGBA", (r2, g2, b2, alpha))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        out.save(dst)
        return dst
    except Exception:
        return None


def default_logo_path() -> str | None:
    """Find the Kalanne logo: transparent PNG first, JPG fallback,
    then the workspace copy. The PNG (assets/logo.png) has a real
    transparent background; the JPGs have a white background. When the
    PNG is absent (it cannot travel through the snapshot push), it is
    derived at runtime from the JPG — see derive_transparent_logo()."""
    base = os.path.dirname(os.path.abspath(__file__))
    png = os.path.join(base, "assets", "logo.png")
    if os.path.exists(png):
        return png
    derived = derive_transparent_logo()
    if derived:
        return derived
    for cand in (os.path.join(base, "assets", "logo.jpg"),
                 os.path.join(base, "..", "redesign", "logo.jpg")):
        if os.path.exists(cand):
            return cand
    return None


def load_logo(logo_path: str | None, max_w: int, max_h: int):
    """Load the logo, white margins trimmed, scaled to fit max_w x max_h.

    Returns RGBA when the source has transparency (logo.png — pasted
    with its alpha mask, so no white box on the cream background),
    else RGB as before. Never cropped, never altered."""
    if not logo_path or not os.path.exists(logo_path):
        return None
    try:
        raw = Image.open(logo_path)
    except OSError:
        return None
    pad = 12
    if raw.mode == "RGBA":
        bbox = raw.getchannel("A").getbbox()
        if bbox:
            bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                    min(raw.width, bbox[2] + pad),
                    min(raw.height, bbox[3] + pad))
            logo = raw.crop(bbox)
        else:
            logo = raw
    else:
        rgb = raw.convert("RGB")
        grey = rgb.convert("L")
        bbox = grey.point(lambda p: 0 if p > 245 else 255).getbbox()
        if bbox:
            bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                    min(rgb.width, bbox[2] + pad),
                    min(rgb.height, bbox[3] + pad))
            logo = rgb.crop(bbox)
        else:
            logo = rgb
    scale = min(max_w / logo.width, max_h / logo.height)
    new_w, new_h = int(logo.width * scale), int(logo.height * scale)
    return logo.resize((new_w, new_h), Image.LANCZOS)


def load_cover(cover_path: str | None, width: int):
    """Load a real book cover, scaled to `width` (aspect kept)."""
    if not cover_path or not os.path.exists(cover_path):
        return None
    try:
        raw = Image.open(cover_path).convert("RGB")
    except OSError:
        return None
    scale = width / raw.width
    return raw.resize((width, int(raw.height * scale)), Image.LANCZOS)


def load_cover_h(cover_path: str | None, height: int):
    """Load a real book cover, scaled to `height` (aspect kept)."""
    if not cover_path or not os.path.exists(cover_path):
        return None
    try:
        raw = Image.open(cover_path).convert("RGB")
    except OSError:
        return None
    scale = height / raw.height
    return raw.resize((int(raw.width * scale), height), Image.LANCZOS)


def make_poster(quote: str, out_path: str, attribution: str | None = None,
                book_title: str | None = None, logo_path: str | None = None,
                subline: str | None = None, style: str = "kalanne",
                highlight: str | None = None,
                underline: str | None = None,
                element: str | None = None, cover_path: str | None = None,
                band: str = "left", strip: str = "cover-left") -> str:
    """Render one poster and save it. Returns the output path.

    v2.2 layout (top to bottom): quote (hero, bold serif) -> attribution
    ("— author" or "— Vietnamese proverb", only when given) ->
    "(Book Title)" in small caps with letter-spacing -> gold rule ->
    BOTTOM STRIP, directly on the cream background (no card, no second
    background colour): the real book cover on one side,
    kalannestudio.com centred, and the Kalanne logo on the other side.
    `strip="cover-left"` (default) puts the cover left and the logo
    right; `"cover-right"` swaps them. No brand text anywhere else.
    `subline` is a backwards-compatible alias for `book_title`.

    The cover is ALWAYS present for book items (170 px tall in the
    strip) — long quotes keep their size (never below 56 pt) because
    the strip is fixed and the quote block lives above it. Non-book
    items (tools / newsletter / library / digest / poll / element) get
    the strip with logo + website and no cover. The logo is the
    transparent PNG (assets/logo.png) pasted with its alpha mask, so
    there is no white box on the cream background.

    A thin element spine runs down the left edge (or across the top with
    band="top"), coloured by the book's element; library/community items
    get a gold spine. `element` is derived from `book_title` when omitted.

    Styles:
      kalanne (default) — cream/gold Kalanne look, single gold border.
      mindset — Mindset Reading look: cream paper background, black bold
        serif quote, red underline under each word in `underline`
        (comma-separated), kalannestudio.com in the strip. The
        `highlight` parameter is accepted but ignored (yellow highlight
        removed 2026-11-29, v2.3, per NHAT — bold text on cream only).
    """
    if book_title is None and subline is not None:
        book_title = subline
    if logo_path is None:
        logo_path = default_logo_path()
    if element is None:
        element = element_for(book_title)
    mindset = (style == "mindset")
    bg = PAPER if mindset else CREAM
    quote_fill = INK if mindset else BROWN_DARK
    img = Image.new("RGB", (SIZE, SIZE), bg)
    draw = ImageDraw.Draw(img)

    spine = ELEMENT_COLORS.get(element, GOLD_DARK) if element else GOLD_DARK
    border_col = (90, 80, 60) if mindset else GOLD_DARK

    if mindset:
        # Paper texture: faint fibre speckles (fixed seed, deterministic).
        import random
        rng = random.Random(7)
        for _ in range(900):
            x = rng.randint(40, SIZE - 40)
            y = rng.randint(40, SIZE - 40)
            draw.point((x, y), fill=(232, 226, 208))

    # Single outer border.
    draw.rectangle([28, 28, SIZE - 28, SIZE - 28], outline=border_col,
                   width=3)

    # Element spine (the v2 anchor). Left: a vertical bar inside the
    # border; top: a horizontal bar under the top border.
    if band == "left":
        draw.rounded_rectangle([48, 48, 74, SIZE - 48], radius=13, fill=spine)
        cx = 612  # optical centre of the space right of the spine
    elif band == "top":
        draw.rounded_rectangle([48, 48, SIZE - 48, 74], radius=13, fill=spine)
        cx = SIZE // 2
    else:
        cx = SIZE // 2

    # ---- v2.2 bottom strip: NO card. The book cover, the website
    # line and the Kalanne logo sit directly on the cream background —
    # one single background, no second colour anywhere (NHAT 2026-11-29).
    # The cover is ALWAYS present for book items (170 px tall); the
    # transparent logo (assets/logo.png) is pasted with its alpha mask,
    # so the old white-box artifact is gone without any card. ----
    STRIP_X0, STRIP_X1 = 100, 1100
    STRIP_H = 200
    STRIP_Y1 = SIZE - 60
    STRIP_Y0 = STRIP_Y1 - STRIP_H
    COVER_H = 170
    LOGO_MAX_H = 150

    # Cover first (height-based): always 170 px tall when present.
    cover = load_cover_h(cover_path, COVER_H) if cover_path else None
    cover_w = cover.width if cover is not None else 0

    # Logo sized to fit the strip (never cropped, never altered).
    logo = load_logo(logo_path, max_w=430, max_h=LOGO_MAX_H)
    logo_w = logo.width if logo is not None else 0

    # Attribution line ("— author" / "— Vietnamese proverb").
    attr_font = load_font(34, italic=True)
    attr_lines: list[str] = []
    if attribution:
        attr_lines = wrap_text(draw, f"— {attribution}", attr_font,
                               max_width=860)
    attr_h = len(attr_lines) * int(34 * 1.45) if attr_lines else 0

    # Book title: small caps (uppercase + letter-spacing), bold.
    book_font = load_font(36, bold=True)
    book_tracking = 3
    book_lines: list[str] = []
    if book_title:
        book_lines = wrap_tracked(draw, f"({book_title.upper()})", book_font,
                                  book_tracking, max_width=860)
    book_h = len(book_lines) * int(36 * 1.5) if book_lines else 0

    # Website line (drawn centred in the strip).
    foot_font = load_font(30) if mindset else load_font(38, bold=True)

    # Fixed gaps inside the quote block (the website line and the logo
    # now live in the strip, so the block ends with the gold rule).
    GAP_QUOTE_ATTR = 40
    GAP_ATTR_BOOK = 30
    GAP_BOOK_RULE = 36
    RULE_H = 4

    footer_h = 0
    if attr_lines:
        footer_h += GAP_QUOTE_ATTR + attr_h
    if book_lines:
        footer_h += (GAP_ATTR_BOOK if attr_lines else GAP_QUOTE_ATTR) + book_h
    footer_h += GAP_BOOK_RULE + RULE_H

    # The quote block lives above the strip: top 88, bottom 36 px above
    # the strip. The cover is always in the strip, so the quote keeps its
    # full height — long quotes stay at 56 pt or larger.
    block_top = 88
    block_bottom = STRIP_Y0 - 36
    quote_max_h = max(120, block_bottom - block_top - footer_h)
    lines, font = fit_quote(draw, quote, max_width=860,
                            max_height=quote_max_h, bold=True)
    line_height = int(font.size * 1.42)
    quote_h = len(lines) * line_height

    total_h = quote_h + footer_h
    # Safety net: shrink the quote (never below 56 pt) until the block
    # fits its area — the strip below is fixed and never moves.
    while total_h > (block_bottom - block_top) and font.size > 56:
        size = font.size - 2
        font = load_font(size, bold=True)
        lines = wrap_text(draw, quote, font, max_width=860)
        line_height = int(size * 1.42)
        quote_h = len(lines) * line_height
        total_h = quote_h + footer_h
    y = block_top + max(0, (block_bottom - block_top - total_h) // 2)

    # ---- draw, top to bottom ----
    quote_y = y
    underline_words = {_norm_word(w) for w in (underline or "").split(",")
                       if _norm_word(w)}
    text_y = quote_y
    for li, line in enumerate(lines):
        words = line.split()
        # True bounding box of the rendered line (anchor "ma" = ascender
        # middle), so the underline sits on the real glyphs.
        bbox = draw.textbbox((cx, text_y), line, font=font, anchor="ma")
        line_x0, line_y0, line_x1, line_y1 = bbox
        # Word x-offsets within the line (from the true left edge).
        offsets = []
        x = line_x0
        for w in words:
            offsets.append(x)
            x += draw.textlength(w + " ", font=font)
        draw.text((cx, text_y), line, font=font, fill=quote_fill,
                  anchor="ma")
        # Red underline, crisper (v2: thicker, closer to the baseline).
        if underline_words:
            for i, w in enumerate(words):
                if _norm_word(w) in underline_words:
                    ux0 = offsets[i] - 2
                    ux1 = offsets[i] + draw.textlength(w, font=font) + 2
                    draw.line([(ux0, line_y1 + 4),
                               (ux1, line_y1 + 4)],
                              fill=RED, width=5)
        text_y += line_height
    y = quote_y + quote_h

    # Attribution.
    if attr_lines:
        y += GAP_QUOTE_ATTR
        for a in attr_lines:
            draw.text((cx, y), a, font=attr_font, fill=BROWN, anchor="ma")
            y += int(34 * 1.45)

    # Book title, small caps with letter-spacing.
    if book_lines:
        y += GAP_ATTR_BOOK if attr_lines else GAP_QUOTE_ATTR
        for b in book_lines:
            draw_tracked(draw, cx, y, b, book_font, book_tracking,
                         BROWN_DARK)
            y += int(36 * 1.5)

    # Gold rule closes the quote block.
    y += GAP_BOOK_RULE
    rule_w = 200
    draw.line([(cx - rule_w // 2, y), (cx + rule_w // 2, y)],
              fill=TERRACOTTA if not mindset else (90, 80, 60), width=4)

    # ---- bottom strip, directly on the cream background (v2.2: no
    # card, no second background colour). The cover keeps a thin gold
    # outline so it sits crisp on cream; the logo is pasted with its
    # alpha mask (transparent PNG), so there is no white box. No-cover
    # items keep the same strip with the website centred and the logo
    # on the right.
    strip_cy = STRIP_Y0 + STRIP_H // 2
    if strip == "cover-right":
        cover_x = STRIP_X1 - 22 - cover_w
        logo_x = STRIP_X0 + 22
    else:  # "cover-left" (default): cover left, logo right
        cover_x = STRIP_X0 + 22
        logo_x = STRIP_X1 - 22 - logo_w
    if cover is not None:
        cover_y = STRIP_Y0 + (STRIP_H - cover.height) // 2
        img.paste(cover, (cover_x, cover_y))
        draw.rectangle([cover_x, cover_y,
                        cover_x + cover.width - 1,
                        cover_y + cover.height - 1],
                       outline=GOLD_DARK, width=2)
    # Website centred in the strip.
    web_fill = BROWN if not mindset else (110, 100, 85)
    draw.text((600, strip_cy), "kalannestudio.com", font=foot_font,
              fill=web_fill, anchor="ma")
    if logo is not None:
        logo_y = STRIP_Y0 + (STRIP_H - logo.height) // 2
        if logo.mode == "RGBA":
            img.paste(logo, (logo_x, logo_y), logo)
        else:
            img.paste(logo, (logo_x, logo_y))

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

# v2 samples (2026-11-29, truth-mode redesign — the final design):
# 8  kalanne v2, short quote, Fire book, left spine.
# 9  kalanne v2, long verified quote (Epictetus k158, 102 chars), Air.
# 10 mindset v2, Vietnamese proverb, Fire spine, red underline
#    (the yellow highlight it had in v2 was removed in v2.3).
# 11 same quote as 8, with the real book-cover thumbnail on top.
SAMPLES_V2 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-8.jpg",
     "kalanne", None, None, None),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-9.jpg", "kalanne", None, None, None),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-10.jpg",
     "mindset", "Hardship tests strength", "gold", None),
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-11.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
]

# v2.1 samples (2026-11-29, NHAT: cover + logo on EVERY poster):
# 12 kalanne v2.1, NHAT's favourite No You Keep quote, cover + logo strip.
# 13 kalanne v2.1, long verified quote (Epictetus k158, 102 chars), Air,
#    cover + logo strip, quote still >= 56 pt.
# 14 mindset v2.1, Vietnamese proverb, Fire spine, cover + logo strip.
# 15 kalanne v2.1, short proverb quote, Quietly Rich, Earth spine.
SAMPLES_V21 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-12.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-13.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-14.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-15.jpg",
     "kalanne", None, None, "quietly-rich.webp"),
]

# v2.2 samples (2026-11-29, NHAT: white card removed, one background):
# same 4 quotes as samples 12-15, for direct comparison.
# 16 kalanne v2.2, No You Keep quote, Fire spine, no card.
# 17 kalanne v2.2, long Epictetus k158, Air spine, no card.
# 18 mindset v2.2, Vietnamese proverb, Fire spine, no card.
# 19 kalanne v2.2, short proverb, Quietly Rich, Earth spine, no card.
SAMPLES_V22 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-16.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-17.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-18.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-19.jpg",
     "kalanne", None, None, "quietly-rich.webp"),
]

# v2.3 samples (2026-11-29, NHAT: yellow highlight removed):
# same 4 quotes as samples 12-15 / 16-19, for direct comparison.
# 20 kalanne v2.3, No You Keep quote, Fire spine.
# 21 kalanne v2.3, long Epictetus k158, Air spine.
# 22 mindset v2.3, Vietnamese proverb, Fire spine, NO yellow highlight.
# 23 kalanne v2.3, short proverb, Quietly Rich, Earth spine.
SAMPLES_V23 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-20.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-21.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-22.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-23.jpg",
     "kalanne", None, None, "quietly-rich.webp"),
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
                             "(paper, black serif, red underline, watermark)")
    parser.add_argument("--highlight", default=None,
                        help="Accepted but ignored (yellow highlight removed in v2.3)")
    parser.add_argument("--underline", default=None,
                        help="Comma-separated words to underline red "
                             "(mindset style)")
    parser.add_argument("--element", default=None,
                        choices=["earth", "water", "fire", "air"],
                        help="Element spine colour (default: derived from "
                             "the book title)")
    parser.add_argument("--cover", default=None,
                        help="Real book-cover image path (or a bare slug, "
                             "resolved under assets/covers/)")
    parser.add_argument("--band", default="left",
                        choices=["left", "top", "none"],
                        help="Element spine position: left edge, top edge, "
                             "or none")
    parser.add_argument("--strip", default="cover-left",
                        choices=["cover-left", "cover-right"],
                        help="Bottom strip arrangement: cover left + logo "
                             "right (default), or cover right + logo left")
    parser.add_argument("--out", default=None, help="Output JPEG path")
    parser.add_argument("--logo", default=None,
                        help="Logo image path (default: assets/logo.jpg)")
    parser.add_argument("--samples", action="store_true",
                        help="Generate the 7 built-in sample posters into posters/")
    parser.add_argument("--v2-samples", action="store_true",
                        help="Generate the v2 sample posters 8-11 into posters/")
    parser.add_argument("--v21-samples", action="store_true",
                        help="Generate the v2.1 sample posters 12-15 into posters/")
    parser.add_argument("--v22-samples", action="store_true",
                        help="Generate the v2.2 sample posters 16-19 into posters/")
    parser.add_argument("--v23-samples", action="store_true",
                        help="Generate the v2.3 sample posters 20-23 into posters/")
    args = parser.parse_args(argv)

    base = os.path.dirname(os.path.abspath(__file__))
    logo = args.logo or default_logo_path()

    if args.v23_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V23:
            cover_path = None
            if cover:
                cand = (cover if os.path.sep in cover else
                        os.path.join(covers_dir, cover))
                cover_path = cand if os.path.exists(cand) else None
            path = make_poster(quote, os.path.join(out_dir, name),
                               attribution=attribution, book_title=book_title,
                               logo_path=logo, style=style,
                               highlight=hl, underline=ul,
                               cover_path=cover_path)
            print(f"wrote {path}")
        return 0

    if args.v22_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V22:
            cover_path = None
            if cover:
                cand = (cover if os.path.sep in cover else
                        os.path.join(covers_dir, cover))
                cover_path = cand if os.path.exists(cand) else None
            path = make_poster(quote, os.path.join(out_dir, name),
                               attribution=attribution, book_title=book_title,
                               logo_path=logo, style=style,
                               highlight=hl, underline=ul,
                               cover_path=cover_path)
            print(f"wrote {path}")
        return 0

    if args.v21_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V21:
            cover_path = None
            if cover:
                cand = (cover if os.path.sep in cover else
                        os.path.join(covers_dir, cover))
                cover_path = cand if os.path.exists(cand) else None
            path = make_poster(quote, os.path.join(out_dir, name),
                               attribution=attribution, book_title=book_title,
                               logo_path=logo, style=style,
                               highlight=hl, underline=ul,
                               cover_path=cover_path)
            print(f"wrote {path}")
        return 0

    if args.v2_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V2:
            cover_path = None
            if cover:
                cand = (cover if os.path.sep in cover else
                        os.path.join(covers_dir, cover))
                cover_path = cand if os.path.exists(cand) else None
            path = make_poster(quote, os.path.join(out_dir, name),
                               attribution=attribution, book_title=book_title,
                               logo_path=logo, style=style,
                               highlight=hl, underline=ul,
                               cover_path=cover_path)
            print(f"wrote {path}")
        return 0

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
        parser.error("--samples, --v2-samples, or both --text and --out are required")
    cover_path = None
    if args.cover:
        covers_dir = os.path.join(base, "assets", "covers")
        cand = (args.cover if os.path.sep in args.cover else
                os.path.join(covers_dir, args.cover))
        cover_path = cand if os.path.exists(cand) else None
        if cover_path is None:
            print(f"WARNING: cover not found: {args.cover}", file=sys.stderr)
    path = make_poster(args.text, args.out, attribution=args.attribution,
                       book_title=args.book_title or args.subline,
                       logo_path=logo, style=args.style,
                       highlight=args.highlight, underline=args.underline,
                       element=args.element, cover_path=cover_path,
                       band=args.band, strip=args.strip)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
