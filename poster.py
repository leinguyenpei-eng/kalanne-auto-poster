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

v2.4 design (2026-12-01, Alexia: "chinh cho vua mat" — Luxury Old Money
pass after seeing the live Telegram channel, @kalannestudio):
  * LOGO WHITE BOX KILLED PROPERLY. The v2.2 fix was fragile: the
    transparent logo was derived by WRITING assets/logo.png to disk,
    every failure was swallowed (`except: return None`), and the code
    then silently fell back to the white-background JPG, which
    load_logo returned as RGB and make_poster pasted WITHOUT a mask —
    a white rectangle on cream whenever the derivation hiccuped, and
    the channel's first posts (rendered before v2.2 even landed) show
    exactly that. Now the alpha is ALWAYS derived IN MEMORY from
    whatever logo file is given (PNG alpha is used as-is; a JPG gets
    the min-channel alpha + un-multiply treatment in memory), load_logo
    ALWAYS returns RGBA, and the poster pastes it with its mask. There
    is no RGB fallback path left to resurrect the white box.
  * ROOMIER FOOTER STRIP. The strip grows 200 -> 230 px tall, the
    cover grows 170 -> 190 px, the logo 150 -> 180 px max height, and
    the website line is letter-spaced, truly centre-anchored in the
    strip and centred in the free zone between cover and logo — in the
    v2.3 code it was drawn with anchor "ma" AT the strip centre, which
    pushed it into the strip's lower half, squeezed against the logo.
  * NON-BOOK ITEMS ARE FULL CITIZENS. Library / community posters (no
    cover) get a small champagne-gold diamond ornament in the cover
    zone, so their strip balances exactly like a book poster's, and
    they use the identical hero sizing / centred group as book items
    (the off-system "Some books find you." on the channel was a v1
    render — small light text, centred white-box logo — not this
    layout at all).
  * MUTED LUXURY PALETTE. Bright orange/terracotta is gone from the
    poster's own elements: the rule under the quote and the Fire spine
    are now a muted clay, Water is a desaturated sage-teal, Air a warm
    grey, and the golds are champagne (the logo's own colours are the
    brand asset and stay untouched). Cream / chocolate brown /
    champagne gold carry the look — old money, not orange.

v2.5 design (2026-12-01, ChatGPT review of v2.4 — scores 7–8.5/10,
"NEEDS REFINEMENT: consistent templates -> consistent brand identity"):
  * POSTER-SPECIFIC MUTED LOGO. The logo ARTWORK itself still carried
    saturated orange / yellow-orange accents that clashed with the
    muted palette. load_logo() now remaps the logo's colours IN MEMORY
    for posters only (assets/logo.jpg is never modified and the
    original brand logo is untouched): the crescent stays Deep
    Chocolate Brown, the K/flame's saturated orange-red becomes Muted
    Clay, the yellow leaf becomes Muted Champagne Gold, the script
    stays brown. The remap works in HSV space on the RGB channels; the
    alpha from the v2.4 pipeline is untouched, so the white box stays
    dead (verified: bright saturated-orange pixels in the logo go to
    ~0, corner alpha stays 0).
  * LAYOUT REFINEMENT. The left spine slims 26 -> 17 px and its
    colours soften; the website line drops 40 -> 35 pt; the footer
    strip grows 230 -> 255 px and the cover 190 -> 215 px so books
    read as objects, not thumbnails; and the quote group is centred
    with a slight downward bias in the space above the strip, closing
    the dead gap the review flagged under the quote block.
  * THREE EDITORIAL FAMILIES, ONE SYSTEM (the `layout` parameter,
    auto-derived when not passed):
      - "library"  (LIBRARY EDITORIAL): no-cover / non-book items.
        The champagne diamond ornament plus a very subtle large serif
        "K" monogram watermark behind the quote block.
      - "spotlight" (BOOK SPOTLIGHT): book items with a cover. The
        larger cover gets a soft shadow and a double champagne frame —
        the book is the hero object of the strip.
      - "quote"    (LITERARY QUOTE): items with an attribution
        (proverb / verified quote). More generous quote leading
        (1.42 -> 1.55) and wider gaps around the attribution, so the
        quote breathes and the attribution sits elegantly under it.
    Auto-derivation order: attribution -> "quote", cover -> "spotlight",
    otherwise -> "library". All three share the same border, spine,
    strip, muted logo and palette — one Kalanne system.

v2.6 design (2026-12-01, ChatGPT approval of v2.5 at 8.5/10 —
REFINEMENTS ONLY, no redesign):
  * WATERMARK QUIETER. The library family's serif "K" monogram drops
    from a 7% to a 4% blend toward deep champagne — still perceptible
    behind the quote, no longer competing with the headline.
  * SPOTLIGHT COVERS GROW. Cover 215 -> 235 px, strip 255 -> 275 px,
    logo max height 190 -> 200 px, and the spotlight shadow is a touch
    deeper (offset 9/11 px, 26% blend) — books read as objects with
    real presence while the composition stays uncluttered.
  * FOOTER BALANCE. Cover and logo now sit on symmetric 24 px strip
    margins, the no-cover ornament centres where a cover's centre
    would be, and the website line is centred on the strip centre by
    its real glyph box — cover, website and logo share one centre
    line and one horizontal rhythm, deliberately.
  * GENRE ACCENT SYSTEM. The spine and the rule now take their colour
    from GENRE_ACCENTS, a small closed map routed deterministically
    from the book (genre_for / GENRE_BY_BOOK): library = Champagne
    Gold, wealth = Chocolate, love & mind = Sage Teal, health = Muted
    Clay. The teal on a love book and the clay on a health book are
    the system speaking, not random picks. No new colours introduced.
  * ATTRIBUTION AUDIT (content_bank.json). Every "Vietnamese proverb"
    item was checked against its recorded source: 169 keep the label;
    the 6 whose own source note flags a classical origin or a popular
    modern saying (k024, k025, k066, k083, k121, k137) are relabelled
    "Vietnamese wisdom". Quote texts are untouched.

Usage:
    python poster.py --text "Some books find you." --out posters/sample-1.jpg
    python poster.py --samples            # generate the 7 built-in samples
    python poster.py --v2-samples         # generate the v2 samples 8-11
    python poster.py --v21-samples        # generate the v2.1 samples 12-15
    python poster.py --v22-samples        # generate the v2.2 samples 16-19
    python poster.py --v23-samples        # generate the v2.3 samples 20-23
    python poster.py --v24-samples        # generate the v2.4 samples 24-27
    python poster.py --v25-samples        # generate the v2.5 samples 28-31
    python poster.py --v26-samples        # generate the v2.6 samples 32-35
    python poster.py --text "..." --attribution "Vietnamese proverb" \
        --book-title "The Resilience Equation" --out out.jpg

Only dependency: Pillow. No network access needed.
"""

from __future__ import annotations

import argparse
import colorsys
import glob
import os
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

# Brand palette (Kalanne by Le) — v2.4: muted Luxury Old Money tones.
# Cream / chocolate brown / champagne gold; no bright orange anywhere
# in the poster's own elements.
CREAM = (247, 241, 230)
BROWN_DARK = (74, 50, 32)
BROWN = (122, 82, 48)
TERRACOTTA = (176, 116, 84)   # v2.4: muted clay (was bright 217, 93, 43)
GOLD = (198, 164, 105)        # v2.4: champagne (was bright 242, 176, 78)
GOLD_DARK = (168, 132, 74)    # v2.4: deep champagne (was 196, 141, 58)
MUTED = (120, 102, 84)

# Mindset Reading style (copied from the model channel, 2026-11-28):
# cream paper background, black serif quote, red underline on key words,
# small kalannestudio.com watermark. (The yellow highlight was removed
# 2026-11-29, v2.3, per NHAT — bold text on cream is enough.)
PAPER = (246, 241, 227)
INK = (26, 26, 26)
RED = (164, 74, 58)           # v2.4: softened brick (was 192, 57, 43)
WATERMARK_GREY = (140, 130, 115)

# Four Elements spine colours. v2.4 muted them toward the Luxury Old
# Money palette: Earth = warm brown, Water = desaturated sage-teal,
# Fire = muted clay (no longer bright terracotta), Air = warm grey.
# v2.5 softens them a touch further (the spine also slims to 17 px).
ELEMENT_COLORS = {
    "earth": (124, 92, 62),
    "water": (84, 114, 112),
    "fire": (174, 112, 86),
    "air": (118, 124, 124),
}

# v2.5 poster-logo remap targets (see _mute_logo_colours): the muted
# twins of the logo artwork's two saturated accents.
MUTED_CLAY = (168, 102, 74)
MUTED_CHAMPAGNE = (198, 164, 105)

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


# v2.6: controlled per-genre accent system (ChatGPT's long-term
# direction, set at the v2.5 approval). The spine and the rule under
# the quote take their colour from the item's GENRE via this small
# closed map — never ad hoc, and no colour outside it is introduced:
#   library   -> Champagne Gold (deep champagne): brand / community
#   wealth    -> Chocolate (muted gold-brown):    money, work, risk
#   love_mind -> Sage Teal:                       love, mind, emotion
#   health    -> Muted Clay:                      body, health, burnout
# The genre is derived deterministically from the book title
# (GENRE_BY_BOOK); the Four Elements series posts are brand posts and
# take "library"; unlisted titles fall back through their element
# (GENRE_BY_ELEMENT). ELEMENT_COLORS above is kept for reference but
# no longer drives the spine.
GENRE_ACCENTS = {
    "library": GOLD_DARK,
    "wealth": BROWN,
    "love_mind": (84, 114, 112),
    "health": TERRACOTTA,
}

GENRE_BY_BOOK = {
    "Metabolic Sabotage": "health",
    "In Sync With Yourself": "health",
    "Burned Out and Still Standing": "health",
    "Quietly Rich": "wealth",
    "Hired by Friday": "wealth",
    "The Winning Illusion": "wealth",
    "Cracking the Baccarat Code": "wealth",
    "The Last Thirty-Four Seconds": "wealth",
    "When Love Becomes Chains": "love_mind",
    "The Woman He Cannot Possess": "love_mind",
    "The Geyser Effect": "love_mind",
    "Borrowed Death": "love_mind",
    "The Mindset You Inherited": "love_mind",
    "Think Like a Stoic, Live Like One": "love_mind",
    "The No You Keep": "love_mind",
    "The Resilience Equation": "love_mind",
    "The Three Non-Negotiables": "love_mind",
    "The Time You Actually Control": "love_mind",
}

GENRE_BY_ELEMENT = {
    "earth": "wealth",
    "water": "love_mind",
    "fire": "health",
    "air": "love_mind",
}


def genre_for(book_title: str | None, element: str | None = None) -> str:
    """Genre accent key for an item (v2.6 system, see GENRE_ACCENTS).

    Deterministic: book title first (GENRE_BY_BOOK), then the Four
    Elements series (brand posts -> "library"), then the element
    fallback for unlisted titles, else "library".
    """
    if book_title:
        if book_title in GENRE_BY_BOOK:
            return GENRE_BY_BOOK[book_title]
        if "Four Elements" in book_title:
            return "library"
    if element is None:
        element = element_for(book_title)
    if element in GENRE_BY_ELEMENT:
        return GENRE_BY_ELEMENT[element]
    return "library"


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
              max_height: int, bold: bool = True,
              lh: float = 1.42) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Pick the largest serif size (118 -> 40) whose wrapped text fits.

    Short quotes get the biggest sizes, so a one-liner fills the poster
    instead of floating in empty cream. `lh` is the line-height factor
    (v2.5: the literary-quote family uses a more generous 1.55).
    """
    for size in range(118, 39, -2):
        font = load_font(size, bold=bold)
        lines = wrap_text(draw, text, font, max_width)
        line_height = int(size * lh)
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


def _logo_rgba_in_memory(rgb: Image.Image) -> Image.Image:
    """RGBA logo from an RGB (white-background) logo image, IN MEMORY.

    v2.4 replacement for the v2.2 disk-writing derivation. Same proven
    method (2026-11-29): alpha from the min RGB channel (the logo's
    background is pure white 255; every logo colour has min <= 68),
    linear ramp 232->248, un-multiply to recover the true colours from
    white-blended edge pixels, 0.8 px Gaussian blur on the alpha only,
    1 px alpha erosion to cut the JPEG halo. If the un-multiply step
    ever fails, fall back to the plain min-channel alpha — the result
    is STILL an RGBA image with a transparent background, never an RGB
    white box. This function does not write anything to disk, so it
    works identically in GitHub Actions, locally, anywhere.
    """
    from PIL import ImageChops, ImageFilter, ImageMath
    r, g, b = rgb.split()
    mn = ImageChops.darker(ImageChops.darker(r, g), b)
    lut = [255 if v <= 232 else
           (0 if v >= 248 else int(255 * (248 - v) / 16))
           for v in range(256)]
    alpha = mn.point(lut)
    try:
        af = alpha.convert("F")

        def _unmult(band):
            return ImageMath.eval(
                "convert((a - 255*(1-b/255.0))/max(b/255.0,0.004), 'L')",
                a=band.convert("F"), b=af)

        r, g, b = _unmult(r), _unmult(g), _unmult(b)
    except Exception:
        pass  # plain alpha is enough; never fall back to a white box
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.8))
    alpha = alpha.filter(ImageFilter.MinFilter(3))
    return Image.merge("RGBA", (r, g, b, alpha))


def _mute_logo_colours(logo: Image.Image) -> Image.Image:
    """Poster-specific MUTED recolour of the logo artwork (v2.5).

    The original logo carries two saturated accents that clash with
    the muted Luxury Old Money palette: an orange-red K/flame detail
    (hue ~12 deg, e.g. RGB 240,80,32) and a yellow-orange leaf
    (hue ~33 deg, e.g. RGB 240,160,64). For POSTERS ONLY, those hues
    are remapped in HSV space — the flame band to Muted Clay, the leaf
    band to Muted Champagne Gold — keeping each pixel's value (capped
    at the target's value, so shading survives but nothing stays
    bright). The crescent and script are chocolate browns (value too
    low to enter either band) and pass through untouched, as does the
    alpha channel: the white box stays dead. assets/logo.jpg is never
    modified and the original brand logo is never replaced — this
    treatment exists only in the rendered poster, in memory.
    """
    clay_h, clay_s, clay_v = colorsys.rgb_to_hsv(
        *(c / 255 for c in MUTED_CLAY))
    champ_h, champ_s, champ_v = colorsys.rgb_to_hsv(
        *(c / 255 for c in MUTED_CHAMPAGNE))
    out = []
    for r, g, b, a in logo.getdata():
        if a:
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            hd = h * 360
            if (hd <= 20 or hd >= 345) and s > 0.45 and v > 0.5:
                # Saturated orange-red (flame / K detail) -> muted clay.
                r, g, b = (int(c * 255) for c in colorsys.hsv_to_rgb(
                    clay_h, min(s, clay_s), min(v, clay_v + 0.05)))
            elif 20 < hd <= 50 and s > 0.45 and v > 0.65:
                # Bright yellow-orange (leaf) -> muted champagne gold.
                r, g, b = (int(c * 255) for c in colorsys.hsv_to_rgb(
                    champ_h, min(s, champ_s), min(v, champ_v + 0.04)))
        out.append((r, g, b, a))
    muted = Image.new("RGBA", logo.size)
    muted.putdata(out)
    return muted


def derive_transparent_logo() -> str | None:
    """DEPRECATED (kept for backwards compatibility): v2.2 wrote a
    transparent assets/logo.png to disk at runtime. v2.4 derives the
    alpha in memory instead (see _logo_rgba_in_memory / load_logo), so
    this only reports an already-existing PNG, if any."""
    base = os.path.dirname(os.path.abspath(__file__))
    png = os.path.join(base, "assets", "logo.png")
    return png if os.path.exists(png) else None


def default_logo_path() -> str | None:
    """Find the Kalanne logo file: PNG first, then the JPG, then the
    workspace copy. Since v2.4 the file's own format no longer decides
    whether the poster gets a white box — load_logo() turns ANY of
    these into an RGBA logo with a transparent background, in memory."""
    base = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(base, "assets", "logo.png"),
                 os.path.join(base, "assets", "logo.jpg"),
                 os.path.join(base, "..", "redesign", "logo.jpg")):
        if os.path.exists(cand):
            return cand
    return None


def load_logo(logo_path: str | None, max_w: int, max_h: int):
    """Load the logo, margins trimmed, scaled to fit max_w x max_h.

    v2.4: ALWAYS returns RGBA with a transparent background. A source
    with real alpha is used as-is; a white-background JPG gets its
    alpha derived in memory (_logo_rgba_in_memory). There is no RGB
    return path — the white-box logo of the early channel posts came
    from exactly that fallback, and it is gone.
    v2.5: the returned logo's colours are muted for posters
    (_mute_logo_colours — flame -> clay, leaf -> champagne; browns and
    alpha untouched). The source file itself is never recoloured or
    cropped beyond its margins."""
    if not logo_path or not os.path.exists(logo_path):
        return None
    try:
        raw = Image.open(logo_path)
        raw.load()
    except OSError:
        return None
    pad = 12
    if raw.mode in ("RGBA", "LA") or (raw.mode == "P" and "transparency" in raw.info):
        logo = raw.convert("RGBA")
        bbox = logo.getchannel("A").getbbox()
        if bbox:
            bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                    min(logo.width, bbox[2] + pad),
                    min(logo.height, bbox[3] + pad))
            logo = logo.crop(bbox)
    else:
        rgb = raw.convert("RGB")
        grey = rgb.convert("L")
        bbox = grey.point(lambda p: 0 if p > 245 else 255).getbbox()
        if bbox:
            bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                    min(rgb.width, bbox[2] + pad),
                    min(rgb.height, bbox[3] + pad))
            rgb = rgb.crop(bbox)
        logo = _logo_rgba_in_memory(rgb)
    # Safety net: the corners of the trimmed logo must be transparent.
    # If they are not (an unexpected source format), force the alpha
    # derivation on the RGB channels rather than paste a white box.
    corners = [logo.getpixel((0, 0))[3], logo.getpixel((logo.width - 1, 0))[3],
               logo.getpixel((0, logo.height - 1))[3],
               logo.getpixel((logo.width - 1, logo.height - 1))[3]]
    if min(corners) > 10:
        logo = _logo_rgba_in_memory(logo.convert("RGB"))
    scale = min(max_w / logo.width, max_h / logo.height)
    new_w, new_h = int(logo.width * scale), int(logo.height * scale)
    logo = logo.resize((new_w, new_h), Image.LANCZOS)
    # v2.5: poster-specific muted recolour (alpha untouched).
    return _mute_logo_colours(logo)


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
                band: str = "left", strip: str = "cover-left",
                layout: str | None = None) -> str:
    """Render one poster and save it. Returns the output path.

    v2.5 layout (top to bottom): quote (hero, bold serif) -> attribution
    ("— author" or "— Vietnamese proverb", only when given) ->
    "(Book Title)" in small caps with letter-spacing -> genre-accent
    rule (v2.6; muted clay before) ->
    BOTTOM STRIP (275 px since v2.6, directly on the cream background,
    no card, no second background colour): the real book cover on one
    side (or a champagne diamond ornament for non-book items),
    kalannestudio.com letter-spaced and centred in the free zone, and
    the Kalanne logo — always RGBA, always pasted with its alpha mask,
    its saturated accents muted in memory — on the other side.
    `strip="cover-left"` (default) puts the cover left and the logo
    right; `"cover-right"` swaps them. No brand text anywhere else.
    `subline` is a backwards-compatible alias for `book_title`.

    Editorial families (v2.5, `layout`): "library" (no cover: diamond
    ornament + faint serif "K" monogram watermark behind the quote),
    "spotlight" (book cover: larger cover with a soft shadow and
    double champagne frame), "quote" (attribution present: more
    generous 1.55 leading and wider attribution gaps). When `layout`
    is None it is auto-derived — attribution -> "quote", cover ->
    "spotlight", otherwise "library". One system across all three:
    same border, 17 px softened spine, strip and muted logo.

    The cover is ALWAYS present for book items (235 px tall in the
    strip since v2.6) — long quotes keep their size (never below
    56 pt) because the strip is fixed and the quote block lives above
    it. Non-book items (tools / newsletter / library / digest / poll /
    element) get the same strip with a champagne diamond ornament in
    the cover zone. The logo is always RGBA (alpha derived in memory
    for JPG sources) and pasted with its alpha mask, so there is no
    white box.

    A slim spine runs down the left edge (or across the top with
    band="top"), coloured since v2.6 by the item's genre accent
    (GENRE_ACCENTS via genre_for — library gold, wealth chocolate,
    love & mind sage teal, health muted clay); before v2.6 it was
    coloured directly by the book's element. `element` is derived
    from `book_title` when omitted.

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

    # v2.6: the spine and the rule take the item's GENRE accent from
    # the controlled GENRE_ACCENTS map (genre_for) — intentional and
    # documented per genre, never ad hoc. (Pre-v2.6 the spine was
    # coloured directly by the book's element via ELEMENT_COLORS.)
    accent = GENRE_ACCENTS[genre_for(book_title, element)]
    # v2.5: soften the spine colour ~12% toward the background.
    spine = tuple(int(c + (b - c) * 0.12) for c, b in zip(accent, bg))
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
    # v2.5: the spine slims 26 -> 17 px (ChatGPT review: lighter anchor).
    if band == "left":
        draw.rounded_rectangle([48, 48, 65, SIZE - 48], radius=8, fill=spine)
        cx = 612  # optical centre of the space right of the spine
    elif band == "top":
        draw.rounded_rectangle([48, 48, SIZE - 48, 65], radius=8, fill=spine)
        cx = SIZE // 2
    else:
        cx = SIZE // 2

    # ---- v2.2 bottom strip: NO card. The book cover, the website
    # line and the Kalanne logo sit directly on the cream background —
    # one single background, no second colour anywhere (NHAT 2026-11-29).
    # The cover is ALWAYS present for book items (235 px tall since
    # v2.6); the logo (always RGBA since v2.4, colour-muted since
    # v2.5) is pasted with its alpha mask, so the old white-box
    # artifact is gone without any card. ----
    STRIP_X0, STRIP_X1 = 100, 1100
    STRIP_H = 275
    STRIP_Y1 = SIZE - 50
    STRIP_Y0 = STRIP_Y1 - STRIP_H
    COVER_H = 235
    LOGO_MAX_H = 200
    # v2.6: one deliberate margin on both sides of the strip — the
    # cover's left edge and the logo's right edge mirror each other.
    STRIP_MARGIN = 24

    # Cover first (height-based): always 235 px tall when present
    # (v2.6: 215 -> 235 so Spotlight covers carry more presence).
    cover = load_cover_h(cover_path, COVER_H) if cover_path else None
    cover_w = cover.width if cover is not None else 0

    # v2.5 editorial family: explicit `layout` wins; otherwise derive —
    # attribution -> "quote", cover -> "spotlight", else "library".
    if layout is None:
        if attribution:
            layout = "quote"
        elif cover is not None:
            layout = "spotlight"
        else:
            layout = "library"

    # Logo sized to fit the strip. v2.4: load_logo ALWAYS returns
    # RGBA (transparent background, derived in memory for JPG sources),
    # so the paste below can always use the alpha mask.
    logo = load_logo(logo_path, max_w=400, max_h=LOGO_MAX_H)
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

    # Website line (drawn in the strip, letter-spaced).
    # v2.5: 40 -> 35 pt (ChatGPT review: the strip was shouting).
    foot_font = load_font(28) if mindset else load_font(35, bold=True)
    foot_tracking = 2

    # Fixed gaps inside the quote block (the website line and the logo
    # now live in the strip, so the block ends with the gold rule).
    # v2.5: the literary-quote family breathes — wider gaps around the
    # attribution and more generous quote leading (see lh below).
    GAP_QUOTE_ATTR = 52 if layout == "quote" else 40
    GAP_ATTR_BOOK = 36 if layout == "quote" else 30
    GAP_BOOK_RULE = 36
    RULE_H = 4
    lh = 1.55 if layout == "quote" else 1.42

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
                            max_height=quote_max_h, bold=True, lh=lh)
    line_height = int(font.size * lh)
    quote_h = len(lines) * line_height

    total_h = quote_h + footer_h
    # Safety net: shrink the quote (never below 56 pt) until the block
    # fits its area — the strip below is fixed and never moves.
    while total_h > (block_bottom - block_top) and font.size > 56:
        size = font.size - 2
        font = load_font(size, bold=True)
        lines = wrap_text(draw, quote, font, max_width=860)
        line_height = int(size * lh)
        quote_h = len(lines) * line_height
        total_h = quote_h + footer_h
    # v2.5: centre with a slight downward bias (0.58 of the slack goes
    # above the group) — v2.4's dead-even centre left a dead gap
    # between the rule and the strip that the review flagged.
    y = block_top + max(0, int((block_bottom - block_top - total_h) * 0.58))

    if layout == "library" and not mindset:
        # LIBRARY EDITORIAL (v2.5): a very subtle large serif "K"
        # monogram watermark behind the quote block — the background
        # colour blended toward deep champagne, barely visible on
        # the cream. Drawn before the quote so the text sits on top.
        # v2.6: the blend drops 7% -> 4% (ChatGPT: at 7% the monogram
        # competed a little with the headline).
        wm_font = load_font(560, bold=True)
        wm_fill = tuple(int(b + (g - b) * 0.04)
                        for b, g in zip(bg, GOLD_DARK))
        wm_cy = (block_top + block_bottom) // 2
        draw.text((cx, wm_cy), "K", font=wm_font, fill=wm_fill,
                  anchor="mm")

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

    # Genre-accent rule closes the quote block (v2.6: the rule takes
    # the same GENRE_ACCENTS colour as the spine; before, it was
    # always muted clay).
    y += GAP_BOOK_RULE
    rule_w = 200
    draw.line([(cx - rule_w // 2, y), (cx + rule_w // 2, y)],
              fill=accent if not mindset else (90, 80, 60), width=4)

    # ---- bottom strip, directly on the cream background (v2.2: no
    # card, no second background colour). The cover keeps a thin gold
    # outline so it sits crisp on cream; the logo is pasted with its
    # alpha mask (transparent PNG), so there is no white box. No-cover
    # items keep the same strip with the website centred and the logo
    # on the right.
    strip_cy = STRIP_Y0 + STRIP_H // 2
    # v2.6: cover and logo sit on the same STRIP_MARGIN from their
    # strip edges, so the footer's horizontal rhythm is deliberate
    # and mirrored in both strip arrangements.
    if strip == "cover-right":
        cover_x = STRIP_X1 - STRIP_MARGIN - cover_w
        logo_x = STRIP_X0 + STRIP_MARGIN
    else:  # "cover-left" (default): cover left, logo right
        cover_x = STRIP_X0 + STRIP_MARGIN
        logo_x = STRIP_X1 - STRIP_MARGIN - logo_w
    if cover is not None:
        cover_y = STRIP_Y0 + (STRIP_H - cover.height) // 2
        if layout == "spotlight":
            # BOOK SPOTLIGHT (v2.5): a soft shadow (background blended
            # toward brown) and a double champagne frame make the
            # larger cover read as a physical object on the cream.
            # v2.6: shadow a touch deeper (offset 9/11, 26% blend) to
            # match the bigger 235 px cover's presence.
            shadow_fill = tuple(int(b + (t - b) * 0.26)
                                for b, t in zip(bg, BROWN_DARK))
            draw.rectangle([cover_x + 9, cover_y + 11,
                            cover_x + cover.width - 1 + 9,
                            cover_y + cover.height - 1 + 11],
                           fill=shadow_fill)
        img.paste(cover, (cover_x, cover_y))
        draw.rectangle([cover_x, cover_y,
                        cover_x + cover.width - 1,
                        cover_y + cover.height - 1],
                       outline=GOLD_DARK, width=2)
        if layout == "spotlight":
            draw.rectangle([cover_x + 5, cover_y + 5,
                            cover_x + cover.width - 6,
                            cover_y + cover.height - 6],
                           outline=GOLD, width=1)
    else:
        # v2.4: no-cover items (library / community) get a champagne
        # diamond ornament in the cover zone, so their strip balances
        # exactly like a book poster's instead of sitting empty.
        # v2.6: the ornament centres where a cover's centre would be
        # (strip margin + half a typical 235 px cover's width), so
        # the rhythm is identical with or without a cover.
        if strip == "cover-right":
            orn_cx = STRIP_X1 - STRIP_MARGIN - 78
        else:
            orn_cx = STRIP_X0 + STRIP_MARGIN + 78
        r_out, r_in = 44, 26
        draw.polygon([(orn_cx, strip_cy - r_out), (orn_cx + r_out, strip_cy),
                      (orn_cx, strip_cy + r_out), (orn_cx - r_out, strip_cy)],
                     outline=GOLD_DARK, width=3)
        draw.polygon([(orn_cx, strip_cy - r_in), (orn_cx + r_in, strip_cy),
                      (orn_cx, strip_cy + r_in), (orn_cx - r_in, strip_cy)],
                     outline=GOLD, width=2)
        draw.ellipse([orn_cx - 5, strip_cy - 5, orn_cx + 5, strip_cy + 5],
                     fill=GOLD_DARK)
    # Website line, v2.4: letter-spaced and centred in the FREE zone
    # between the cover/ornament and the logo, truly middle-anchored
    # on the strip centre (v2.3 used anchor "ma" at the centre, which
    # pushed the line into the strip's lower half). v2.5: 35 pt bold —
    # quieter, still readable at Telegram thumbnail size.
    web_fill = BROWN_DARK if not mindset else (110, 100, 85)
    if strip == "cover-right":
        zone_x0 = logo_x + logo_w + 28
        zone_x1 = (cover_x - 28) if cover is not None else orn_cx - 58
    else:
        # v2.6: the no-cover zone starts the same 58 px past the
        # ornament centre as the cover-right zone ends before it —
        # mirrored rhythm in both arrangements.
        zone_x0 = (cover_x + cover_w + 28) if cover is not None else orn_cx + 58
        zone_x1 = logo_x - 28
    web_cx = (zone_x0 + zone_x1) // 2
    # v2.6: centre the website line on the strip centre by its real
    # glyph box, so cover, website and logo share one centre line
    # (the v2.5 ascender fraction left the line sitting a touch high).
    _wb = draw.textbbox((0, 0), "kalannestudio.com", font=foot_font)
    web_y = strip_cy - (_wb[1] + _wb[3]) // 2
    draw_tracked(draw, web_cx, web_y, "kalannestudio.com", foot_font,
                 foot_tracking, web_fill)
    if logo is not None:
        logo_y = STRIP_Y0 + (STRIP_H - logo.height) // 2
        # v2.4: the logo is always RGBA — always paste with its mask.
        img.paste(logo, (logo_x, logo_y), logo)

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

# v2.4 samples (2026-12-01, Alexia: Luxury Old Money / "vua mat" pass):
# same 4 quotes as samples 12-15 / 16-19 / 20-23, for direct comparison.
# 24 kalanne v2.4, No You Keep quote, muted-clay Fire spine, roomier strip.
# 25 kalanne v2.4, long Epictetus k158, warm-grey Air spine.
# 26 mindset v2.4, Vietnamese proverb, Fire spine, NO yellow highlight.
# 27 kalanne v2.4, short proverb, Quietly Rich, Earth spine.
SAMPLES_V24 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-24.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-25.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-26.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-27.jpg",
     "kalanne", None, None, "quietly-rich.webp"),
]

# v2.5 samples (2026-12-01, ChatGPT review of v2.4 — muted logo,
# layout refinement, three editorial families):
# same 4 quotes as samples 12-15 / 16-19 / 20-23 / 24-27, for direct
# comparison. Layouts auto-derive: 28 spotlight, 29 spotlight,
# 30 quote (proverb), 31 quote (proverb).
SAMPLES_V25 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-28.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-29.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-30.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-31.jpg",
     "kalanne", None, None, "quietly-rich.webp"),
]

# v2.6 samples (2026-12-01, ChatGPT approval of v2.5 — refinements
# only: quieter watermark, bigger spotlight covers, balanced footer,
# genre accent system):
# same 4 quotes as samples 12-15 / 16-19 / 20-23 / 24-27 / 28-31, for
# direct comparison. Layouts auto-derive: 32 spotlight, 33 spotlight,
# 34 quote (proverb), 35 quote (proverb).
SAMPLES_V26 = [
    ("A clear no today saves a hundred resentful yeses tomorrow.",
     None, "The No You Keep", "sample-32.jpg",
     "kalanne", None, None, "the-no-you-keep.webp"),
    ("Men are disturbed, not by things, but by the principles and notions "
     "which they form concerning things.",
     "Epictetus, Enchiridion 5", "Think Like a Stoic, Live Like One",
     "sample-33.jpg", "kalanne", None, None, "think-like-a-stoic.webp"),
    ("Fire tests gold. Hardship tests strength.",
     "Vietnamese proverb", "The Resilience Equation", "sample-34.jpg",
     "mindset", "Hardship tests strength", "gold",
     "the-resilience-equation.webp"),
    ("Knowing enough is being rich.",
     "Vietnamese proverb", "Quietly Rich", "sample-35.jpg",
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
    parser.add_argument("--v24-samples", action="store_true",
                        help="Generate the v2.4 sample posters 24-27 into posters/")
    parser.add_argument("--v25-samples", action="store_true",
                        help="Generate the v2.5 sample posters 28-31 into posters/")
    parser.add_argument("--v26-samples", action="store_true",
                        help="Generate the v2.6 sample posters 32-35 into posters/")
    parser.add_argument("--layout", default=None,
                        choices=["library", "spotlight", "quote"],
                        help="Editorial family (v2.5); default: auto-derive "
                             "from attribution / cover")
    args = parser.parse_args(argv)

    base = os.path.dirname(os.path.abspath(__file__))
    logo = args.logo or default_logo_path()

    if args.v26_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V26:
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

    if args.v25_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V25:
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

    if args.v24_samples:
        out_dir = os.path.join(base, "posters")
        covers_dir = os.path.join(base, "assets", "covers")
        for quote, attribution, book_title, name, style, hl, ul, cover in SAMPLES_V24:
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
                       band=args.band, strip=args.strip, layout=args.layout)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
