#!/usr/bin/env python3
"""Kalanne / Alexia Le — video slots of the combined daily auto-poster.

    slot 2  MUSIC Short (EN)   --kind music --lang en
    slot 3  Book Reel (Mon/Wed/Fri, scheduled Chicago date)
                               --kind book_reel
    slot 4  MUSIC Short (VI)   --kind music --lang vi

Videos come ONLY from the curated video_bank.json (song Shorts +
Book Reels). The YouTube RSS feed is read only to log unknown IDs
as pending classification — an ID outside the bank is never
posted automatically. There is no book-promo priority and no buy
link in a music post; every post ends with the shared footer
(YouTube channel + Books). A Book Reel's Books line is the
SPECIFIC book page the reel is about (book_id in the bank,
resolved through books_registry.json — title/slug single source
of truth, mapping provenance recorded, never guessed); a reel
without a verified mapping stays enabled=false and out of
rotation, so slot 3 falls back to a book poster until the
mapping is verified. Unmapped music links the verified /books
index, labelled as the Kalanne library. Before posting, the
book page (or /books index) is also checked alive: HTTP 200,
final URL still the right path, page title matches the registry
book; dead/unverifiable skips the candidate, never degrades to
a generic link.

Selection is deterministic (no random):
  * skip disabled (e.g. the lottery song, unmapped Book Reels),
    unconfirmed titles, dead videos, Batch-1 frozen songs until
    after 2026-12-16 (scheduled Chicago date), items delivered
    or abandoned on the scheduled date, and items with a live
    partial delivery (any kind, any date);
  * prefer a never-posted entry added within the last 14 days
    (added_at), newest first;
  * then the entry whose last complete delivery is oldest
    (never posted = oldest), ties by source_order.
Book Reels rotate the same way with a 30-day no-repeat window.

Before posting, the candidate is checked alive via YouTube
oEmbed: author_url must match @leinguyenpei / the channel ID
(a matching author NAME alone is not enough). 404/401 or a
different author_url marks it dead in state and the next
candidate is tried (max 5). Timeout/429/5xx/name-only tries the
next candidate; if none can be verified, exit 3 so the workflow
falls back to a book poster — or exit 4 when partial deliveries
are also unresolved, so the workflow still ends non-zero after
a successful fallback. --dry-run --offline prints the pick +
exact text + hash with no network and no state change.

Delivery, preflight (presence + live credential check), ledger,
scheduled-date, anti-bunching and retry rules are shared with
post.py: identical text to Telegram + Discord, both credentials
required and alive, partial deliveries completed first, max 5
new deliveries per scheduled Chicago day (abandoned included).

Usage:
    python video_post.py --kind music --lang en --slot 2 --dry-run --offline
    python video_post.py --kind music --lang en --slot 2
    python video_post.py --validate-bank
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post import (  # noqa: E402
    BANK_FILE, BOOKS_BY_ID, MAX_NEW_DELIVERIES_PER_DAY, STATE_FILE,
    _default_book_checker, attempt_delivery, book_page_url,
    check_book_page, compose_book_reel_message, compose_music_message,
    create_delivery, delivered_on, delivery_complete, empty_state,
    ensure_state, find_slot_delivery, live_partial_item_ids,
    book_cooldown_tier, dead_hour_deferral, live_preflight,
    load_bank, load_json, make_image_resolver,
    new_deliveries_today, now_chicago, parse_scheduled_for, preflight,
    _normalize_title, _parse_iso_date, print_dry_run, real_senders,
    retry_partials, sanitize_error, gap_wait_seconds,
    MAX_WAIT_SECONDS, record_alert, heartbeat_check,
    repeat_window_days, registry_warnings, _REGISTRY,
    commit_state, day_deadline, save_json,
    abandon_delivery, attempt_existing_delivery,
    download_thumbnail,
    validate_registry, wait_for_gap, JobBudget, job_budget,
    BROWSER_UA,
    refresh_now, print_annotation, enforce_vi_cutoff,
    mark_lost_slot, eligible_slots, load_state, StateError,
    print_annotation as _print_annotation, _has_catalogue_price,
    actual_sends_on,
    _has_cover_label, strip_invisible, _INVISIBLE_RE,
    BookPageChecker, call_with_timeout,
)

ROOT = os.path.dirname(os.path.abspath(__file__))
VIDEO_BANK_FILE = os.path.join(ROOT, "video_bank.json")

CHANNEL_ID = "UCQBro0Y8xi_EWag7aO-5k3w"  # @leinguyenpei
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
OEMBED_URL = ("https://www.youtube.com/oembed?url="
              "https://www.youtube.com/shorts/{vid}&format=json")
EXPECTED_AUTHOR_URL_MARKERS = ("@leinguyenpei", CHANNEL_ID)
BOOK_URL_RE = re.compile(
    r"https://www\.kalannestudio\.com/books/[a-z0-9-]+")

NO_VIDEO = 3
NO_VIDEO_WITH_FAILURES = 4
MAX_CANDIDATE_CHECKS = 5
FREEZE_UNTIL = date(2026, 12, 16)  # Batch-1 freeze, scheduled date
NEW_ENTRY_WINDOW_DAYS = 14
BOOK_REEL_REPEAT_DAYS = 30

# Expected catalogue shape: drift is a WARNING, not a hard fail,
# so adding a new song never stops the whole poster. Structural
# problems below the minimum thresholds still fail.
EXPECTED_SONGS, EXPECTED_EN, EXPECTED_VI, EXPECTED_REELS = 79, 43, 36, 14
EXPECTED_FROZEN = 12
MIN_SONGS, MIN_PER_LANG, MIN_REELS = 50, 20, 5

# Second cuts / excluded clips that must never enter the bank.
FORBIDDEN_IDS = {
    "2Hz8i8SbtCU",  # Sự Thật second Short
    "1SC22JytvYA",  # Mưa Trên Mái Tôn second Short
    "HbxVwqCDXz4",  # lottery Book Reel
}

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


# ------------------------------------------------------------ bank checks

_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")


_BARE_DOMAIN_RE = re.compile(
    r"(?:www\.)?(?:kalannestudio\.com|youtube\.com|youtu\.be|"
    r"t\.me)\b|https?://", re.IGNORECASE)
_PRICE_RE = re.compile(r"\bbuy[-\s]now\b|\border now\b",
                       re.IGNORECASE)


def _title_hook_problems(text: str) -> bool:
    """Catalogue price ($9 / 9.99 USD / 9 dollars), cover
    label (incl. C O V E R and zero-width-hidden forms), or
    buy-now wording. Lesson amounts and the verb 'covers'
    stay allowed (round 8)."""
    return bool(_INVISIBLE_RE.search(text or "")
                or _has_catalogue_price(text or "")
                or _has_cover_label(text or "")
                or _PRICE_RE.search(strip_invisible(text or "")))


def _evidence_path(ref: str) -> str | None:
    """Evidence must live INSIDE the build (deployable): no
    absolute paths, no traversal, only .md/.txt evidence.
    Round 7: containment is judged on the REAL path, so a
    symlink inside the build pointing outside it is rejected
    even though its lexical path looks in-build."""
    if not isinstance(ref, str) or not ref.strip():
        return None
    path = ref.split("#", 1)[0]
    if os.path.isabs(path) or ".." in path.split("/"):
        return None
    if not path.endswith((".md", ".txt")):
        return None
    root_real = os.path.realpath(ROOT)
    full = os.path.realpath(os.path.join(ROOT, path))
    if os.path.commonpath([full, root_real]) != root_real:
        return None
    return full if os.path.isfile(full) else None


def _evidence_exists(ref: str) -> bool:
    return _evidence_path(ref) is not None


def _evidence_content_problems(entry: dict, group: str) -> list[str]:
    """Evidence CONTENT, not just existence: the anchor must
    exist and the cited line/row must name this video/song and
    this book — mutating book_id to the wrong book fails."""
    problems = []
    mapping = entry.get("mapping") or {}
    ref = mapping.get("evidence_ref") or ""
    full = _evidence_path(ref)
    if full is None:
        return [f"{group} {entry.get('id')} evidence_ref {ref!r} "
                f"not an in-build evidence file"]
    with open(full, encoding="utf-8", errors="replace") as fh:
        content = fh.read()
    anchor = ref.split("#", 1)[1] if "#" in ref else ""
    book = BOOKS_BY_ID.get(entry.get("book_id") or "")
    if group == "book_reels":
        if anchor != entry.get("id"):
            problems.append(
                f"book_reel {entry.get('id')} evidence anchor "
                f"{anchor!r} must be the video id")
        row = next((line for line in content.splitlines()
                    if entry.get("id") in line), "")
        if not row:
            problems.append(
                f"book_reel {entry.get('id')} not mentioned in "
                f"evidence file")
        elif book and book["title"] not in row \
                and book["slug"] not in row:
            problems.append(
                f"book_reel {entry.get('id')} evidence row does "
                f"not name book {book['title']!r} — wrong-book "
                f"mapping")
    else:
        if "->" not in anchor:
            problems.append(
                f"song {entry.get('id')} evidence anchor must be "
                f"'<Song> -> <Book>'")
        else:
            song_name, book_name = [s.strip()
                                    for s in anchor.split("->", 1)]
            if song_name != entry.get("title"):
                problems.append(
                    f"song {entry.get('id')} evidence anchor song "
                    f"{song_name!r} != title {entry.get('title')!r}")
            if book and book_name != book["title"]:
                problems.append(
                    f"song {entry.get('id')} evidence anchor book "
                    f"{book_name!r} != registry book "
                    f"{book['title']!r} — wrong-book mapping")
            row = next((line for line in content.splitlines()
                        if line.startswith("|")
                        and song_name in line
                        and book_name in line), "")
            if not row:
                problems.append(
                    f"song {entry.get('id')} mapping row not found "
                    f"in evidence file")
    return problems


def song_registry(bank: dict) -> list[dict]:
    """Song registry view, as strict as the books registry:
    song_id/title/lang/video_id/book_id|null/source/dates."""
    out = []
    for song in bank.get("songs") or []:
        if not isinstance(song, dict):
            continue
        mapping = song.get("mapping") or {}
        out.append({
            "song_id": song.get("id"), "title": song.get("title"),
            "lang": song.get("lang"), "video_id": song.get("id"),
            "book_id": song.get("book_id"),
            "source": mapping.get("source") or song.get("hook_source"),
            "verified_at": mapping.get("verified_at"),
            "added_at": song.get("added_at"),
        })
    return out


def validate_bank(bank: dict, today: date | None = None) -> list[str]:
    """Hard problems; empty means usable. Strict schema (round
    4): corrupted entries return clean problems, never crash —
    types for every field, YouTube ID regex, real booleans,
    integer source_order, ISO dates not in the future,
    normalized-title duplicates, mapping recheck_by not
    overdue, evidence_ref file must exist, and a mapping that
    still needs_context_evidence may not be enabled."""
    today = today or date.today()
    problems: list[str] = []
    if not isinstance(bank, dict):
        return ["bank must be a JSON object"]
    songs, reels = bank.get("songs"), bank.get("book_reels")
    if not isinstance(songs, list) or not isinstance(reels, list):
        return ["bank must contain 'songs' and 'book_reels' lists"]
    songs = [x for x in songs if isinstance(x, dict)] \
        if all(isinstance(x, dict) for x in songs) else songs
    for group, entries in (("songs", bank["songs"]),
                           ("book_reels", bank["book_reels"])):
        for entry in entries:
            if not isinstance(entry, dict):
                problems.append(f"{group} entry is not an object: "
                                f"{entry!r}")
    songs = [x for x in bank["songs"] if isinstance(x, dict)]
    reels = [x for x in bank["book_reels"] if isinstance(x, dict)]
    en = sum(1 for x in songs if x.get("lang") == "en")
    vi = sum(1 for x in songs if x.get("lang") == "vi")
    if len(songs) < MIN_SONGS:
        problems.append(f"songs below minimum {MIN_SONGS}: {len(songs)}")
    if en < MIN_PER_LANG or vi < MIN_PER_LANG:
        problems.append(f"lang counts below minimum {MIN_PER_LANG} "
                        f"each: EN {en} / VI {vi}")
    if len(reels) < MIN_REELS:
        problems.append(f"book_reels below minimum {MIN_REELS}: "
                        f"{len(reels)}")
    seen: dict[str, str] = {}
    seen_titles: dict[str, str] = {}
    seen_orders: dict[str, set] = {"songs": set(), "book_reels": set()}
    for group, entries in (("songs", songs), ("book_reels", reels)):
        for entry in entries:
            vid = entry.get("id")
            if not isinstance(vid, str) or not _VIDEO_ID_RE.fullmatch(vid):
                problems.append(f"{group} entry id not a YouTube "
                                f"video id: {vid!r}")
                continue
            if vid in seen:
                problems.append(f"duplicate id {vid} in {seen[vid]} "
                                f"and {group}")
            seen[vid] = group
            if vid in FORBIDDEN_IDS:
                problems.append(f"forbidden id {vid} present in {group}")
            title = entry.get("title")
            if not isinstance(title, str) or not title.strip():
                problems.append(f"{group} {vid} missing/invalid title")
                title = ""
            if "#" in title:
                problems.append(f"{group} {vid} title contains a "
                                f"hashtag: {title!r}")
            if _BARE_DOMAIN_RE.search(strip_invisible(title)) \
                    or _title_hook_problems(title):
                problems.append(
                    f"{group} {vid} title contains a bare "
                    f"domain/URL/price: {title!r}")
            norm = _normalize_title(title)
            if norm and norm in seen_titles and group == "songs":
                problems.append(f"duplicate normalized song title "
                                f"{title!r}")
            if group == "songs":
                seen_titles[norm] = vid
            if type(entry.get("source_order")) is not int:
                problems.append(f"{group} {vid} source_order must "
                                f"be an integer")
            elif entry["source_order"] in seen_orders[group]:
                problems.append(
                    f"{group} {vid} duplicate source_order "
                    f"{entry['source_order']} in {group}")
            else:
                seen_orders[group].add(entry["source_order"])
            added = entry.get("added_at")
            if added is not None:
                parsed = _parse_iso_date(added)
                if parsed is None or parsed > today:
                    problems.append(f"{group} {vid} added_at not a "
                                    f"past ISO date: {added!r}")
            hook, hook_source = entry.get("hook"), \
                entry.get("hook_source")
            if bool(hook) != bool(hook_source) or \
                    (hook is not None and not isinstance(hook, str)) or \
                    (hook_source is not None
                     and not isinstance(hook_source, str)):
                problems.append(
                    f"{group} {vid} hook/hook_source must be a "
                    f"verified pair (both or neither)")
            if hook and ("#" in hook
                         or _BARE_DOMAIN_RE.search(
                             strip_invisible(hook))
                         or _title_hook_problems(hook)):
                problems.append(f"{group} {vid} hook must be a "
                                f"plain lyric line (no domain/URL/"
                                f"price/hashtag)")
            # Round 10: a hook that merely repeats the title is
            # dropped at compose time, leaving a silently bare
            # caption. The bank must carry the next verbatim
            # chorus line instead (or no hook + hook_decision).
            if hook and entry.get("title") and \
                    _normalize_title(hook) == \
                    _normalize_title(str(entry["title"])):
                problems.append(
                    f"{group} {vid} hook repeats the title; "
                    f"use the next verbatim chorus line or "
                    f"record a hook_decision")
            if hook:
                # Hook must exist verbatim in its lyric source,
                # with reviewer + review date recorded.
                full = _evidence_path(str(hook_source or ""))
                if full is None:
                    problems.append(
                        f"{group} {vid} hook_source {hook_source!r} "
                        f"not an in-build evidence file")
                else:
                    with open(full, encoding="utf-8",
                              errors="replace") as fh:
                        if hook not in fh.read():
                            problems.append(
                                f"{group} {vid} hook not found "
                                f"verbatim in {hook_source}")
                reviewed = _parse_iso_date(
                    entry.get("hook_reviewed_at"))
                if not entry.get("hook_reviewed_by") \
                        or reviewed is None or reviewed > today:
                    problems.append(
                        f"{group} {vid} hook provenance incomplete "
                        f"(hook_reviewed_by/hook_reviewed_at)")
    for song in songs:
        if song.get("enabled") is True and not song.get("hook") \
                and not (isinstance(song.get("hook_decision"), str)
                         and song["hook_decision"].strip()):
            problems.append(
                f"song {song.get('id')} enabled without hook and "
                f"without a recorded hook_decision (bare caption "
                f"must be a decision, not an omission)")
        if song.get("lang") not in ("en", "vi"):
            problems.append(f"song {song.get('id')} missing/invalid lang")
        for field in ("batch1_freeze", "title_unconfirmed", "enabled"):
            if type(song.get(field)) is not bool:
                problems.append(f"song {song.get('id')} {field} "
                                f"must be a boolean")
        confirmed = song.get("title_confirmed_at")
        confirmed_date = _parse_iso_date(confirmed)
        if confirmed is not None and (confirmed_date is None
                                      or confirmed_date > today):
            problems.append(f"song {song.get('id')} "
                            f"title_confirmed_at not a past ISO date")
        required = song.get("title_confirmation_required")
        if required is not None and type(required) is not bool:
            problems.append(f"song {song.get('id')} "
                            f"title_confirmation_required must "
                            f"be a boolean")
        # Historical holdout (round 6): a song once marked
        # title_confirmation_required may clear
        # title_unconfirmed only with a valid confirmed date.
        if required is True and song.get("title_unconfirmed") \
                is False and (confirmed_date is None
                              or confirmed_date > today):
            problems.append(f"song {song.get('id')} cleared "
                            f"title_unconfirmed without a valid "
                            f"title_confirmed_at "
                            f"(title_confirmation_required)")
    for group, entries in (("songs", songs), ("book_reels", reels)):
        for entry in entries:
            vid = entry.get("id")
            if type(entry.get("enabled")) is not bool:
                problems.append(
                    f"{group} {vid} enabled must be an explicit "
                    f"boolean, got {entry.get('enabled')!r}")
            elif entry["enabled"] is False \
                    and not entry.get("hold_reason"):
                problems.append(
                    f"{group} {vid} disabled without hold_reason")
            book_id, mapping = entry.get("book_id"), entry.get("mapping")
            if book_id is None:
                if mapping is not None:
                    problems.append(f"{group} {vid} mapping without book_id")
                if entry.get("book_title") or entry.get("book_url"):
                    problems.append(
                        f"{group} {vid} stored book_title/book_url "
                        f"without book_id (registry is canonical)")
                continue
            book = BOOKS_BY_ID.get(book_id) \
                if isinstance(book_id, str) else None
            if book is None:
                problems.append(f"{group} {vid} book_id {book_id!r} "
                                f"not in books_registry.json")
                continue
            if entry.get("book_title") not in (None, book["title"]):
                problems.append(
                    f"{group} {vid} stored book_title disagrees "
                    f"with registry title {book['title']!r}")
            if entry.get("book_url") not in (None, book_page_url(book)):
                problems.append(
                    f"{group} {vid} stored book_url disagrees with "
                    f"registry page {book_page_url(book)!r} — a "
                    f"specific link to the wrong book must fail")
            if not isinstance(mapping, dict) \
                    or mapping.get("status") != "verified" \
                    or not isinstance(mapping.get("source"), str) \
                    or not mapping["source"].strip() \
                    or not isinstance(mapping.get("verified_by"), str) \
                    or not mapping["verified_by"].strip() \
                    or _parse_iso_date(mapping.get("verified_at")) is None \
                    or not isinstance(mapping.get("evidence_ref"), str):
                problems.append(
                    f"{group} {vid} mapping provenance incomplete "
                    f"(status/source/verified_by/verified_at/"
                    f"evidence_ref, typed)")
                continue
            if _parse_iso_date(mapping["verified_at"]) > today:
                problems.append(f"{group} {vid} mapping verified_at "
                                f"in the future")
            recheck = _parse_iso_date(mapping.get("recheck_by"))
            if recheck is None:
                problems.append(f"{group} {vid} mapping missing/"
                                f"invalid recheck_by")
            elif recheck < today:
                problems.append(
                    f"{group} {vid} mapping recheck_by {recheck} "
                    f"overdue; re-verify before posting")
            problems.extend(_evidence_content_problems(entry, group))
            if mapping.get("needs_context_evidence") \
                    and entry.get("enabled") is True:
                problems.append(
                    f"{group} {vid} enabled while mapping "
                    f"needs_context_evidence; disable until "
                    f"context evidence is recorded")
            if entry.get("enabled") is True \
                    and book["status"] != "active":
                problems.append(
                    f"{group} {vid} enabled but book {book_id} is "
                    f"held ({book.get('hold_reason')})")
    for reel in reels:
        if reel.get("enabled") is True and not reel.get("book_id"):
            problems.append(
                f"book_reel {reel.get('id')} enabled but no verified "
                f"book_id mapping; it must stay disabled")
    lottery = [x for x in songs
               if x.get("title") == "When You Win the Lottery"]
    if not lottery or lottery[0].get("enabled") is not False \
            or lottery[0].get("hold_reason") != "lottery_theme":
        problems.append("When You Win the Lottery must be enabled=false "
                        "with hold_reason=lottery_theme")
    return problems


def validate_bank_warnings(bank: dict,
                           today: date | None = None) -> list[str]:
    """Non-fatal drift; defensive — corrupted shapes warn,
    never crash. Recheck due within 7 days is a yellow
    warning here (overdue stays a hard problem)."""
    today = today or date.today()
    warnings: list[str] = []
    if not isinstance(bank, dict):
        return ["bank is not an object"]
    songs = [s for s in (bank.get("songs") or [])
             if isinstance(s, dict)] \
        if isinstance(bank.get("songs"), list) else []
    reels = [r for r in (bank.get("book_reels") or [])
             if isinstance(r, dict)] \
        if isinstance(bank.get("book_reels"), list) else []
    en = sum(1 for s in songs if s.get("lang") == "en")
    vi = sum(1 for s in songs if s.get("lang") == "vi")
    if len(songs) != EXPECTED_SONGS or en != EXPECTED_EN \
            or vi != EXPECTED_VI:
        warnings.append(
            f"song counts EN {en} / VI {vi} / total {len(songs)} "
            f"differ from expected EN {EXPECTED_EN} / "
            f"VI {EXPECTED_VI} / total {EXPECTED_SONGS} "
            f"(new songs added?)")
    if len(reels) != EXPECTED_REELS:
        warnings.append(f"book_reels {len(reels)} differs from "
                        f"expected {EXPECTED_REELS}")
    frozen = sum(1 for s in songs if s.get("batch1_freeze"))
    if frozen != EXPECTED_FROZEN:
        warnings.append(f"batch1_freeze marks {frozen} songs, "
                        f"expected {EXPECTED_FROZEN}")
    needs_ctx = [str(r.get("id")) for r in reels
                 if isinstance(r.get("mapping"), dict)
                 and r["mapping"].get("needs_context_evidence")]
    if needs_ctx:
        warnings.append(
            f"{len(needs_ctx)} book_reel(s) disabled pending "
            f"context evidence: {', '.join(needs_ctx)}")
    unmapped = [str(r.get("id")) for r in reels
                if r.get("enabled") is False and not r.get("book_id")]
    if unmapped:
        warnings.append(
            f"{len(unmapped)} book_reel(s) disabled without a "
            f"verified book_id mapping (see hold_reason): "
            f"{', '.join(unmapped)}")
    for entry in songs + reels:
        mapping = entry.get("mapping")
        if not isinstance(mapping, dict):
            continue
        recheck = _parse_iso_date(mapping.get("recheck_by"))
        if recheck and today <= recheck <= today + timedelta(days=7):
            warnings.append(
                f"{entry.get('id')} mapping recheck_by {recheck} "
                f"due within 7 days — re-verify before it "
                f"switches off")
    warnings.extend(registry_warnings(_REGISTRY, today))
    return warnings


def load_video_bank(path: str) -> dict:
    bank = load_json(path, None)
    if bank is None:
        raise SystemExit(f"video bank not found: {path}")
    problems = validate_bank(bank)
    if problems:
        raise SystemExit("video bank invalid:\n- " + "\n- ".join(problems))
    for warning in validate_bank_warnings(bank):
        print_annotation("warning", "video bank", warning)
        print(f"video bank warning: {warning}", file=sys.stderr)
    return bank


# -------------------------------------------------------------- selection

def dead_ids(state: dict) -> set[str]:
    return {d["id"] for d in state.get("dead_videos", [])}


def last_complete_dates(state: dict) -> dict[str, date]:
    """Video id -> scheduled date of last delivery completed on
    BOTH places. Legacy videos_posted counts only when both
    destinations recorded."""
    out: dict[str, date] = {}
    for entry in state.get("videos_posted", []):
        dests = set(entry.get("destinations", []))
        if not {"telegram", "discord"} <= dests:
            continue
        try:
            d = date.fromisoformat(entry["date"])
        except (KeyError, ValueError):
            continue
        if entry["id"] not in out or d > out[entry["id"]]:
            out[entry["id"]] = d
    for delivery in state.get("deliveries", []):
        if delivery.get("kind") not in ("music", "book_reel"):
            continue
        if not delivery_complete(delivery):
            continue
        try:
            d = date.fromisoformat(delivery["date"])
        except (KeyError, ValueError):
            continue
        vid = delivery["item_id"]
        if vid not in out or d > out[vid]:
            out[vid] = d
    return out


def _added_date(entry: dict) -> date | None:
    raw = entry.get("added_at")
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _rotation_key(entry: dict, last_complete: dict, today: date):
    """(tier, ...) — new never-posted entries first (newest added),
    then oldest last-complete delivery; ties by source_order."""
    added = _added_date(entry)
    never_posted = entry["id"] not in last_complete
    if (added is not None and never_posted
            and 0 <= (today - added).days <= NEW_ENTRY_WINDOW_DAYS):
        return (0, -added.toordinal(), entry.get("source_order", 9999))
    last = last_complete.get(entry["id"], date.min)
    return (1, last.toordinal(), entry.get("source_order", 9999))


def _blocked_ids(state: dict, today: date) -> set[str]:
    return delivered_on(state, today) | live_partial_item_ids(state)


def music_candidates(bank: dict, state: dict, lang: str,
                     today: date) -> list[dict]:
    dead = dead_ids(state)
    blocked = _blocked_ids(state, today)
    eligible = []
    for song in bank["songs"]:
        if song["lang"] != lang:
            continue
        if song.get("enabled") is not True:
            continue
        if song.get("title_unconfirmed"):
            continue
        if song.get("batch1_freeze") and today <= FREEZE_UNTIL:
            continue
        if song["id"] in dead or song["id"] in blocked:
            continue
        eligible.append(song)
    last_complete = last_complete_dates(state)
    eligible.sort(key=lambda s: _rotation_key(s, last_complete, today))
    slot = 3 if lang == "en" else 1
    tiered = [(book_cooldown_tier(state, s.get("book_id"), today,
                                  slot), s) for s in eligible]
    tiered = [pair for pair in tiered if pair[0] < 2]
    tiered.sort(key=lambda pair: pair[0])
    return [s for _t, s in tiered]


def book_reel_candidates(bank: dict, state: dict,
                         today: date) -> list[dict]:
    dead = dead_ids(state)
    blocked = _blocked_ids(state, today)
    last_complete = last_complete_dates(state)
    usable = [r for r in bank["book_reels"]
              if r.get("enabled") is True
              and (BOOKS_BY_ID.get(r.get("book_id") or "", {})
                   .get("status") == "active")
              and r["id"] not in dead
              and r["id"] not in blocked]
    # Dynamic repeat window from the enabled Reel pool (9
    # enabled, 3 Reel slots/week -> 14 days, not a fixed 30
    # the pool cannot sustain).
    window = repeat_window_days(len(usable), posts_per_week=3)
    cutoff = today - timedelta(days=window)
    eligible = [r for r in usable
                if last_complete.get(r["id"], date.min) <= cutoff]
    if not eligible:  # all inside the window: oldest first
        eligible = usable
    eligible.sort(key=lambda r: _rotation_key(r, last_complete, today))
    tiered = [(book_cooldown_tier(state, r.get("book_id"), today, 4),
               r) for r in eligible]
    tiered = [pair for pair in tiered if pair[0] < 2]
    tiered.sort(key=lambda pair: pair[0])
    return [r for _t, r in tiered]


# ---------------------------------------------------------------- oEmbed

def real_oembed_fetch(video_id: str, timeout: float = 15) -> tuple[int, dict | None]:
    url = OEMBED_URL.format(vid=urllib.parse.quote(video_id))
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, None
    # Timeout / DNS / connection errors propagate as exceptions and
    # are treated as "unverifiable" by check_alive.


def _author_url_ok(author_url: str) -> bool:
    """Strict parse: https, exact YouTube hostname, path exactly
    /@leinguyenpei or /channel/<CHANNEL_ID>. Substring/spoof
    hosts (youtube.com.evil.example, evil-youtube.com) fail."""
    try:
        parsed = urllib.parse.urlsplit(author_url or "")
    except ValueError:
        return False
    if parsed.scheme != "https" or parsed.username \
            or parsed.password or parsed.fragment:
        return False
    try:
        if parsed.port is not None:
            return False
    except ValueError:
        return False
    if (parsed.hostname or "").lower() not in (
            "www.youtube.com", "youtube.com"):
        return False
    return parsed.path.rstrip("/") in (
        "/@leinguyenpei", f"/channel/{CHANNEL_ID}")


def _title_matches(expected: str | None, actual: str | None) -> bool:
    """Bank title vs real oEmbed title. Real Shorts are titled
    '<Song> | Alexia Le #Shorts' (verified 2026-12-13 on EN
    sdaWGABHBMU and VI Frx9fPh5xNw; author_name is just 'Alexia',
    author_url is @leinguyenpei). Accept the exact title, or the
    bank title as the first '|' segment. A different first segment
    still fails, and author_url strictness is unchanged, so a
    stranger's video gains nothing from this."""
    if not expected:
        return True
    clean = lambda t: _normalize_title(
        re.sub(r"#\w+", " ", t or ""))
    if clean(expected) == clean(actual):
        return True
    first_segment = (actual or "").split("|", 1)[0]
    return "|" in (actual or "") and \
        clean(expected) == clean(first_segment)


def check_alive(video_id: str, fetcher=real_oembed_fetch,
                expected_title: str | None = None) -> str:
    return check_alive_detailed(video_id, fetcher,
                                expected_title)[0]


def check_alive_detailed(video_id: str, fetcher=real_oembed_fetch,
                         expected_title: str | None = None,
                         budget=None):
    """(verdict, oembed_payload|None, reason) — payload carries
    the thumbnail_url used for the Discord/Telegram visual.
    Reason is ALWAYS recorded (slot-3 fix, Dec 2026): oembed_<status>,
    oembed_<exception>, title_mismatch:"<actual>", author_mismatch,
    author_missing, budget_exhausted, ok."""
    """'alive' | 'dead' | 'unverifiable'. Alive requires the
    author_url to parse strictly to @leinguyenpei / the channel
    ID AND the oEmbed title to match the bank title (normalized,
    trailing hashtags ignored) — a renamed/replaced video is
    unverifiable and never posts."""
    timeout = budget.timeout_for(15) if budget else 15
    if timeout <= 0:
        return "unverifiable", None, "budget_exhausted"
    try:
        status, payload = call_with_timeout(
            fetcher, (video_id,), timeout)
    except Exception as exc:
        return ("unverifiable", None,
                f"oembed_{type(exc).__name__.lower()}")
    if status in (404, 401):
        return "dead", None, f"oembed_{status}"
    if status != 200 or not payload:
        return "unverifiable", None, f"oembed_{status}"
    author_url = payload.get("author_url", "") or ""
    if _author_url_ok(author_url):
        if not _title_matches(expected_title, payload.get("title")):
            actual = str(payload.get("title") or "")[:60]
            return ("unverifiable", None,
                    f'title_mismatch:"{actual}"')
        return "alive", payload, "ok"
    if author_url:
        return "dead", None, "author_mismatch"
    return "unverifiable", None, "author_missing"


COOLDOWN_STRIKES = 3
COOLDOWN_DAYS = 7


def _cooled_down(state: dict, video_id: str, today: date) -> bool:
    entry = (state.get("candidate_cooldown") or {}).get(video_id)
    if not isinstance(entry, dict) or not entry.get("until"):
        return False
    try:
        return date.fromisoformat(str(entry["until"])) >= today
    except ValueError:
        return False


def _record_strike(state: dict, video_id: str, reason: str,
                   today: date) -> None:
    """One strike per candidate per day (30-min retries must not
    inflate). At COOLDOWN_STRIKES the candidate leaves the head
    of rotation for COOLDOWN_DAYS — cooled down, never dead."""
    cooldown = state.setdefault("candidate_cooldown", {})
    entry = cooldown.setdefault(
        video_id, {"strikes": 0, "until": None})
    if entry.get("last_strike_date") == today.isoformat():
        entry["last_reason"] = reason
        return
    entry["strikes"] = int(entry.get("strikes") or 0) + 1
    entry["last_strike_date"] = today.isoformat()
    entry["last_reason"] = reason
    if entry["strikes"] >= COOLDOWN_STRIKES:
        entry["until"] = (today + timedelta(
            days=COOLDOWN_DAYS)).isoformat()
        print(f"video {video_id} cooled down until "
              f"{entry['until']} after {entry['strikes']} "
              f"unverifiable days ({reason})")


def pick_verified(candidates: list[dict], state: dict, now: datetime,
                  fetcher=real_oembed_fetch, book_checker=None,
                  kind: str = "music") -> dict | None:
    entry, _unknown, _reasons = pick_verified_detailed(
        candidates, state, now, fetcher, book_checker, kind)
    return entry


def pick_verified_detailed(candidates: list[dict], state: dict,
                           now: datetime,
                           fetcher=real_oembed_fetch,
                           book_checker=None,
                           kind: str = "music", budget=None):
    """(entry|None, unknown_count, reasons). UNKNOWN (403/429/
    5xx/timeout/title mismatch) is never DEAD. Round 1 keeps
    the slot with backoff + alert; after 2 UNKNOWN rounds in a
    day (before any send) the caller poster-falls-back so the
    slot is saved (slot-3 fix, Dec 2026). Per-candidate reasons
    are returned for the alert and kept in
    state['last_candidate_checks']."""
    """First candidate passing BOTH checks: video alive on the
    right channel (oEmbed) and its book page alive + really that
    book (registry title match; /books index for an unmapped
    song). Dead videos are recorded in state; a dead/unverifiable
    book page skips the candidate — the link is never degraded
    to a generic one. At most MAX_CANDIDATE_CHECKS candidates.
    None -> caller exits 3/4 (poster fallback / failure)."""
    unknown = 0
    reasons: list[str] = []
    checks: list[dict] = []
    today = now.date()
    checked = 0
    for entry in candidates:
        if checked >= MAX_CANDIDATE_CHECKS:
            break
        if _cooled_down(state, entry["id"], today):
            continue  # cooled down: skip, not a check
        checked += 1
        verdict, payload, reason = check_alive_detailed(
            entry["id"], fetcher, entry.get("title"),
            budget=budget)
        if verdict == "dead":
            checks.append({"id": entry["id"],
                           "title": entry.get("title"),
                           "verdict": verdict, "reason": reason})
            if entry["id"] not in dead_ids(state):
                state.setdefault("dead_videos", []).append({
                    "id": entry["id"], "title": entry.get("title"),
                    "at": now.isoformat(timespec="seconds"),
                    "reason": reason,
                })
            print(f"video {entry['id']} is dead/wrong author "
                  f"({reason}); recorded, trying next candidate")
            continue
        if verdict != "alive":
            unknown += 1
            reasons.append(f"{entry.get('title') or entry['id']}"
                           f"={reason}")
            checks.append({"id": entry["id"],
                           "title": entry.get("title"),
                           "verdict": verdict, "reason": reason})
            _record_strike(state, entry["id"], reason, today)
            print(f"video {entry['id']} could not be verified "
                  f"({reason}); trying next candidate")
            continue
        if book_checker is not None:
            book_id = entry.get("book_id")
            page = check_book_page(book_id, book_checker)
            if page != "alive":
                reason = (f"book_page_{page}:"
                          f"{book_id or 'library'}")
                if page == "unverifiable":
                    unknown += 1
                    reasons.append(
                        f"{entry.get('title') or entry['id']}"
                        f"={reason}")
                checks.append({"id": entry["id"],
                               "title": entry.get("title"),
                               "verdict": page, "reason": reason})
                _record_strike(state, entry["id"], reason, today)
                print(f"book page for {entry['id']} "
                      f"({book_id or 'library /books'}) is {page} "
                      f"({reason}); skipping candidate, not "
                      f"degrading the link")
                continue
        # Verified alive: clear any strike history.
        (state.get("candidate_cooldown") or {}).pop(
            entry["id"], None)
        checks.append({"id": entry["id"],
                       "title": entry.get("title"),
                       "verdict": "alive", "reason": "ok"})
        state["last_candidate_checks"] = {
            "at": now.isoformat(timespec="seconds"),
            "kind": kind, "checks": checks}
        entry = dict(entry)
        entry["thumbnail_url"] = (payload or {}).get(
            "thumbnail_url")
        return entry, unknown, reasons
    state["last_candidate_checks"] = {
        "at": now.isoformat(timespec="seconds"),
        "kind": kind, "checks": checks}
    return None, unknown, reasons


# -------------------------------------------------------------------- RSS

def parse_feed(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    videos = []
    for entry in root.findall("atom:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS)
        title = entry.findtext("atom:title", default="", namespaces=NS)
        if vid:
            videos.append({"id": vid, "title": title.strip()})
    return videos


def real_rss_fetch(timeout: float = 30) -> str:
    req = urllib.request.Request(FEED_URL,
                                 headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def log_unknown_rss_ids(bank: dict, state: dict, now: datetime,
                        rss_fetcher=real_rss_fetch,
                        budget=None) -> list[str]:
    """Log feed IDs that are not in the bank as pending classification.
    They are NEVER posted automatically. RSS failure is not fatal."""
    known = {s["id"] for s in bank["songs"]} | \
            {r["id"] for r in bank["book_reels"]}
    timeout = budget.timeout_for(30) if budget else 30
    if timeout <= 0:
        return []
    try:
        feed = parse_feed(call_with_timeout(
            rss_fetcher, (), timeout))
    except Exception as exc:
        print(f"RSS check skipped ({sanitize_error(exc)}); "
              f"continuing from the bank")
        return []
    pending = state.setdefault("pending_classification", [])
    pending_ids = {p["id"] for p in pending}
    unknown = []
    for video in feed:
        if video["id"] in known:
            continue
        unknown.append(video["id"])
        if video["id"] not in pending_ids:
            pending.append({
                "id": video["id"], "title": video["title"],
                "first_seen": now.isoformat(timespec="seconds"),
            })
            print(f"RSS unknown id {video['id']} "
                  f"({video['title']!r}) — pending classification, "
                  f"not posted")
    return unknown


# ------------------------------------------------------------------- main

def local_media_for(video_id: str, kind: str) -> str | None:
    candidates = ([f"assets/reels/{video_id}.mp4",
                   f"assets/thumbnails/{video_id}.jpg"]
                  if kind == "book_reel" else
                  [f"assets/thumbnails/{video_id}.jpg",
                   f"assets/thumbnails/{video_id}.png"])
    for rel in candidates:
        path = os.path.join(ROOT, rel)
        if os.path.exists(path):
            return path
    return None


def make_video_image_resolver(book_resolver=None,
                              thumbnail_fetcher=None, root=ROOT,
                              budget=None):
    """Retry/existing visual: poster for book, local media or
    freshly downloaded oEmbed thumbnail for music/Reel."""
    def resolve(delivery: dict) -> str | None:
        if delivery.get("kind") == "book":
            return book_resolver(delivery) if book_resolver else None
        media = local_media_for(delivery["item_id"],
                                delivery.get("kind") or "music")
        if media:
            return media
        attached = delivery.get("attachment")
        if attached and os.path.exists(str(attached)):
            return str(attached)
        return download_thumbnail(
            delivery["item_id"], delivery.get("thumbnail_url"),
            root=root, fetcher=thumbnail_fetcher, budget=budget)
    return resolve


SLOT_FOR = {("music", "vi"): 1, ("music", "en"): 3,
            ("book_reel", "en"): 4, ("book_reel", "vi"): 4}
UNKNOWN_RETRY = 5  # PASS/DEAD/UNKNOWN: unknown checks, slot kept


def main(argv: list[str] | None = None, senders: dict | None = None,
         environ: dict | None = None, now: datetime | None = None,
         oembed_fetcher=None, rss_fetcher=None,
         credential_checker=None, sleeper=time.sleep,
         book_checker=None, thumbnail_fetcher=None,
         now_provider=None, budget: JobBudget | None = None,
         budget_seconds: float | None = None,
         clock=time.monotonic) -> int:
    parser = argparse.ArgumentParser(description="Kalanne video slot")
    parser.add_argument("--kind", choices=["music", "book_reel"],
                        default="music")
    parser.add_argument("--lang", choices=["en", "vi"], default="en")
    parser.add_argument("--slot", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--offline", action="store_true",
                        help="Skip oEmbed/RSS (dry-run only)")
    parser.add_argument("--validate-bank", action="store_true")
    parser.add_argument("--bank", default=VIDEO_BANK_FILE)
    parser.add_argument("--content-bank", default=BANK_FILE,
                        help="Book content bank (poster retry rendering)")
    parser.add_argument("--state", default=STATE_FILE)
    parser.add_argument("--feed-file", default=None,
                        help="Read RSS from a local file (testing)")
    parser.add_argument("--scheduled-for", default=None,
                        help="Cron instant ISO (workflow); its Chicago "
                             "date drives date/cap/dedupe/freeze")
    parser.add_argument("--now", default=None,
                        help="ISO timestamp override (testing)")
    parser.add_argument("--test-post", action="store_true",
                        help="Manual test post: test=true, never "
                             "occupies a scheduled slot/cap")
    parser.add_argument("--lost-slot-recovered",
                        action="store_true")
    parser.add_argument("--no-retry-partials", action="store_true",
                        help="Reconciler already drove partials")
    args = parser.parse_args(argv)

    bank = load_video_bank(args.bank)
    if args.validate_bank:
        print(f"video_bank OK: {len(bank['songs'])} songs "
              f"({sum(1 for s in bank['songs'] if s['lang'] == 'en')} EN, "
              f"{sum(1 for s in bank['songs'] if s['lang'] == 'vi')} VI), "
              f"{len(bank['book_reels'])} book reels "
              f"({sum(1 for r in bank['book_reels'] if r.get('enabled') is True)} enabled)")
        for warning in validate_bank_warnings(bank):
            print_annotation("warning", "video bank", warning)
            print(f"warning: {warning}")
        return 0

    expected_slot = SLOT_FOR[(args.kind, args.lang)]
    if args.slot != expected_slot:
        print(f"ERROR: --kind {args.kind} --lang {args.lang} belongs "
              f"to slot {expected_slot}, not slot {args.slot}; "
              f"refusing a mismatched manual override.",
              file=sys.stderr)
        return 2

    environ = os.environ if environ is None else environ
    budget = job_budget(budget, budget_seconds, environ,
                        clock=clock)
    if args.now:
        now = datetime.fromisoformat(args.now)
        now_provider = None
    if now is None and now_provider is None:
        from post import CHICAGO as _CHICAGO
        now_provider = lambda: datetime.now(_CHICAGO)  # noqa: E731
    now = refresh_now(now_chicago(now), now_provider)
    scheduled_for, today, delay_minutes = parse_scheduled_for(
        args.scheduled_for, now)
    try:
        state = ensure_state(load_state(args.state),
                             today=today, now=now,
                             activate=not args.dry_run
                             and not args.test_post)
    except StateError as exc:
        _print_annotation("error", "auto-poster state", str(exc))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    def candidates() -> list[dict]:
        if args.kind == "music":
            return music_candidates(bank, state, args.lang, today)
        return book_reel_candidates(bank, state, today)

    def compose(entry: dict) -> str:
        if args.kind == "music":
            return compose_music_message(
                entry["title"], entry["id"], args.lang,
                entry.get("book_id"), hook=entry.get("hook"),
                slot=args.slot, day=today)
        return compose_book_reel_message(
            entry["title"], entry["id"], entry["book_id"],
            hook=entry.get("hook"))

    if args.dry_run:
        picks = candidates()
        if not picks:
            print("No candidate available.", file=sys.stderr)
            return NO_VIDEO
        entry = picks[0]
        print(f"candidate: {entry['id']} {entry['title']!r} "
              f"(offline={args.offline}, no oEmbed/RSS in dry-run)")
        print_dry_run(args.kind, args.slot, entry["id"], compose(entry))
        return 0

    if args.offline:
        print("ERROR: --offline is only allowed with --dry-run; "
              "real posts must pass the oEmbed alive check.",
              file=sys.stderr)
        return 2

    senders_injected = senders is not None
    config, error = preflight(environ)
    if error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    if credential_checker is not None:
        error = credential_checker(config)
    elif not senders_injected:
        error = live_preflight(config, budget=budget)
    else:
        error = None  # injected fake senders: tests mock the check
    if error:
        print(f"ERROR: {sanitize_error(error)}", file=sys.stderr)
        return 2
    if not senders_injected:
        senders = real_senders(config, budget=budget)
    if oembed_fetcher is None:
        oembed_fetcher = real_oembed_fetch
    if rss_fetcher is None:
        if args.feed_file:
            def rss_fetcher(path=args.feed_file):
                with open(path, encoding="utf-8") as fh:
                    return fh.read()
        else:
            rss_fetcher = real_rss_fetch

    commit_failed = []

    def persist():
        moment = refresh_now(now, now_provider)
        state["last_run"] = moment.isoformat(timespec="seconds")
        save_json(args.state, state)
        if not commit_state(args.state, environ, budget=budget):
            commit_failed.append(True)

    # Book-poster partials from earlier slots are completed here too.
    try:
        book_items = load_bank(args.content_bank)
    except SystemExit:
        book_items = []
    resolver = make_video_image_resolver(
        make_image_resolver(
            book_items, os.path.join(ROOT, "posters", "generated")),
        thumbnail_fetcher=thumbnail_fetcher, budget=budget)
    failures = 0
    existing = find_slot_delivery(state, today, args.slot)
    if not args.no_retry_partials:
        now = refresh_now(now, now_provider)
        retry = retry_partials(
            state, senders, now, image_resolver=resolver,
            on_update=persist, sleeper=sleeper,
            exclude_key=existing["key"] if existing else None,
            budget=budget, now_provider=now_provider)
        now = refresh_now(now, now_provider)
        if retry["abandoned"] or retry["still_partial"]:
            failures += 1

    existing = find_slot_delivery(state, today, args.slot)
    if existing is not None and not args.test_post:
        outcome = attempt_existing_delivery(
            state, existing, senders,
            (lambda: resolver(existing))
            if existing.get("status") != "abandoned" else None,
            refresh_now(now, now_provider),
            on_update=persist, sleeper=sleeper,
            now_provider=now_provider, budget=budget)
        persist()
        if outcome == "complete":
            return 1 if failures or commit_failed else 0
        if outcome in ("waiting", "deferred"):
            print(f"Slot {args.slot} for {today} deferred/waiting "
                  f"until {existing.get('resume_at')} "
                  f"({existing.get('defer_reason')}).")
            return 1 if failures or commit_failed else 0
        return 1

    now = refresh_now(now, now_provider)
    if not args.test_post and args.slot == 1 \
            and enforce_vi_cutoff(state, today, now):
        persist()
        return 1
    if not args.test_post and now >= day_deadline(today):
        if args.slot in eligible_slots(state, today):
            mark_lost_slot(state, today, args.slot, now,
                           "not started before 23:00 Chicago")
            persist()
        return 1
    if not args.test_post and \
            new_deliveries_today(state, today) >= MAX_NEW_DELIVERIES_PER_DAY:
        print(f"Daily cap reached ({MAX_NEW_DELIVERIES_PER_DAY} new "
              f"deliveries on {today}); not posting slot {args.slot}.")
        return 1 if failures else 0
    # Actual-day cap (round 9): manual/non-test runs too, BEFORE
    # any new delivery is created. Test posts are exempt.
    if not args.test_post and actual_sends_on(
            state, now.date()) >= MAX_NEW_DELIVERIES_PER_DAY:
        print(f"Actual-day cap reached "
              f"({MAX_NEW_DELIVERIES_PER_DAY} real sends on "
              f"{now.date()}); not creating slot {args.slot}.")
        return 1 if failures else 0

    # RSS is informational only: unknown IDs are logged, never posted.
    log_unknown_rss_ids(bank, state, now, rss_fetcher, budget=budget)
    now = refresh_now(now, now_provider)
    persist()

    if book_checker is None:
        # Real run: live book-page check. Injected fake senders
        # skip network. Flag captured BEFORE real senders were
        # assigned (round-4 bypass bug).
        if senders_injected:
            book_checker = lambda book_id: "alive"  # noqa: E731
        else:
            book_checker = _default_book_checker
            if isinstance(book_checker, BookPageChecker):
                book_checker.budget = budget
    entry, unknown, unknown_reasons = pick_verified_detailed(
        candidates(), state, now, oembed_fetcher,
        book_checker=book_checker, kind=args.kind, budget=budget)
    now = refresh_now(now, now_provider)
    persist()  # dead_videos records survive even on fallback
    if not args.test_post and args.slot == 1 \
            and enforce_vi_cutoff(state, today, now):
        persist()
        return 1
    if entry is None and unknown and not args.test_post:
        # UNKNOWN before any send. Round 1: keep the slot,
        # backoff 30 min, alert with per-candidate reasons.
        # Round 2 same day: poster fallback saves the slot
        # instead of losing it (Dec 23-26 slot-3 losses);
        # music/Reel retries fresh tomorrow. Fallback only
        # ever happens BEFORE a send attempt — an ambiguous
        # send is possibly_sent and never falls back.
        rounds_key = f"{today.isoformat()}:slot{args.slot}"
        rounds = int((state.get("unknown_rounds") or {}).get(
            rounds_key) or 0) + 1
        state.setdefault("unknown_rounds", {})[rounds_key] = rounds
        reasons_text = "; ".join(unknown_reasons)[:180]
        if rounds >= 2:
            record_alert(
                state, now, "unknown_fallback",
                f"slot {args.slot} {args.kind}/{args.lang}: "
                f"UNKNOWN round {rounds}/2 before any send "
                f"[{reasons_text}]; poster fallback saves slot")
            persist()
            return (NO_VIDEO_WITH_FAILURES if failures
                    else NO_VIDEO)
        resume = now + timedelta(minutes=30)
        state.setdefault("slot_backoff", {})[rounds_key] = \
            resume.isoformat(timespec="seconds")
        record_alert(state, now, "unknown_check",
                     f"slot {args.slot} {args.kind}/{args.lang}: "
                     f"UNKNOWN round {rounds}/2 "
                     f"[{reasons_text}]; retry after "
                     f"{resume.isoformat(timespec='seconds')}")
        persist()
        return UNKNOWN_RETRY
    if entry is None:
        print("No verified video candidate; falling back to poster.")
        # Exit 4 (not 3) when partials are unresolved, so the
        # workflow ends non-zero even if the fallback succeeds.
        return NO_VIDEO_WITH_FAILURES if failures else NO_VIDEO

    if entry.get("book_id") and book_cooldown_tier(
            state, entry["book_id"], today, args.slot) == 1:
        print(f"cooldown exception: {entry['book_id']} "
              f"re-exposed inside the 3-day/weekly window; no "
              f"compliant candidate existed.")
    text = compose(entry)
    deferral = None if args.test_post else dead_hour_deferral(
        args.kind, args.lang, now)
    if deferral:
        resume_at, reason = deferral
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind=args.kind,
            item_id=entry["id"], text=text, now=now,
            lang=args.lang if args.kind == "music" else None,
            scheduled_for=scheduled_for,
            delay_minutes=delay_minutes,
            book_id=entry.get("book_id"),
            lost_slot_recovered=args.lost_slot_recovered,
            resume_at=resume_at, defer_reason=reason)
        delivery["thumbnail_url"] = entry.get("thumbnail_url")
        if resume_at >= day_deadline(today):
            abandon_delivery(state, delivery, now,
                             f"resume {resume_at.isoformat()} "
                             f"past 23:00 deadline ({reason})")
            persist()
            return 1
        persist()
        print(f"Deferred {delivery['key']} until "
              f"{delivery['resume_at']} ({reason}).")
        return 1 if failures or commit_failed else 0
    now = refresh_now(now, now_provider)
    wait = 0 if args.test_post else gap_wait_seconds(state, now)
    if wait > min(MAX_WAIT_SECONDS, max(budget.remaining(), 0)):
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind=args.kind,
            item_id=entry["id"], text=text, now=now,
            lang=args.lang if args.kind == "music" else None,
            scheduled_for=scheduled_for,
            delay_minutes=delay_minutes,
            book_id=entry.get("book_id"),
            lost_slot_recovered=args.lost_slot_recovered,
            resume_at=now + timedelta(seconds=wait),
            defer_reason="anti_bunch_budget")
        delivery["thumbnail_url"] = entry.get("thumbnail_url")
        if datetime.fromisoformat(delivery["resume_at"]) >= \
                day_deadline(today):
            abandon_delivery(state, delivery, now,
                             "anti-bunch resume past 23:00 "
                             "deadline")
            persist()
            return 1
        persist()
        print(f"Deferred {delivery['key']} until "
              f"{delivery['resume_at']} (anti_bunch_budget).")
        return 1 if failures or commit_failed else 0
    if not args.test_post and wait > 0:
        now, _waited = wait_for_gap(state, now, sleeper=sleeper,
                                    now_provider=now_provider,
                                    budget=budget)
    now = refresh_now(now, now_provider)
    if not args.test_post and args.slot == 1 \
            and enforce_vi_cutoff(state, today, now):
        persist()
        return 1
    if not args.test_post and (dead_hour_deferral(
            args.kind, args.lang, now) or now >= day_deadline(today)):
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind=args.kind,
            item_id=entry["id"], text=text, now=now,
            lang=args.lang if args.kind == "music" else None,
            scheduled_for=scheduled_for,
            delay_minutes=delay_minutes,
            book_id=entry.get("book_id"),
            lost_slot_recovered=args.lost_slot_recovered)
        delivery["thumbnail_url"] = entry.get("thumbnail_url")
        abandon_delivery(state, delivery, now,
                         "past dead-hour/23:00 deadline at "
                         "actual send moment")
        persist()
        return 1
    delivery = create_delivery(
        state, day=today, slot=0 if args.test_post else args.slot,
        kind=args.kind, item_id=entry["id"], text=text, now=now,
        lang=args.lang if args.kind == "music" else None,
        scheduled_for=scheduled_for, delay_minutes=delay_minutes,
        book_id=entry.get("book_id"), test=args.test_post,
        lost_slot_recovered=args.lost_slot_recovered)
    persist()
    print(f"Posting {delivery['key']} "
          f"(scheduled_for={delivery['scheduled_for']}, "
          f"delay_minutes={delay_minutes})")
    # Attachment visual: local Reel video/thumbnail, else the
    # oEmbed thumbnail downloaded now (round 6). none_local
    # only when oEmbed carried no usable thumbnail.
    delivery["thumbnail_url"] = entry.get("thumbnail_url")
    media = local_media_for(entry["id"], args.kind) or \
        download_thumbnail(entry["id"],
                           entry.get("thumbnail_url"),
                           fetcher=thumbnail_fetcher, budget=budget)
    delivery["attachment"] = media or "none_local"
    now = refresh_now(now, now_provider)
    ok = attempt_delivery(state, delivery, senders, media, now,
                          on_update=persist,
                          now_provider=now_provider, budget=budget)
    persist()
    return 0 if ok and not failures and not commit_failed else 1


if __name__ == "__main__":
    sys.exit(main())
