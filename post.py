#!/usr/bin/env python3
"""Kalanne by Le / Alexia Le — combined daily auto-poster (book slots).

Five posts a day, identical word-for-word on Telegram and Discord:

    slot 1  MUSIC Short (VI)    06:37 Chicago
                                (19:37 ICT in CST, 18:37 ICT in CDT)
    slot 2  BOOKS poster        09:37 Chicago
    slot 3  MUSIC Short (EN)    12:07 Chicago
    slot 4  BOOKS poster, or a Book Reel on Mon/Wed/Fri, 14:37
    slot 5  BOOKS poster        17:07 Chicago
Slots are numbered by Chicago wall-clock time (round 5).

Books and music never mix in one post's content: book posts carry
the "BOOKS — Kalanne" label, music posts "MUSIC — Alexia Le".
Per Trang (2026-12-13) EVERY post, book or music, carries both
links — the YouTube channel and the book website — as specific as
possible ("càng cụ thể càng tốt"): the main link comes first
(the Short, or the specific book page for a poster), then the
Books line, then the channel link last; no URL is ever repeated.
Book title <-> slug comes ONLY from books_registry.json (single
source of truth); entries store book_id + mapping provenance.
For a book post / Book Reel / paired song the Books line is the
SPECIFIC book page (kalannestudio.com/books/<slug> + short UTM),
never the homepage; an unmapped song links the verified books
index kalannestudio.com/books, labelled as the Kalanne library.
Every composed caption must pass audit_caption_links() before a
delivery is created, and the book page is checked alive (200,
final URL still /books/<slug>, page title matches the registry)
before posting — a dead/wrong book page skips the candidate,
never degrades to a generic link. There is no Telegram-join CTA,
so the text sent to Discord is byte-identical to Telegram's.

Only two destinations exist in this flow: telegram + discord.
Facebook/Messenger are deliberately not part of it. Preflight:
both credentials must be present AND live (Telegram getMe/getChat,
Discord webhook GET) before anything is sent anywhere — never
send to one place only, and a dead credential does not burn
retry attempts of partial deliveries.

Scheduling: the workflow passes --scheduled-for (the cron instant
derived from github.event.schedule). The Chicago date of that
instant — not the possibly hours-late run time — drives the
delivery date, the 5/day cap, dedupe, Book-Reel weekday and the
Batch-1 freeze. Actual run time is only timestamps; scheduled_for
and delay_minutes are recorded in the ledger. Manual dispatch has
no scheduled instant and uses the current Chicago date. Late
slots are NOT dropped (GitHub delay can be 10-15h); instead a new
delivery waits until at least 60 minutes after the previous new
delivery, holding the workflow concurrency group while waiting.

Delivery ledger: state.json gains "deliveries" — one record per
scheduled Chicago-date + slot + kind + item, with per-destination
status/attempts/at/error and per-part progress (photo / text
chunks) so a retry never re-sends a part already received. A
later run first completes any partial delivery younger than 24h
with attempts < 3, sending only to the missing destination.
Abandoned deliveries still count toward the 5/day cap, still
occupy their slot, and block re-selecting the same item that
Chicago day; an item with a live partial (any kind, any date) is
never selected again until it completes or is abandoned. The
legacy "posted" / "videos_posted" arrays are still appended on
completion so rollback to the old code keeps the 30-day
no-repeat memory. Sender errors are sanitized (no URL/token/
webhook) before they are written to state.json.

Usage:
    python post.py --slot 1 --dry-run   # print item + exact text + hash
    python post.py --slot 1             # post (GitHub Actions mode)
    python post.py --slot 2 --fallback-for video   # music-slot fallback

Environment (GitHub repo secrets; never commit, never print):
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL, DISCORD_WEBHOOK_URL
    (all three required; no silent default channel)
"""

from __future__ import annotations

import argparse
import inspect
import hashlib
import html as _html
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
BANK_FILE = os.path.join(ROOT, "content_bank.json")
STATE_FILE = os.path.join(ROOT, "state.json")
POSTERS_DIR = os.path.join(ROOT, "posters", "generated")
COVERS_DIR = os.path.join(ROOT, "assets", "covers")

CHICAGO = ZoneInfo("America/Chicago")
REPEAT_WINDOW_DAYS = 30
MAX_NEW_DELIVERIES_PER_DAY = 5
MAX_ATTEMPTS = 3
RETRY_WINDOW = timedelta(hours=24)
MIN_GAP = timedelta(minutes=60)  # anti-bunching between new deliveries
TELEGRAM_CAPTION_LIMIT = 1024
TELEGRAM_TEXT_LIMIT = 4096
DISCORD_CONTENT_LIMIT = 2000
DESTINATIONS = ("telegram", "discord")
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0.0.0 Safari/537.36")  # Discord/Cloudflare 403 code 1010 bans Python-urllib UA

BOOK_LABEL = "BOOKS — Kalanne"
MUSIC_LABEL = "MUSIC — Alexia Le"
YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@leinguyenpei"
# Verified books index (app/books/page.tsx in the website repo):
# unmapped songs link here, labelled as the library — not the
# homepage, and never a forced specific book.
BOOKS_INDEX_URL = "https://www.kalannestudio.com/books"
BOOK_URL_BASE = "https://www.kalannestudio.com/books/"
REGISTRY_FILE = os.path.join(ROOT, "books_registry.json")
UTM_SOURCE = "dt"
UTM_MEDIUM = "auto"
MAX_CAPTION_CHARS = 600
ICT = ZoneInfo("Asia/Ho_Chi_Minh")
# Slots are anchored to America/Chicago wall time, never to a
# fixed UTC offset. Slot 1 therefore lands at 19:37 ICT during
# CST and 18:37 ICT during CDT.
SLOT_TIMES_CHICAGO = {1: (6, 37), 2: (9, 37), 3: (12, 7),
                      4: (14, 37), 5: (17, 7)}
SLOT_KIND = {1: ("music", "vi"), 2: ("book", "en"),
             3: ("music", "en"), 4: ("auto_book", "en"),
             5: ("book", "en")}
DAY_DEADLINE_HOUR = 23
# The Vietnamese slot is not revived after 11:00 CST (fixed
# UTC-6, i.e. 00:00 ICT; 12:00 on a CDT clock). Past that it is
# marked lost + alerted instead of posting into ICT night.
VI_CUTOFF_CST_HOUR = 11


def utm_url(url: str, utm_content: str) -> str:
    """Short UTM on book links only (identical on Discord and
    Telegram, so book-page visits are measurable combined). The
    YouTube channel link stays clean."""
    sep = "&" if "?" in url else "?"
    return (f"{url}{sep}utm_source={UTM_SOURCE}"
            f"&utm_medium={UTM_MEDIUM}"
            f"&utm_content={urllib.parse.quote(str(utm_content), safe='-_.')}")


def shared_footer(book_url: str, book_label: str,
                  lang: str = "en",
                  name_in_heading: bool = False) -> str:
    """Two-line footer on EVERY post (Trang, 2026-12-13): Books
    line first (specific book page, named in words), YouTube
    channel last. Caption language follows the content: a VI
    post's footer is fully Vietnamese ("Sách:"), an EN post's
    is English. The main content link precedes the footer, so
    link order is: Short/book page -> Books -> channel."""
    if name_in_heading:
        # Heading already names the book once; footer is a bare
        # Read line so the title is not repeated a third time.
        prefix = "Đọc sách" if lang == "vi" else "Read"
        return (f"{prefix}: {book_url}\n"
                f"YouTube: {YOUTUBE_CHANNEL_URL}")
    prefix = "Sách" if lang == "vi" else "Books"
    return (f"{prefix}: {book_label} — {book_url}\n"
            f"YouTube: {YOUTUBE_CHANNEL_URL}")


TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


def _normalize_title(text: str) -> str:
    text = _html.unescape(str(text or "")).lower()
    text = re.sub(r"[^0-9a-zà-ỹ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()

# ------------------------------------------------------- books registry
# Single source of truth: book_id -> official title -> slug ->
# status. video_bank.json entries store ONLY book_id + mapping
# provenance; title/URL are derived here, so a title/slug pair
# can never drift apart in two files. Held books (lottery /
# gambling themes) stay in the registry for provenance but are
# excluded from poster rotation and from enabled entries,
# consistent with the lottery video exclusion.

def load_books_registry(path: str = REGISTRY_FILE) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = None
    if not data or not isinstance(data.get("books"), list):
        raise SystemExit(f"books registry not found or invalid: {path}")
    return data


_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _parse_iso_date(raw) -> date | None:
    if not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def validate_registry(registry: dict,
                      today: date | None = None) -> list[str]:
    """Hard problems with the registry itself; empty = usable.
    Strict schema: corrupted/non-dict entries return clean
    problems instead of crashing; dates must be ISO, not in the
    future, and every book carries a recheck_by date (overdue
    recheck is a hard problem so stale mappings stop posting)."""
    today = today or date.today()
    problems: list[str] = []
    if not isinstance(registry, dict):
        return ["registry must be a JSON object"]
    books = registry.get("books")
    if not isinstance(books, list) or not books:
        return ["registry must contain a non-empty 'books' list"]
    seen_ids: dict[str, str] = {}
    seen_slugs: dict[str, str] = {}
    seen_titles: dict[str, str] = {}
    for book in books:
        if not isinstance(book, dict):
            problems.append(f"registry entry is not an object: {book!r}")
            continue
        book_id, title = book.get("book_id"), book.get("title")
        slug, status = book.get("slug"), book.get("status")
        if not all(isinstance(v, str) and v.strip()
                   for v in (book_id, title, slug)):
            problems.append(
                f"registry entry book_id/title/slug must be "
                f"non-empty strings: {book!r}")
            continue
        if not _SLUG_RE.fullmatch(book_id):
            problems.append(f"book_id not slug-safe: {book_id!r}")
        if book_id in seen_ids:
            problems.append(f"duplicate book_id {book_id}")
        seen_ids[book_id] = title
        if not _SLUG_RE.fullmatch(slug):
            problems.append(f"book {book_id} slug not URL-safe: {slug!r}")
        if slug in seen_slugs:
            problems.append(
                f"duplicate slug {slug} for {seen_slugs[slug]!r} and "
                f"{title!r} — a slug is never reused for another book")
        seen_slugs[slug] = title
        norm_title = _normalize_title(title)
        if norm_title in seen_titles:
            problems.append(f"duplicate book title {title!r}")
        seen_titles[norm_title] = book_id
        if status not in ("active", "held"):
            problems.append(f"book {book_id} status must be "
                            f"active|held, got {status!r}")
        if status == "held" and not book.get("hold_reason"):
            problems.append(f"book {book_id} held without hold_reason")
        verified = _parse_iso_date(book.get("verified_at"))
        if verified is None or not isinstance(book.get("source"), str) \
                or not book["source"].strip():
            problems.append(f"book {book_id} missing/invalid "
                            f"verified_at/source provenance")
        elif verified > today:
            problems.append(f"book {book_id} verified_at in the future")
        recheck = _parse_iso_date(book.get("recheck_by"))
        if recheck is None:
            problems.append(f"book {book_id} missing/invalid recheck_by")
        elif recheck < today:
            problems.append(
                f"book {book_id} recheck_by {recheck} is overdue; "
                f"re-verify the live page before posting again")
    return problems


def registry_warnings(registry: dict,
                      today: date | None = None) -> list[str]:
    """Yellow warnings (run stays green): recheck due within
    7 days, so mappings never switch off by surprise."""
    today = today or date.today()
    warnings = []
    if not isinstance(registry, dict):
        return warnings
    for book in registry.get("books") or []:
        if not isinstance(book, dict):
            continue
        recheck = _parse_iso_date(book.get("recheck_by"))
        if recheck and today <= recheck <= today + timedelta(days=7):
            warnings.append(
                f"book {book.get('book_id')} recheck_by {recheck} "
                f"due within 7 days — re-verify the live page")
    return warnings


_REGISTRY = load_books_registry()
_registry_problems = validate_registry(_REGISTRY)
if _registry_problems:
    raise SystemExit("books registry invalid:\n- "
                     + "\n- ".join(_registry_problems))
BOOKS_BY_ID = {b["book_id"]: b for b in _REGISTRY["books"]}
BOOKS_BY_TITLE = {b["title"]: b for b in _REGISTRY["books"]}
# Derived views kept for poster/cover code; registry is canonical.
SLUG_BY_TITLE = {b["title"]: b["slug"] for b in _REGISTRY["books"]}


def book_for_id(book_id: str | None) -> dict | None:
    return BOOKS_BY_ID.get(book_id or "")


def book_for_title(title: str | None) -> dict | None:
    return BOOKS_BY_TITLE.get(title or "")


def book_page_url(book: dict) -> str:
    """Canonical specific book page, no UTM (alive-check target)."""
    return BOOK_URL_BASE + book["slug"]


def book_link(book: dict, utm_content: str) -> str:
    return utm_url(book_page_url(book), utm_content)


def book_url_for_title(title: str | None) -> str | None:
    """Specific book page for an ACTIVE registry book, else None
    (unknown title, or held lottery/gambling book: excluded from
    poster rotation, no generic link, no guess)."""
    book = book_for_title(title)
    if book is None or book["status"] != "active":
        return None
    return book_page_url(book)


def book_url_for_item(item: dict) -> str | None:
    return book_url_for_title(item.get("book_title"))


# ------------------------------------------------------------------ utils

def now_chicago(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(CHICAGO)
    if now.tzinfo is None:
        return now.replace(tzinfo=CHICAGO)
    return now.astimezone(CHICAGO)


def _annotation_escape(text: str) -> str:
    return (str(text).replace("%", "%25").replace("\r", "%0D")
            .replace("\n", "%0A"))


def github_annotation(level: str, title: str, detail: str) -> str:
    """GitHub Actions annotation (round 7): alerts are visible
    in the run summary, not only in raw logs/state."""
    level = "warning" if level == "warning" else "error"
    return (f"::{level} title={_annotation_escape(title)}::"
            f"{_annotation_escape(detail)}")


def print_annotation(level: str, title: str, detail: str) -> None:
    print(github_annotation(level, title, detail), file=sys.stderr)


class JobBudget:
    """One total deadline for a job (round 7).

    The clock starts when the budget is created (the workflow
    stamps AUTO_POSTER_JOB_DEADLINE_EPOCH in its first step, so
    checkout/setup/validate count too). Sleep, network calls and
    state commits all consume the same remaining time because
    every guard re-reads this monotonic deadline; work that no
    longer fits defers to the next cron instead of sleeping or
    starting a send it cannot finish inside the job timeout.
    """

    def __init__(self, seconds: float | None = None,
                 clock=time.monotonic,
                 deadline: float | None = None):
        self.clock = clock
        self.deadline = deadline
        if self.deadline is None and seconds is not None:
            self.deadline = clock() + max(float(seconds), 0.0)

    def remaining(self) -> float:
        if self.deadline is None:
            return float("inf")
        return self.deadline - self.clock()

    def expired(self, reserve: float = 0.0) -> bool:
        return self.remaining() <= reserve

    def timeout_for(self, cap: float,
                    reserve: float = 30.0) -> float:
        """HTTP/git timeout that fits the REMAINING budget
        (round 8), keeping `reserve` seconds for state saving /
        the workflow save-state step. 0 = do not start."""
        remaining = self.remaining()
        if remaining == float("inf"):
            return float(cap)
        return max(0.0, min(float(cap), remaining - reserve))


def call_with_timeout(fn, args: tuple, timeout: float):
    """Call fn(*args, timeout=timeout) when it accepts a
    timeout kwarg, else fn(*args) (injected test fetchers)."""
    try:
        params = inspect.signature(fn).parameters
        accepts = "timeout" in params or any(
            q.kind == q.VAR_KEYWORD for q in params.values())
    except (TypeError, ValueError):
        accepts = False
    if accepts:
        return fn(*args, timeout=timeout)
    return fn(*args)


def job_budget(budget=None, budget_seconds: float | None = None,
               environ: dict | None = None,
               clock=time.monotonic) -> JobBudget:
    """Normalize an injected JobBudget / seconds / workflow
    deadline epoch into one JobBudget."""
    if isinstance(budget, JobBudget):
        return budget
    environ = os.environ if environ is None else environ
    candidates = []
    if budget_seconds is not None:
        candidates.append(float(budget_seconds))
    raw = environ.get("AUTO_POSTER_JOB_DEADLINE_EPOCH")
    if raw:
        try:
            candidates.append(float(raw) - time.time())
        except (TypeError, ValueError):
            pass
    if candidates:
        # The workflow deadline (from job start) and any local
        # budget both bind; the earlier one wins.
        return JobBudget(min(candidates), clock=clock)
    return JobBudget(clock=clock)


def refresh_now(now: datetime, now_provider=None) -> datetime:
    """Recompute 'now' before a slot/send (round 7) so ledger
    timestamps are the real send moment, not the job-start
    moment. Without a provider the injected/simulated now is
    kept (tests advance it through sleeps)."""
    if now_provider is None:
        return now_chicago(now)
    return now_chicago(now_provider())


def parse_scheduled_for(raw: str | None,
                        now: datetime) -> tuple[datetime, date, int]:
    """(scheduled_for Chicago, scheduled Chicago date, delay minutes).
    No scheduled instant (manual dispatch) = now, delay 0."""
    if not raw:
        return now, now.date(), 0
    scheduled = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=timezone.utc)
    scheduled = scheduled.astimezone(CHICAGO)
    delay = int(round((now - scheduled).total_seconds() / 60))
    return scheduled, scheduled.date(), delay


def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def empty_state() -> dict:
    return {"posted": [], "videos_posted": [], "deliveries": [],
            "dead_videos": [], "pending_classification": [],
            "alerts": [], "lost_slots": [], "slot_backoff": {},
            "candidate_cooldown": {}, "unknown_rounds": {},
            "possibly_sent": [], "sent_log": [],
            "series_paused": False,
            "last_run": None, "go_live_date": None,
            "go_live_at": None, "last_audit_date": None}


def _parse_state_datetime(raw) -> datetime | None:
    if not raw:
        return None
    try:
        return now_chicago(datetime.fromisoformat(str(raw)))
    except ValueError:
        return None


def go_live_at(state: dict) -> datetime | None:
    """Activation instant (round 7). A legacy go_live_date
    migrates to Chicago midnight of that date; an explicit
    go_live_at timestamp is authoritative."""
    parsed = _parse_state_datetime(state.get("go_live_at"))
    if parsed is not None:
        return parsed
    raw = state.get("go_live_date")
    if raw:
        try:
            day = date.fromisoformat(str(raw))
        except ValueError:
            return None
        return datetime(day.year, day.month, day.day,
                        tzinfo=CHICAGO)
    return None


class StateError(ValueError):
    """Corrupt state.json: clean error + annotation, no traceback."""


_STATE_LIST_FIELDS = ("posted", "videos_posted", "deliveries",
                      "dead_videos", "pending_classification",
                      "alerts", "lost_slots", "possibly_sent",
                      "sent_log")
_STATE_DICT_FIELDS = ("slot_backoff", "candidate_cooldown",
                      "unknown_rounds")


def validate_state_shape(state) -> list[str]:
    if not isinstance(state, dict):
        return [f"state must be a JSON object, got "
                f"{type(state).__name__}"]
    problems = []
    for field in _STATE_LIST_FIELDS:
        if field in state and not isinstance(state[field], list):
            problems.append(f"state.{field} must be a list")
    for field in _STATE_DICT_FIELDS:
        if field in state and not isinstance(state[field], dict):
            problems.append(f"state.{field} must be an object")
    for field in ("deliveries", "alerts", "lost_slots"):
        for entry in state.get(field) or [] \
                if isinstance(state.get(field), list) else []:
            if not isinstance(entry, dict):
                problems.append(
                    f"state.{field} entries must be objects")
                break
    return problems


def load_state(path: str) -> dict:
    """Load state.json; missing = empty, corrupt/non-object =
    StateError (callers print an annotation and exit non-zero
    cleanly instead of crashing with a traceback)."""
    if not os.path.exists(path):
        return empty_state()
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError) as exc:
        raise StateError(f"state file unreadable/invalid JSON: "
                         f"{path} ({type(exc).__name__})") from None
    problems = validate_state_shape(state)
    if problems:
        raise StateError("state file invalid: "
                         + "; ".join(problems))
    return state


def ensure_state(state: dict, today: date | None = None,
                 now: datetime | None = None,
                 activate: bool = False) -> dict:
    """Fill defaults and, only on a real activating run, stamp
    the go-live activation timestamp. Dry-runs, idle checks and
    test posts never activate the schedule: only slots at/after
    go_live_at are ever due, audited or heartbeat-expected, so
    a midday deploy does not owe the morning slots and an
    after-23:00 deploy starts with the next full day."""
    problems = validate_state_shape(state)
    if problems:
        raise StateError("state invalid: " + "; ".join(problems))
    for key, default in empty_state().items():
        state.setdefault(key, default)
    activation = go_live_at(state)
    if activation is not None:
        state["go_live_at"] = activation.isoformat(
            timespec="seconds")
        state["go_live_date"] = activation.date().isoformat()
        return state
    dates = sorted(d["date"] for d in state.get("deliveries", [])
                   if isinstance(d, dict) and d.get("date")
                   and not d.get("test"))
    if dates:
        # Combined deliveries already exist: go-live was the
        # start of the first combined day.
        day = date.fromisoformat(dates[0])
        activation = datetime(day.year, day.month, day.day,
                              tzinfo=CHICAGO)
        state["go_live_at"] = activation.isoformat(
            timespec="seconds")
        state["go_live_date"] = day.isoformat()
    elif activate:
        activation = now_chicago(now)
        state["go_live_at"] = activation.isoformat(
            timespec="seconds")
        state["go_live_date"] = activation.date().isoformat()
    return state


def slot_scheduled_instant(day: date, slot: int) -> datetime:
    hour, minute = SLOT_TIMES_CHICAGO[slot]
    return datetime(day.year, day.month, day.day, hour, minute,
                    tzinfo=CHICAGO)


def day_deadline(day: date) -> datetime:
    """23:00 Chicago. Starts are strictly before this instant:
    22:59:59 may start, 23:00:00 may not."""
    return datetime(day.year, day.month, day.day,
                    DAY_DEADLINE_HOUR, 0, tzinfo=CHICAGO)


def vi_cutoff(day: date) -> datetime:
    """11:00 CST fixed (00:00 ICT) for the Vietnamese slot."""
    fixed_cst = timezone(timedelta(hours=-6))
    return datetime(day.year, day.month, day.day,
                    VI_CUTOFF_CST_HOUR, 0,
                    tzinfo=fixed_cst).astimezone(CHICAGO)


def eligible_slots(state: dict, day: date) -> list[int]:
    """Slots of `day` at/after the go-live activation. Before
    activation nothing is eligible yet (the activating run
    stamps go_live_at first); a legacy state with deliveries
    migrates through ensure_state."""
    activation = go_live_at(state)
    if activation is None:
        return []
    return [slot for slot in sorted(SLOT_TIMES_CHICAGO)
            if slot_scheduled_instant(day, slot) >= activation]


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_bank(path: str) -> list[dict]:
    data = load_json(path, None)
    if not data or "items" not in data:
        raise SystemExit(f"content bank not found or invalid: {path}")
    return data["items"]


_URL_RE = re.compile(r"https?://\S+")
# Telegram bot token, with or without the "bot" prefix glued to
# it (bot123456:AAE... has no word boundary before the digits).
_BOT_TOKEN_RE = re.compile(
    r"(?:bot)?\d{5,}:[A-Za-z0-9_-]{10,}", re.IGNORECASE)
_WEBHOOK_RE = re.compile(r"discord(?:app)?\.com/api/webhooks/\S+")
_SECRET_KV_RE = re.compile(
    r"\b(?:token|secret|password|passwd|api[_-]?key|authorization)"
    r"\s*[:=]\s*\S+", re.IGNORECASE)
_BEARER_RE = re.compile(r"\bBearer\s+\S+", re.IGNORECASE)


def sanitize_error(error) -> str:
    """Strip URLs, bot tokens and webhook paths from an error
    string before it is printed or written to state.json."""
    text = str(error or "send failed")
    text = _WEBHOOK_RE.sub("[webhook]", text)
    text = _BOT_TOKEN_RE.sub("[token]", text)
    text = _SECRET_KV_RE.sub("[secret]", text)
    text = _BEARER_RE.sub("[secret]", text)
    text = _URL_RE.sub("[url]", text)
    return text[:300]


# -------------------------------------------------------------- captions

# Lines that must never appear in a book post body (old shared
# footer, Telegram CTA). The shared YouTube/Books footer is added
# by compose_* itself, exactly once.
_FORBIDDEN_BOOK_MARKERS = ("t.me/", "join our telegram",
                           "youtube.com/@leinguyenpei",
                           "kalannestudio.com · youtube")

# Catalogue prices / discount phrasing must never reach a
# caption (no prices rule): $9, $9.99, 9.99 USD, USD 9.99,
# 9 dollars, nine dollars, % off, after checkout (round 8).
# Lesson amounts that are content (save $9 a week, $1,577.50
# in 30 years, $450.5 million) are kept: an amount inside a
# lesson-context sentence with no catalogue context is exempt.
_AMOUNT_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d{1,2})?\b"
    r"|\b\d[\d,]*(?:\.\d{1,2})?\s*(?:USD|dollars?)\b"
    r"|\bUSD\s?\d[\d,]*(?:\.\d{1,2})?\b"
    r"|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|twenty|thirty|forty|fifty|hundred)\s+dollars?\b",
    re.IGNORECASE)
_DISCOUNT_RE = re.compile(r"\d+%\s*off\b|after checkout\b",
                          re.IGNORECASE)
_LESSON_AMOUNTS = ("$1,577.50", "$450.5 million", "$450.50 million")
_LESSON_CONTEXT_RE = re.compile(
    r"\b(?:save|saving|savings|invest|grow|grows|earn|compound|"
    r"interest|budget|million|per\s+(?:day|week|month|year)|"
    r"a\s+(?:day|week|month|year)|in\s+\d+\s+years|"
    r"\d+\s+years)\b", re.IGNORECASE)
_CATALOGUE_CONTEXT_RE = re.compile(
    r"\b(?:buy|ebook|book|price|only|each|checkout|order|"
    r"get\s+it|for\s+just|just)\b", re.IGNORECASE)

_INVISIBLE_RE = re.compile(
    "[\u200b\u200c\u200d\u2060\ufeff\u00ad]")


def strip_invisible(text: str) -> str:
    """Remove zero-width / soft-hyphen characters so a label or
    price cannot hide inside them (c\u200bover, $\u200b9.99)."""
    return _INVISIBLE_RE.sub("", str(text or ""))


# "cover" is banned only as a LABEL / album-cover wording
# (round 8): the verb in a lesson ("one cloth covers the
# mirror", k175) is content and stays. Spaced/dotted label
# forms (C O V E R, C.O.V.E.R) are still the label.
_COVER_LABEL_RES = (
    re.compile(r"\bc[\s.\-_]*o[\s.\-_]*v[\s.\-_]*e[\s.\-_]*r"
               r"(?:[\s.\-_]*s)?\b", re.IGNORECASE),
    re.compile(r"\b(?:album|single|track|song|video|book)\s+"
               r"covers?\b", re.IGNORECASE),
    re.compile(r"\bcovers?\s+(?:song|version|track|album|label|"
               r"art|image|photo)\b", re.IGNORECASE),
    re.compile(r"(?m)^\s*\(?\s*covers?\s*\)?\s*[:\-—]?\s*$",
               re.IGNORECASE),
    re.compile(r"\boriginal\s*[/|]\s*covers?\b|\bcovers?\s*[/|]"
               r"\s*original\b", re.IGNORECASE),
    re.compile(r"(?m)(?:[-—|]\s*)?(?:Covers|Cover|COVER)S?\s*$"),
)


def _has_cover_label(text: str) -> bool:
    cleaned = strip_invisible(text)
    # The spaced-letter pattern must not fire on ordinary words
    # containing c-o-v-e-r across spaces; require either a
    # separator between letters or the plain label patterns.
    spaced = re.search(
        r"\bc(?:[\s.\-_]+o[\s.\-_]+v[\s.\-_]+e[\s.\-_]+r)"
        r"(?:[\s.\-_]+s)?\b", cleaned, re.IGNORECASE)
    if spaced:
        return True
    return any(pattern.search(cleaned)
               for pattern in _COVER_LABEL_RES[1:])


def _has_catalogue_price(text: str) -> bool:
    scrubbed = strip_invisible(text)
    for amount in _LESSON_AMOUNTS:
        scrubbed = scrubbed.replace(amount, "")
    if _DISCOUNT_RE.search(scrubbed):
        return True
    for sentence in re.split(r"(?<=[.!?\n])\s+", scrubbed):
        if not _AMOUNT_RE.search(sentence):
            continue
        if _LESSON_CONTEXT_RE.search(sentence) and not \
                _CATALOGUE_CONTEXT_RE.search(sentence):
            continue  # lesson amount, not a catalogue price
        return True
    return False
_FIRST_CHAPTERS_RE = re.compile(r"first chapters free", re.IGNORECASE)


def _clean_book_body(body: str) -> str:
    kept_lines = []
    for line in body.splitlines():
        low = line.strip().lower()
        if low == "—":
            continue
        if any(marker in low for marker in _FORBIDDEN_BOOK_MARKERS):
            continue
        kept_lines.append(line.rstrip())
    text = "\n".join(kept_lines).strip()
    # Drop price/discount sentences, keep the lesson sentences.
    paragraphs = []
    for para in text.split("\n"):
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\"“$])", para)
        # Round-5 poster QA (POSTER_QA.md): cut sales-tail
        # sentences already in the bank, never rewrite.
        sentences = [s for s in sentences
                     if not _has_catalogue_price(s)
                     and not re.search(
                         r"what you get:|read the article|"
                         r"share this with a friend|\bbuy now\b",
                         s, flags=re.IGNORECASE)]
        # Dedupe adjacent identical sentences (k054 repeats its
        # opening pair verbatim); keep first occurrence only.
        deduped = []
        for sentence in sentences:
            if not deduped or deduped[-1].strip().lower() != \
                    sentence.strip().lower():
                deduped.append(sentence)
        sentences = deduped
        # Adjacent repeated sentence BLOCK (k054 repeats its
        # opening pair): drop the second copy of the block.
        changed = True
        while changed:
            changed = False
            lowered = [x.strip().lower() for x in sentences]
            for n in range(len(sentences) // 2, 0, -1):
                for i in range(len(sentences) - 2 * n + 1):
                    if lowered[i:i + n] == lowered[i + n:i + 2 * n]:
                        del sentences[i + n:i + 2 * n]
                        changed = True
                        break
                if changed:
                    break
        paragraphs.append(" ".join(sentences).strip())
    text = "\n".join(paragraphs)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # "First chapters free" is never auto-added and is stripped
    # where the bank text carries it (Trang/agents, round 2).
    text = re.sub(r"\s*—\s*then the first chapters free\.", ".", text,
                  flags=re.IGNORECASE)
    text = re.sub(r",\s*first chapters free\.", ".", text,
                  flags=re.IGNORECASE)
    text = re.sub(r"\s*First chapters free\.\s*", " ", text)
    text = _FIRST_CHAPTERS_RE.sub("", text)
    # Cut feature clauses in story text ("with a toolkit, not
    # just sympathy" / "with worksheets to set them"): feature
    # lists are sales copy, the lesson sentence stays.
    text = re.sub(r",?\s*(?:—\s*)?with (?:a )?(?:practical )?"
                  r"(?:toolkit|worksheets)\b[^.!?]*", "", text,
                  flags=re.IGNORECASE)
    text = re.sub(r"\s+([.!?])", r"\1", text)
    # Proverb line gets its closing period.
    text = re.sub(r"(Vietnamese proverb: “[^”]+”)(?!\.)\s*$",
                  r"\1.", text, flags=re.MULTILINE)
    # Every URL leaves the body: the caption's links are added by
    # compose_* exactly once, in locked order (main link, Books,
    # channel). An old/generic/conflicting URL in the bank text
    # can therefore never compete with the footer or the preview.
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\b(?:www\.)?(?:kalannestudio\.com|t\.me|"
                  r"youtube\.com)\S*", "", text)
    text = re.sub(r"\(\s*\)", "", text)
    # Bare hashtags (not URL anchors like /#newsletter).
    text = re.sub(r"(?<!\S)#\w+\s*", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([.!?])", r"\1", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return text.strip()


def _fit_body(prefix: str, body: str, footer: str) -> str:
    """Assemble a caption of at most MAX_CAPTION_CHARS, trimming
    the body at a sentence/word boundary (never the title,
    hook, links or footer)."""
    text = f"{prefix}{body}\n\n{footer}"
    if len(text) <= MAX_CAPTION_CHARS:
        return text
    budget = MAX_CAPTION_CHARS - len(prefix) - len(footer) - 4
    cut = body[:max(budget, 0)]
    sentence = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if sentence > budget * 0.5:
        cut = cut[:sentence + 1]
    else:
        cut = cut.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return f"{prefix}{cut.strip()}\n\n{footer}"


def compose_book_message(item: dict, slot: int | None = None) -> str:
    """Exact book-poster text, identical content on Telegram and
    Discord. The book title is a heading line under the label;
    body carries no URL; the specific book page (short UTM) is
    the first URL, the channel link last. Held/unknown books
    raise. Caption is at most MAX_CAPTION_CHARS."""
    book = book_for_title(item.get("book_title"))
    if book is None or book["status"] != "active":
        raise ValueError(
            f"item {item.get('id')} book_title "
            f"{item.get('book_title')!r} is not an active registry "
            f"book; it must not be selected as a poster")
    # Three book slots open differently from bank data only:
    # slot 2 lesson/question text, slot 4 story when present,
    # slot 5 proverb/quote text. Selection ranks types to match.
    if slot == 4 and item.get("story"):
        body = item["story"]
    elif item.get("caption_shape") == "story" and item.get("story") \
            and slot is None:
        body = item["story"]
    else:
        body = item["text"]
    body = _clean_book_body(body)
    # The heading names the book; drop a leading repeat of it.
    if body.lower().startswith(book["title"].lower()):
        body = body[len(book["title"]):].lstrip(" —-:").strip()
    # Drop a parenthetical repeat of the heading title.
    body = body.replace(f"({book['title']})", "").strip()
    body = re.sub(r"\s{2,}", " ", body)
    footer = shared_footer(book_link(book, item["id"]), book["title"],
                           name_in_heading=True)
    text = _fit_body(f"{BOOK_LABEL}\n\n{book['title']}\n\n",
                     body, footer)
    problems = audit_caption_links(
        text, kind="book", book_id=book["book_id"],
        utm_content=item["id"])
    if problems:
        raise ValueError(f"poster {item.get('id')} caption audit: "
                         + "; ".join(problems))
    return text


# Opening verb line: 5 variants per language, rotating by the
# scheduled Chicago date so consecutive days never open alike.
# Round 9: genuinely different quiet openings (not five
# rewordings of "listen on YouTube"), never salesy. Round 10:
# no opening promises unverified content — nothing claims the
# Short starts with the chorus or that every song is sung
# slowly; each line stays true for any song in the bank.
_VERB_LINES = {
    "en": ["Listen when the room is quiet.",
           "Press play, and let it settle.",
           "A song to sit with a while.",
           "One original song, kept simple.",
           "For a slower minute — press play."],
    "vi": ["Nghe khi lòng muốn chậm lại.",
           "Bấm nghe, để câu hát ở lại.",
           "Một câu hát để ở lại lâu.",
           "Bài hát gốc của Alexia Le.",
           "Dành một phút yên để nghe."],
}


def verb_line(lang: str, day: date | None = None) -> str:
    variants = _VERB_LINES.get(lang, _VERB_LINES["en"])
    index = (day or date.today()).toordinal() % len(variants)
    return variants[index]


def _quoted_hook(hook: str | None,
                 title: str | None = None) -> str:
    if not hook:
        return ""
    hook = strip_invisible(hook).strip()
    # Display only (round 9): a lyric line cut mid-phrase often
    # ends "..."/"…"/"," in the bank; drop that dangling tail
    # inside the quotes. The stored lyric/hook is unchanged.
    hook = re.sub(r"(?:\.\.\.|…|,)+\s*$", "", hook).strip()
    # Display only (round 10): one punctuation style inside the
    # quotes for both languages — a terminal full stop is
    # dropped (EN hooks often carry one, VI hooks usually do
    # not), while "?" / "!" stay because they are the lyric's
    # own emphasis. The stored lyric/hook is unchanged.
    hook = re.sub(r"\.(”|\")$", r"\1", hook)
    if hook.endswith("."):
        hook = hook[:-1].rstrip()
    if not hook:
        return ""
    # A hook that merely repeats the title adds nothing: drop
    # the hook line entirely (round 8).
    if title and _normalize_title(hook) == _normalize_title(title):
        return ""
    if hook.startswith(("“", '"')):
        return f"\n{hook}"
    return f"\n“{hook}”"


def compose_music_message(title: str, video_id: str,
                          lang: str = "en",
                          book_id: str | None = None,
                          hook: str | None = None,
                          slot: int | None = None,
                          day: date | None = None) -> str:
    """Exact music-post text: title verbatim, a verified lyric
    hook line when the bank carries one (Trang's own lyric,
    hook_source recorded — never invented), localized verb line
    rotating by slot, the specific Short link FIRST, then the
    Books/Sách line, channel last. Caption language follows the
    song: VI footer is fully Vietnamese and a paired English
    book is marked "(sách tiếng Anh)". A verified paired book
    links its specific page; otherwise the verified /books
    index, labelled as the library."""
    verb = verb_line(lang, day)
    if book_id:
        book = book_for_id(book_id)
        if book is None or book["status"] != "active":
            raise ValueError(
                f"song {video_id} book_id {book_id!r} is not an "
                f"active registry book; pairing must be verified "
                f"before it can post")
        label = book["title"] + (" (sách tiếng Anh)"
                                 if lang == "vi" else "")
        footer = shared_footer(book_link(book, video_id), label,
                               lang=lang)
    else:
        label = "Thư viện Kalanne" if lang == "vi" else "Kalanne library"
        footer = shared_footer(utm_url(BOOKS_INDEX_URL, video_id),
                               label, lang=lang)
    hook_line = _quoted_hook(hook, title)
    text = (f"{MUSIC_LABEL}\n\n{title}{hook_line}\n\n{verb}\n"
            f"https://youtube.com/shorts/{video_id}\n\n{footer}")
    problems = audit_caption_links(
        text, kind="music", book_id=book_id, video_id=video_id,
        utm_content=video_id)
    if problems:
        raise ValueError(f"song {video_id} caption audit: "
                         + "; ".join(problems))
    return text


def compose_book_reel_message(title: str, video_id: str,
                              book_id: str,
                              hook: str | None = None) -> str:
    """Book Reel text: book title named in the body under the
    label, reel title, Short link first, then the SPECIFIC book
    page the reel is about (registry), channel last. A reel
    without a verified active book_id must stay disabled."""
    book = book_for_id(book_id)
    if book is None or book["status"] != "active":
        raise ValueError(
            f"book reel {video_id} book_id {book_id!r} is not an "
            f"active registry book; it must stay disabled")
    # Cut a trailing "| <Book Title>" suffix from the reel
    # title: the heading already names the book (round 6).
    title = re.sub(r"\s*[|\-—–]\s*" + re.escape(book["title"])
                   + r"\s*$", "", title).strip()
    hook_line = _quoted_hook(hook, title)
    text = (f"{BOOK_LABEL}\n\n{book['title']}\n\n{title}"
            f"{hook_line}\n\nBook Reel — watch on YouTube\n"
            f"https://youtube.com/shorts/{video_id}\n\n"
            f"{shared_footer(book_link(book, video_id), book['title'], name_in_heading=True)}")
    problems = audit_caption_links(
        text, kind="book_reel", book_id=book_id, video_id=video_id,
        utm_content=video_id)
    if problems:
        raise ValueError(f"book reel {video_id} caption audit: "
                         + "; ".join(problems))
    return text


_CAPTION_URL_RE = re.compile(r"https?://[^\s<>\"']+")


def caption_urls(text: str) -> list[str]:
    return [u.rstrip(".,;:!?)]") for u in _CAPTION_URL_RE.findall(text)]


def audit_caption_links(text: str, *, kind: str,
                        book_id: str | None = None,
                        video_id: str | None = None,
                        utm_content: str | None = None) -> list[str]:
    """Audit the FINAL caption's links; empty list = pass.

    Strict URL parsing (round 4): every URL must be https with
    an exact allow-listed hostname (www.kalannestudio.com,
    www.youtube.com channel, youtube.com Short), no userinfo,
    no port, no fragment, and no query except the allowed UTM
    keys on the book link — a look-alike host such as
    kalannestudio.com.evil.example, a fake subdomain, or the
    real domain smuggled into a query/fragment all fail.
    Discord display wrapping (<url> around secondary links)
    parses to the same URL set. Locked contract: exactly one
    kalannestudio link (specific registry /books/<slug>, or the
    /books index labelled as the library for an unmapped song);
    channel link exactly once and LAST; main link FIRST; no
    duplicates; caption at most MAX_CAPTION_CHARS."""
    problems: list[str] = []
    # Bare domains anywhere outside an https URL are a second,
    # unaudited link (round 5): strip real URLs, then any
    # remaining domain mention fails.
    without_urls = _CAPTION_URL_RE.sub("", text)
    bare = re.search(r"(?:www\.)?(?:kalannestudio\.com|youtube\.com|"
                     r"youtu\.be|t\.me)\b", without_urls,
                     re.IGNORECASE)
    if bare:
        problems.append(f"bare domain outside https URL: {bare.group(0)}")
    # Content audit on the FINAL caption (rounds 6-7):
    # catalogue price, buy-now/buy-now, hashtag, cover label,
    # fixed book count. Lesson amounts ($1,577.50 /
    # $450.5 million) exempt. The book-count scan runs only on
    # the content above the footer and only within one line, so
    # a number ending the body can never bridge into the
    # footer's "Books:" line and false-positive (round 7).
    if _has_catalogue_price(without_urls):
        problems.append("catalogue price in caption")
    if re.search(r"\bbuy[-\s]now\b", without_urls, re.IGNORECASE):
        problems.append("'buy now' in caption")
    if re.search(r"(?<!\S)#\w+", without_urls):
        problems.append("hashtag in caption")
    if _has_cover_label(without_urls):
        problems.append("'cover' label/album-cover in caption")
    if _INVISIBLE_RE.search(text):
        problems.append("zero-width/invisible character in caption")
    content_lines = []
    for line in without_urls.splitlines():
        if re.match(r"\s*(?:Books|Sách|Read|Đọc sách|YouTube)\s*:",
                    line):
            break
        content_lines.append(line)
    content_text = "\n".join(content_lines)
    number_words = (
        r"one|two|three|four|five|six|seven|eight|nine|ten|"
        r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
        r"seventeen|eighteen|nineteen|twenty|thirty|forty|"
        r"fifty|sixty|seventy|eighty|ninety|hundred")
    if re.search(
            r"\b(?:\d+|" + number_words + r")"
            r"(?:[^\S\n]+[a-zà-ỹ]+,?){0,2}[^\S\n]+"
            r"(?:ebooks?|books?|cuốn[^\S\n]+sách)\b",
            content_text, re.IGNORECASE):
        problems.append("fixed book count in caption")
    if len(text) > MAX_CAPTION_CHARS:
        problems.append(
            f"caption {len(text)} chars exceeds {MAX_CAPTION_CHARS}")
    urls = caption_urls(text)
    if len(urls) != len(set(urls)):
        problems.append(f"duplicate URL in caption: {urls}")
    if urls.count(YOUTUBE_CHANNEL_URL) != 1:
        problems.append("channel link must appear exactly once")
    elif urls[-1] != YOUTUBE_CHANNEL_URL:
        problems.append("channel link must be the last URL")
    site: list[str] = []
    for url in urls:
        parsed = urllib.parse.urlsplit(url)
        try:
            port = parsed.port
        except ValueError:
            port = -1
        if parsed.scheme != "https" or parsed.username \
                or parsed.password or port is not None \
                or parsed.fragment:
            problems.append(f"URL not strict https: {url}")
            continue
        host = (parsed.hostname or "").lower()
        if host == "www.kalannestudio.com":
            site.append(url)
            keys = set(urllib.parse.parse_qs(parsed.query))
            if not keys <= {"utm_source", "utm_medium", "utm_content"}:
                problems.append(
                    f"book link query keys not allowed: {sorted(keys)}")
        elif url == YOUTUBE_CHANNEL_URL:
            if parsed.query:
                problems.append("channel link must stay clean")
        elif host == "youtube.com" and video_id \
                and parsed.path == f"/shorts/{video_id}" \
                and not parsed.query:
            pass
        else:
            problems.append(f"unexpected URL in caption: {url}")
    if len(site) != 1:
        problems.append(
            f"exactly one kalannestudio link required, got {site}")
    if kind in ("music", "book_reel"):
        short = f"https://youtube.com/shorts/{video_id}"
        if not urls or urls[0] != short:
            problems.append("Short link must be the first URL")
    if site:
        parsed = urllib.parse.urlsplit(site[0])
        query = urllib.parse.parse_qs(parsed.query)
        if query.get("utm_source") != [UTM_SOURCE] \
                or query.get("utm_medium") != [UTM_MEDIUM]:
            problems.append("book link missing short UTM "
                            "(utm_source/medium)")
        if utm_content is not None \
                and query.get("utm_content") != [str(utm_content)]:
            problems.append(
                f"book link utm_content must be {utm_content!r}")
        if book_id:
            book = book_for_id(book_id)
            if book is None:
                problems.append(f"book_id {book_id!r} not in registry")
            else:
                if parsed.path != f"/books/{book['slug']}":
                    problems.append(
                        f"book link path {parsed.path!r} does not "
                        f"match registry slug for {book['title']!r}")
                if book["title"] not in text:
                    problems.append(
                        "book title must be named in words, not "
                        "only in the URL slug")
                if kind == "book" and urls and urls[0] != site[0]:
                    problems.append(
                        "book page must be the first URL in a poster")
        else:
            if parsed.path != "/books":
                problems.append(
                    "unmapped song must link the /books index, "
                    f"got path {parsed.path!r}")
            if "Kalanne library" not in text \
                    and "Thư viện Kalanne" not in text:
                problems.append(
                    "library link must be labelled Kalanne library / "
                    "Thư viện Kalanne")
    # Link matrix is the single validator contract (round 5):
    # exact URL sequence per kind. Wrong count/order = blocked.
    if utm_content is not None:
        short = f"https://youtube.com/shorts/{video_id}"
        if book_id and book_for_id(book_id):
            book_url = book_link(book_for_id(book_id), utm_content)
        elif not book_id:
            book_url = utm_url(BOOKS_INDEX_URL, utm_content)
        else:
            book_url = None
        expected = {
            "music": [short, book_url, YOUTUBE_CHANNEL_URL],
            "book_reel": [short, book_url, YOUTUBE_CHANNEL_URL],
            "book": [book_url, YOUTUBE_CHANNEL_URL],
        }.get(kind)
        if expected is not None and book_url is not None \
                and urls != expected:
            problems.append(
                f"link matrix violated for {kind}: got {urls}, "
                f"expected {expected}")
    if book_id and book_for_id(book_id):
        title = book_for_id(book_id)["title"]
        if text.count(title) > 2:
            problems.append(
                f"book title repeated {text.count(title)} times "
                f"(max 2, heading + one deliberate mention)")
    return problems


def render_telegram(text: str) -> str:
    """Telegram HTML rendering: escape everything, URLs become
    <a href> with the URL itself as visible text, so the words
    a reader sees are character-identical to Discord's."""
    parts = _CAPTION_URL_RE.split(text)
    urls = _CAPTION_URL_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        out.append(_html.escape(part, quote=False))
        if i < len(urls):
            url = urls[i].rstrip(".,;:!?)]")
            trailing = urls[i][len(url):]
            out.append(f'<a href="{_html.escape(url, quote=True)}">'
                       f'{_html.escape(url, quote=False)}</a>'
                       f'{_html.escape(trailing, quote=False)}')
    return "".join(out)


_MD_SPECIAL = re.compile(r"([\\`*_~|])")


def render_discord(text: str) -> str:
    """Discord markdown rendering: escape markdown specials in
    non-URL text; URLs stay bare. Embeds are suppressed by
    flags=4 on every chunk; the visual is the attachment."""
    parts = _CAPTION_URL_RE.split(text)
    urls = _CAPTION_URL_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        out.append(_MD_SPECIAL.sub(r"\\\1", part))
        if i < len(urls):
            out.append(urls[i])
    return "".join(out)


def visible_text(rendered: str, platform: str) -> str:
    """Words a reader sees, for the identical-text contract."""
    if platform == "telegram":
        text = re.sub(r'<a href="[^"]*">', "", rendered)
        text = text.replace("</a>", "")
        return _html.unescape(text)
    return re.sub(r"\\([\\`*_~|])", r"\1", rendered)


def platform_text(text: str, platform: str) -> str:
    """Per-platform rendering of ONE canonical caption. Visible
    text is identical character-for-character (round 5);
    only markup/preview behaviour differs."""
    if platform == "telegram":
        return render_telegram(text)
    if platform == "discord":
        return render_discord(text)
    return text


# ------------------------------------------------- book page alive check
# Before posting, the specific book page must prove it is the
# right page, not just return HTTP 200 (an SPA fallback can 200
# the homepage for a dead slug): final URL after redirects still
# /books/<slug> AND the page <title>/<h1> names the registry
# title. 404/410/wrong page = "dead" (skip candidate, never
# degrade to a generic link); timeout/429/5xx = "unverifiable"
# (do not post that candidate). Verdicts are cached (alive 6h,
# dead 1h; unverifiable never cached).

def real_book_page_fetch(url: str, timeout: float = 15) -> tuple[int, str, str]:
    """(status, final_url, page_title_or_h1). Raises on
    timeout/DNS/connection errors (treated unverifiable)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": BROWSER_UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, final_url = resp.status, resp.geturl()
            raw = resp.read(262144).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, url, ""
    match = re.search(r"<title[^>]*>(.*?)</title>", raw,
                      re.IGNORECASE | re.DOTALL)
    title = match.group(1) if match else ""
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", raw,
                   re.IGNORECASE | re.DOTALL)
    if h1:
        title += " " + re.sub(r"<[^>]+>", " ", h1.group(1))
    return status, final_url, title


class BookPageChecker:
    """Callable(book_id|None) -> 'alive'|'dead'|'unverifiable'.
    book_id None checks the /books library index. Fetcher and
    clock are injectable for tests; no network in tests."""

    def __init__(self, fetcher=real_book_page_fetch,
                 clock=time.monotonic, budget=None):
        self.fetcher = fetcher
        self.clock = clock
        self.budget = budget
        self.cache: dict[str, tuple[float, str]] = {}

    def __call__(self, book_id: str | None) -> str:
        key = book_id or "__library__"
        cached = self.cache.get(key)
        if cached and self.clock() < cached[0]:
            return cached[1]
        verdict = self._check(book_id)
        ttl = {"alive": 6 * 3600, "dead": 3600}.get(verdict)
        if ttl:
            self.cache[key] = (self.clock() + ttl, verdict)
        return verdict

    def _check(self, book_id: str | None) -> str:
        if book_id is None:
            url, want_path = BOOKS_INDEX_URL, "/books"
            # Live-verified 2026-12-13: title "All Ebooks — The
            # Kalanne Library". Content, not just path, must match.
            want_title = "kalanne library"
        else:
            book = book_for_id(book_id)
            if book is None or book["status"] != "active":
                return "dead"
            url = book_page_url(book)
            want_path = f"/books/{book['slug']}"
            want_title = _normalize_title(book["title"])
        timeout = (self.budget.timeout_for(15)
                   if self.budget is not None else 15)
        if timeout <= 0:
            return "unverifiable"  # no budget left to check
        try:
            status, final_url, page_title = call_with_timeout(
                self.fetcher, (url,), timeout)
        except Exception:
            return "unverifiable"  # timeout/DNS: do not post it
        if status in (404, 410):
            return "dead"
        if status != 200:
            return "unverifiable"  # 429/5xx/403: not proven
        # Final URL is locked: https + exact host + exact path.
        # An off-domain/http redirect is dead even with a 200.
        final = urllib.parse.urlsplit(final_url)
        try:
            port = final.port
        except ValueError:
            port = -1
        if final.scheme != "https" \
                or (final.hostname or "").lower() != "www.kalannestudio.com" \
                or port is not None or final.username or final.password:
            return "dead"
        if final.path.rstrip("/") != want_path:
            return "dead"  # redirected to homepage / wrong book
        # Title must match on word boundaries: "Not Quietly Rich"
        # or "Quietly Richer" is not this book's page.
        normalized = _normalize_title(page_title)
        if want_title and not re.search(
                r"(?:^| )" + re.escape(want_title) + r"(?: |$)",
                normalized):
            return "dead"
        if want_title and re.search(
                r"(?:^| )(?:not|no) " + re.escape(want_title)
                + r"(?: |$)", normalized):
            return "dead"
        return "alive"


VERDICT_PASS, VERDICT_DEAD, VERDICT_UNKNOWN = "alive", "dead", "unverifiable"
# PASS/DEAD/UNKNOWN contract: 403/429/5xx/timeout = UNKNOWN
# (retry with backoff, keep the slot, alert) — never DEAD.

_default_book_checker = BookPageChecker()


def check_book_page(book_id: str | None,
                    checker=None) -> str:
    return (checker or _default_book_checker)(book_id)


# ------------------------------------------------------------- selection

def live_partial_item_ids(state: dict) -> set[str]:
    """Items with a partial delivery still alive — any kind, any
    date. They are excluded from every selection until the
    delivery completes or is abandoned."""
    return {d["item_id"] for d in state.get("deliveries", [])
            if d.get("status") in ("partial", "deferred")}


def delivered_on(state: dict, day: date) -> set[str]:
    """Items already delivered on this scheduled Chicago date,
    abandoned included (an abandoned item is not re-selected the
    same day)."""
    return {d["item_id"] for d in state.get("deliveries", [])
            if d.get("date") == day.isoformat()
            and not d.get("test")}


def last_posted_dates(state: dict) -> dict[str, date]:
    out: dict[str, date] = {}
    for entry in state.get("posted", []):
        try:
            d = date.fromisoformat(entry["date"])
        except (KeyError, ValueError):
            continue
        if entry["id"] not in out or d > out[entry["id"]]:
            out[entry["id"]] = d
    for delivery in state.get("deliveries", []):
        if delivery.get("kind") != "book":
            continue
        if not delivery_complete(delivery):
            continue
        try:
            d = date.fromisoformat(delivery["date"])
        except (KeyError, ValueError):
            continue
        item_id = delivery["item_id"]
        if item_id not in out or d > out[item_id]:
            out[item_id] = d
    return out


# ------------------------------------------------------- book cooldown
# One book, at most once a day across poster + Book Reel +
# paired music; no two consecutive slots with the same book;
# at least 3 days between exposures of the same book and at
# most 2 exposures in a rolling 7 days — the last two are
# ordering tiers, relaxed only when no compliant candidate
# exists (logged as a cooldown exception at pick time).

BOOK_MIN_GAP_DAYS = 3
BOOK_WEEKLY_CAP = 2
_SLUG_IN_TEXT_RE = re.compile(
    r"https://www\.kalannestudio\.com/books/([a-z0-9-]+)")


def delivery_book_id(delivery: dict) -> str | None:
    if delivery.get("book_id"):
        return delivery["book_id"]
    match = _SLUG_IN_TEXT_RE.search(delivery.get("text") or "")
    if match:
        for book in BOOKS_BY_ID.values():
            if book["slug"] == match.group(1):
                return book["book_id"]
    return None


def book_exposure_dates(state: dict) -> dict[str, list[date]]:
    out: dict[str, list[date]] = {}
    for delivery in state.get("deliveries", []):
        if delivery.get("test"):
            continue
        book_id = delivery_book_id(delivery)
        if not book_id:
            continue
        try:
            day = date.fromisoformat(delivery["date"])
        except (KeyError, ValueError):
            continue
        out.setdefault(book_id, []).append(day)
    return out


def book_cooldown_tier(state: dict, book_id: str | None,
                       today: date, slot: int | None = None) -> int:
    """0 compliant, 1 exception-only (gap/weekly cap),
    2 hard-blocked today (already exposed today, or the
    immediately previous slot today used the same book)."""
    if not book_id:
        return 0
    exposures = book_exposure_dates(state).get(book_id, [])
    if today in exposures:
        return 2
    if slot and slot > 1:
        for delivery in state.get("deliveries", []):
            if delivery.get("test"):
                continue
            if delivery.get("date") == today.isoformat() \
                    and delivery.get("slot") == slot - 1 \
                    and delivery_book_id(delivery) == book_id:
                return 2
    past = [d for d in exposures if d < today]
    if past and (today - max(past)).days < BOOK_MIN_GAP_DAYS:
        return 1
    week = [d for d in past if (today - d).days <= 7]
    if len(week) >= BOOK_WEEKLY_CAP:
        return 1
    return 0


MIN_POSTER_BODY_CHARS = 120


def poster_body_len(item: dict, slot: int | None = None) -> int:
    body = item.get("story") if slot == 4 and item.get("story") \
        else item.get("text") or item.get("story") or ""
    return len(_clean_book_body(body))


def select_book_candidates(items: list[dict], state: dict, slot: int,
                           today: date) -> list[dict]:
    """Eligible book posters in posting order: active registry
    book only (held lottery/gambling books excluded), no repeat
    within 30 days first (slot-tagged first), never delivered/
    abandoned today, never a live partial; then oldest-posted
    eligible items as fallback order."""
    posted = last_posted_dates(state)
    blocked = delivered_on(state, today) | live_partial_item_ids(state)
    pool = [it for it in items
            if it["id"] not in blocked
            and book_url_for_item(it) is not None]
    window = repeat_window_days(len(pool), posts_per_week=21)
    cutoff = today - timedelta(days=window)
    fresh = [it for it in pool
             if posted.get(it["id"], date.min) < cutoff]
    # Opening style per book slot from bank types: slot 2
    # lesson/question, slot 4 story, slot 5 proverb/quote.
    type_rank = {2: ("lesson", "quote", "proverb"),
                 4: ("story", "lesson", "proverb"),
                 5: ("proverb", "verified-quote", "quote")}.get(
                     slot, ())
    def style_key(it):
        kind = "story" if it.get("story") else it.get("type")
        return type_rank.index(kind) if kind in type_rank else 9
    fresh = sorted(fresh, key=style_key)
    ordered = [it for it in fresh if it.get("slot") == slot] + \
        [it for it in fresh if it.get("slot") != slot]
    fresh_ids = {id(it) for it in fresh}
    rest = [it for it in pool if id(it) not in fresh_ids]
    rest.sort(key=lambda it: (posted.get(it["id"], date.min),
                              items.index(it)))
    ranked = ordered + rest
    # Cooldown: hard-blocked books (exposed today / previous
    # slot) drop out entirely; exception-tier books rank last.
    tiered = []
    for it in ranked:
        book = book_for_title(it.get("book_title"))
        tier = book_cooldown_tier(
            state, book["book_id"] if book else None, today, slot)
        if tier < 2:
            # Thick posters first (round 6): bodies under the
            # minimum rank behind fuller ones, never excluded.
            thin = 0 if poster_body_len(it, slot) >= \
                MIN_POSTER_BODY_CHARS else 1
            tiered.append(((tier, thin), it))
    tiered.sort(key=lambda pair: pair[0])  # stable within tier
    return [it for _tier, it in tiered]


def select_book_item(items: list[dict], state: dict, slot: int,
                     today: date) -> dict | None:
    candidates = select_book_candidates(items, state, slot, today)
    return candidates[0] if candidates else None


# -------------------------------------------------------- delivery ledger

def delivery_complete(delivery: dict) -> bool:
    return all(delivery["destinations"].get(name, {}).get("status") == "sent"
               for name in DESTINATIONS)


def delivery_key(day: date, slot: int, kind: str, item_id: str) -> str:
    return f"{day.isoformat()}:slot{slot}:{kind}:{item_id}"


def find_delivery(state: dict, key: str) -> dict | None:
    for delivery in state.get("deliveries", []):
        if delivery.get("key") == key:
            return delivery
    return None


def find_slot_delivery(state: dict, day: date, slot: int) -> dict | None:
    """Any delivery already occupying this scheduled date + slot,
    abandoned/deferred included — an abandoned slot is not
    re-posted. Test deliveries never occupy a scheduled slot."""
    for delivery in state.get("deliveries", []):
        if delivery.get("test"):
            continue
        if (delivery.get("date") == day.isoformat()
                and delivery.get("slot") == slot):
            return delivery
    return None


def new_deliveries_today(state: dict, day: date) -> int:
    """New deliveries on the scheduled date, abandoned included:
    abandoning does not free cap room for a sixth post."""
    return sum(1 for d in state.get("deliveries", [])
               if d.get("date") == day.isoformat()
               and not d.get("test"))


def _blank_destination() -> dict:
    return {"status": "pending", "attempts": 0, "at": None,
            "error": None, "parts": {"sent": []}}


def create_delivery(state: dict, *, day: date, slot: int, kind: str,
                    item_id: str, text: str, now: datetime,
                    lang: str | None = None,
                    fallback_for: str | None = None,
                    scheduled_for: datetime | None = None,
                    delay_minutes: int = 0,
                    book_id: str | None = None,
                    test: bool = False,
                    lost_slot_recovered: bool = False,
                    resume_at: datetime | None = None,
                    defer_reason: str | None = None) -> dict:
    delivery = {
        "key": (f"{day.isoformat()}:test:{kind}:{item_id}"
                if test else delivery_key(day, slot, kind, item_id)),
        "date": day.isoformat(),
        "slot": slot,
        "kind": kind,
        "item_id": item_id,
        "lang": lang,
        "text": text,
        "text_hash": text_hash(text),
        "fallback_for": fallback_for,
        "book_id": book_id,
        "test": test,
        "lost_slot_recovered": lost_slot_recovered,
        "resume_at": (resume_at.isoformat(timespec="seconds")
                      if resume_at else None),
        "defer_reason": defer_reason,
        "status": "deferred" if resume_at else "partial",
        "scheduled_for": (scheduled_for or now).isoformat(
            timespec="seconds"),
        "delay_minutes": delay_minutes,
        "created_at": now.isoformat(timespec="seconds"),
        "updated_at": now.isoformat(timespec="seconds"),
        "destinations": {name: _blank_destination()
                         for name in DESTINATIONS},
    }
    state.setdefault("deliveries", []).append(delivery)
    return delivery


def _record_legacy(state: dict, delivery: dict) -> None:
    """Append to the legacy arrays once, when a delivery completes,
    so the old code (rollback) keeps its no-repeat memory."""
    if delivery.get("legacy_recorded"):
        return
    entry = {"id": delivery["item_id"], "date": delivery["date"],
             "destinations": list(DESTINATIONS)}
    if delivery["kind"] == "book":
        state.setdefault("posted", []).append(entry)
    else:
        state.setdefault("videos_posted", []).append(entry)
    delivery["legacy_recorded"] = True


_SENDER_ARITY: dict[int, int] = {}


def _sender_arity(sender) -> int:
    key = id(sender)
    if key not in _SENDER_ARITY:
        try:
            params = inspect.signature(sender).parameters.values()
            _SENDER_ARITY[key] = sum(
                1 for param in params
                if param.kind in (param.POSITIONAL_ONLY,
                                  param.POSITIONAL_OR_KEYWORD))
        except (TypeError, ValueError):
            _SENDER_ARITY[key] = 4
    return _SENDER_ARITY[key]


def _send_block(state: dict, delivery: dict,
                now: datetime) -> str | None:
    """Deadline / VI cutoff / dead-hour judged before EACH
    destination send (round 8): a slow first destination must
    not let the second start past 23:00, past the VI cutoff,
    or inside dead hours. Returns 'abandoned'|'deferred'|None
    after recording the outcome + alert."""
    if delivery.get("test"):
        return None
    try:
        sched_day = date.fromisoformat(delivery["date"])
    except (KeyError, ValueError):
        sched_day = now.date()
    if delivery.get("slot") == 1 and \
            enforce_vi_cutoff(state, sched_day, now):
        return "abandoned"
    if now >= day_deadline(sched_day):
        abandon_delivery(
            state, delivery, now,
            "at/past 23:00 Chicago deadline before destination "
            "send")
        return "abandoned"
    deferral = dead_hour_deferral(
        delivery.get("kind") or "book",
        delivery.get("lang") or "en", now)
    if deferral:
        resume_at, reason = deferral
        if resume_at >= day_deadline(sched_day):
            abandon_delivery(
                state, delivery, now,
                f"dead-hour resume {resume_at.isoformat()} "
                f"at/past 23:00 deadline ({reason})")
            return "abandoned"
        delivery["status"] = "deferred"
        delivery["resume_at"] = resume_at.isoformat(
            timespec="seconds")
        delivery["defer_reason"] = reason
        delivery["updated_at"] = now.isoformat(timespec="seconds")
        return "deferred"
    return None


def attempt_delivery(state: dict, delivery: dict, senders: dict,
                     image_path: str | None, now: datetime,
                     on_update=None, now_provider=None,
                     budget: JobBudget | None = None) -> bool:
    """Send to each destination not yet sent. The exact same text
    object goes to both. Per-part progress is kept in the ledger
    (destinations[name].parts.sent) and persisted after every
    part, so a retry resumes instead of duplicating. 'Now' is
    recomputed before each destination send (round 7) so the
    ledger timestamp is the real send moment; an exhausted job
    budget stops before starting another destination. Returns
    True when complete."""
    budget = job_budget(budget)
    for name in DESTINATIONS:
        dest = delivery["destinations"][name]
        if dest["status"] in ("sent", "possibly_sent"):
            # possibly_sent: an earlier send may already be
            # live; never resend that destination.
            continue
        if dest["attempts"] >= MAX_ATTEMPTS:
            print(f"{name}: attempts exhausted ({MAX_ATTEMPTS}); "
                  f"not retrying")
            continue
        now = refresh_now(now, now_provider)
        blocked = _send_block(state, delivery, now)
        if blocked:
            if on_update:
                on_update()
            break
        if budget.expired(reserve=30.0) \
                and not delivery.get("test"):
            print_annotation(
                "warning", "auto-poster job budget",
                f"{delivery['key']}: job budget exhausted before "
                f"{name}; deferring to the next run")
            if not any(delivery["destinations"][n]["status"]
                       == "sent" for n in DESTINATIONS):
                resume_at = now + timedelta(minutes=15)
                try:
                    sched_day = date.fromisoformat(
                        delivery["date"])
                except (KeyError, ValueError):
                    sched_day = now.date()
                if resume_at >= day_deadline(sched_day):
                    abandon_delivery(
                        state, delivery, now,
                        "job-budget resume at/past 23:00 "
                        "deadline")
                else:
                    delivery["status"] = "deferred"
                    delivery["resume_at"] = resume_at.isoformat(
                        timespec="seconds")
                    delivery["defer_reason"] = "job_budget"
            delivery["updated_at"] = now.isoformat(
                timespec="seconds")
            if on_update:
                on_update()
            break
        dest.setdefault("parts", {"sent": []})
        dest["attempts"] += 1
        dest["at"] = now.isoformat(timespec="seconds")

        def progress(dest=dest):
            moment = refresh_now(now, now_provider)
            delivery["updated_at"] = moment.isoformat(
                timespec="seconds")
            if on_update:
                on_update()

        # Signature is inspected ONCE (cached): a TypeError raised
        # INSIDE a sender is a sender failure, never a reason to
        # re-call it with fewer args (that could double-send).
        try:
            if _sender_arity(senders[name]) >= 4:
                result = senders[name](delivery["text"], image_path,
                                       dest["parts"], progress)
            else:
                result = senders[name](delivery["text"], image_path)
            ok, err = result[0], result[1]
            if len(result) > 2 and result[2]:
                dest["parts"].setdefault("message_ids", {})[
                    "delivery"] = result[2]
        except Exception as exc:  # sender bug/network: record
            ok, err = False, f"{type(exc).__name__}: {exc}"
        if ok:
            dest["status"] = "sent"
        elif str(err).startswith("POSSIBLY_SENT"):
            dest["status"] = "possibly_sent"
            state.setdefault("possibly_sent", []).append(
                {"key": delivery.get("key"), "destination": name,
                 "at": now_chicago(now).isoformat(
                     timespec="seconds"),
                 "error": sanitize_error(err)})
            record_alert(
                state, now, "possibly_sent",
                f"{delivery.get('key')} {name}: send outcome "
                f"unknown, may already be live; NOT retried, "
                f"needs manual channel check")
        else:
            dest["status"] = "failed"
        dest["error"] = None if ok else sanitize_error(err)
        now = refresh_now(now, now_provider)
        delivery["updated_at"] = now.isoformat(timespec="seconds")
        print(f"{name}: {'OK' if ok else 'FAILED — ' + str(dest['error'])}")
        if on_update:
            on_update()
    if delivery_complete(delivery):
        delivery["status"] = "complete"
        _record_legacy(state, delivery)
        if not delivery.get("test") and delivery.get("slot"):
            tg_ids = (delivery["destinations"].get("telegram", {})
                      .get("parts", {}).get("message_ids", {}))
            record_sent_log(
                state,
                f"main:{delivery.get('date')}"
                f":slot{delivery.get('slot')}",
                next(iter(tg_ids.values()), None), now)
        if on_update:
            on_update()
        return True
    if delivery.get("status") not in ("abandoned", "deferred"):
        statuses = {delivery["destinations"][n]["status"]
                    for n in DESTINATIONS}
        # All destinations resolved but one is ambiguous:
        # terminal possibly_sent, never retried as partial.
        delivery["status"] = (
            "possibly_sent"
            if statuses <= {"sent", "possibly_sent"}
            and "possibly_sent" in statuses else "partial")
    return False


def abandon_delivery(state: dict, delivery: dict, now: datetime,
                     reason: str) -> None:
    """Abandon + alert immediately; never defer past the day."""
    delivery["status"] = "abandoned"
    delivery["resume_at"] = None
    delivery["defer_reason"] = reason
    delivery["updated_at"] = now.isoformat(timespec="seconds")
    record_alert(state, now, "deadline_missed",
                 f"{delivery['key']} abandoned: {reason}; "
                 f"not recovered next day")


def mark_lost_slot(state: dict, day: date, slot: int,
                   now: datetime, reason: str) -> bool:
    """Record a lost slot + alert ONCE (round 7). Returns True
    only when newly marked, so repeated cron runs stay quiet."""
    key = f"{day.isoformat()}:slot{slot}"
    recorded = {entry.get("key")
                for entry in state.setdefault("lost_slots", [])
                if isinstance(entry, dict)}
    if key in recorded:
        return False
    state["lost_slots"].append(
        {"key": key, "date": day.isoformat(), "slot": slot,
         "reason": reason,
         "marked_at": now_chicago(now).isoformat(
             timespec="seconds")})
    record_alert(state, now, "lost_slot",
                 f"{key} lost: {reason}; not recovered")
    return True


def vi_cutoff_passed(day: date, now: datetime) -> bool:
    return now_chicago(now) > vi_cutoff(day)


def enforce_vi_cutoff(state: dict, day: date,
                      now: datetime) -> bool:
    """Deterministic Vietnamese cutoff (round 7): past
    11:00 CST an incomplete slot 1 is lost + alerted once and
    never revived — no late VI post, no poster fallback.
    Returns True when newly marked/abandoned."""
    now = now_chicago(now)
    if not vi_cutoff_passed(day, now):
        return False
    if 1 not in eligible_slots(state, day):
        return False
    delivery = find_slot_delivery(state, day, 1)
    if delivery is not None and delivery_complete(delivery):
        return False
    newly = mark_lost_slot(
        state, day, 1, now,
        "Vietnamese slot incomplete past 11:00 CST cutoff")
    if delivery is not None \
            and delivery.get("status") != "abandoned":
        delivery["status"] = "abandoned"
        delivery["resume_at"] = None
        delivery["defer_reason"] = "vi_cutoff_1100_cst"
        delivery["updated_at"] = now.isoformat(timespec="seconds")
        return True
    return newly


def retry_partials(state: dict, senders: dict, now: datetime,
                   image_resolver=None, on_update=None,
                   exclude_key: str | None = None,
                   sleeper=time.sleep,
                   budget_seconds: float | None = None,
                   budget: JobBudget | None = None,
                   now_provider=None) -> dict:
    """Complete partial deliveries first. Younger than 24h and
    attempts < 3: send only to the missing destination. Older or
    exhausted: mark abandoned and report it as an error. A
    resolver/render failure degrades that delivery to text-only
    and never blocks the other partials."""
    result = {"completed": [], "still_partial": [], "abandoned": [],
              "skipped_cap": [], "deferred_budget": []}
    budget = job_budget(budget, budget_seconds)
    for delivery in state.get("deliveries", []):
        now = refresh_now(now, now_provider)
        if delivery.get("key") == exclude_key:
            continue  # excluded work stays untouched (round 9)
        if delivery.get("status") == "deferred":
            resume = delivery.get("resume_at")
            try:
                resume_at = datetime.fromisoformat(resume) if resume \
                    else now
            except ValueError:
                resume_at = now
            if resume_at.tzinfo is None:
                resume_at = resume_at.replace(tzinfo=CHICAGO)
            # A resume at/past 23:00 can never start: abandon +
            # alert NOW, not when the resume time arrives
            # (round 8).
            try:
                sched_day = date.fromisoformat(delivery["date"])
            except (KeyError, ValueError):
                sched_day = now.date()
            if not delivery.get("test") and \
                    now_chicago(resume_at) >= day_deadline(sched_day):
                abandon_delivery(
                    state, delivery, now,
                    f"deferred resume {resume} at/past 23:00 "
                    f"deadline ({delivery.get('defer_reason')})")
                result["abandoned"].append(delivery["key"])
                if on_update:
                    on_update()
                continue
            if now < resume_at:
                continue  # dead-hour deferral: waiting, not failed
            delivery["status"] = "partial"
            delivery["resume_outcome"] = "resumed_attempting"
            print(f"Deferred delivery {delivery['key']} is due "
                  f"({delivery.get('defer_reason')}); sending now.")
        if delivery.get("status") != "partial":
            continue
        if delivery.get("key") == exclude_key:
            continue
        try:
            created = datetime.fromisoformat(
                delivery.get("resume_at") or delivery["created_at"])
        except (KeyError, ValueError):
            created = now
        if created.tzinfo is None:
            created = created.replace(tzinfo=CHICAGO)
        missing = [n for n in DESTINATIONS
                   if delivery["destinations"][n]["status"]
                   not in ("sent", "possibly_sent")]
        exhausted = any(delivery["destinations"][n]["attempts"] >= MAX_ATTEMPTS
                        for n in missing)
        if now - created >= RETRY_WINDOW or exhausted:
            delivery["status"] = "abandoned"
            delivery["updated_at"] = now.isoformat(timespec="seconds")
            print(f"ERROR: delivery {delivery['key']} abandoned "
                  f"(age {now - created}, attempts "
                  f"{[delivery['destinations'][n]['attempts'] for n in missing]}); "
                  f"missing: {', '.join(missing)}", file=sys.stderr)
            result["abandoned"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        image_path = None
        if image_resolver:
            try:
                image_path = image_resolver(delivery)
            except Exception as exc:
                print(f"image resolve failed for {delivery['key']} "
                      f"({sanitize_error(exc)}); retrying text-only")
                image_path = None
        # Deadline + dead-hour are judged at the ACTUAL send
        # moment on every path (retry included).
        try:
            sched_day = date.fromisoformat(delivery["date"])
        except (KeyError, ValueError):
            sched_day = now.date()
        if delivery.get("slot") == 1 and not delivery.get("test") \
                and enforce_vi_cutoff(state, sched_day, now):
            result["abandoned"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        if now >= day_deadline(sched_day) and not delivery.get("test"):
            delivery["status"] = "abandoned"
            record_alert(state, now, "deadline_missed",
                         f"{delivery['key']} not complete by 23:00 "
                         f"Chicago deadline; abandoned, not "
                         f"recovered next day")
            result["abandoned"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        deferral = dead_hour_deferral(
            delivery.get("kind") or "book",
            delivery.get("lang") or "en", now)
        if deferral and not delivery.get("test"):
            resume_at, reason = deferral
            if resume_at >= day_deadline(sched_day):
                abandon_delivery(
                    state, delivery, now,
                    f"resume {resume_at.isoformat()} at/past 23:00 "
                    f"deadline ({reason})")
                result["abandoned"].append(delivery["key"])
            else:
                delivery["status"] = "deferred"
                delivery["resume_at"] = resume_at.isoformat(
                    timespec="seconds")
                delivery["defer_reason"] = reason
            if on_update:
                on_update()
            continue
        # Actual-day cap: a never-sent delivery landing today
        # would be a sixth real post; abandon + alert instead.
        if not delivery.get("test") and not any(
                delivery["destinations"][n]["status"] == "sent"
                for n in DESTINATIONS) and actual_sends_on(
                state, now.date()) >= MAX_NEW_DELIVERIES_PER_DAY:
            abandon_delivery(state, delivery, now,
                             "actual-day cap 5 already reached")
            result["skipped_cap"].append(delivery["key"])
            result["abandoned"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        print(f"Retrying partial delivery {delivery['key']} "
              f"(missing: {', '.join(missing)})")
        # A retry that sends NEW content to a destination counts
        # toward that destination's anti-bunching rhythm.
        wait = 0 if delivery.get("test") else gap_wait_seconds(
            state, now, destinations=tuple(missing),
            exclude_key=delivery.get("key"))
        # Sleep draws from the SAME total job deadline as the
        # network/commit work already done (round 7).
        sleep_budget = min(MAX_WAIT_SECONDS,
                           max(budget.remaining(), 0))
        if wait > sleep_budget:
            # Timeout/job budget: defer with resume_at instead
            # of sleeping; reconcile drives it when due. A
            # resume past 23:00 abandons + alerts immediately.
            resume_at = now + timedelta(seconds=wait)
            if not delivery.get("test") and \
                    resume_at >= day_deadline(sched_day):
                abandon_delivery(
                    state, delivery, now,
                    f"anti-bunch resume {resume_at.isoformat()} "
                    f"past 23:00 deadline")
                result["abandoned"].append(delivery["key"])
            else:
                delivery["status"] = "deferred"
                delivery["resume_at"] = resume_at.isoformat(
                    timespec="seconds")
                delivery["defer_reason"] = "anti_bunch_budget"
                result["deferred_budget"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        now, _ = (now, 0) if wait <= 0 else wait_for_gap(
            state, now, sleeper=sleeper,
            destinations=tuple(missing),
                              exclude_key=delivery.get("key"),
                              now_provider=now_provider,
                              budget=budget)
        now = refresh_now(now, now_provider)
        if not delivery.get("test") and (
                now >= day_deadline(sched_day)
                or (delivery.get("slot") == 1
                    and enforce_vi_cutoff(state, sched_day, now))):
            if delivery.get("status") != "abandoned":
                abandon_delivery(state, delivery, now,
                                 "at/past 23:00 deadline at "
                                 "actual send moment")
            result["abandoned"].append(delivery["key"])
            if on_update:
                on_update()
            continue
        if attempt_delivery(state, delivery, senders, image_path, now,
                            on_update=on_update,
                            now_provider=now_provider,
                            budget=budget):
            result["completed"].append(delivery["key"])
            if delivery.get("resume_outcome"):
                delivery["resume_outcome"] = "resumed_sent"
                print(f"Deferred delivery {delivery['key']} "
                      f"resumed and sent.")
        else:
            result["still_partial"].append(delivery["key"])
            if delivery.get("resume_outcome"):
                delivery["resume_outcome"] = (
                    "resumed_possibly_sent"
                    if delivery.get("status") == "possibly_sent"
                    else "resume_failed")
                print(f"Deferred delivery {delivery['key']} "
                      f"resume outcome: "
                      f"{delivery['resume_outcome']}.")
    return result


def attempt_existing_delivery(state: dict, delivery: dict,
                              senders: dict, image_path,
                              now: datetime, *, on_update=None,
                              sleeper=time.sleep,
                              test_post: bool = False,
                              now_provider=None,
                              budget: JobBudget | None = None) -> str:
    """Send an existing due delivery through EVERY guard
    (round 6): 23:00 deadline, dead-hour, actual-day cap and
    the 60-minute anti-bunch gap. Returns 'complete' |
    'partial' | 'deferred' | 'abandoned' | 'waiting'.
    resume_at at/past the deadline abandons + alerts at once.
    Starts are strictly before 23:00 (round 7)."""
    now = refresh_now(now, now_provider)
    budget = job_budget(budget)
    if delivery_complete(delivery):
        return "complete"
    if delivery.get("status") == "abandoned":
        return "abandoned"
    if delivery.get("status") == "possibly_sent":
        return "possibly_sent"  # ambiguous send: never resend
    try:
        sched_day = date.fromisoformat(delivery["date"])
    except (KeyError, ValueError):
        sched_day = now.date()
    if delivery.get("status") == "deferred" and not test_post:
        raw = delivery.get("resume_at")
        try:
            resume_at = datetime.fromisoformat(raw) if raw else now
        except ValueError:
            resume_at = now
        if now_chicago(resume_at) >= day_deadline(sched_day):
            abandon_delivery(
                state, delivery, now,
                f"resume {raw} past 23:00 deadline "
                f"({delivery.get('defer_reason')})")
            if on_update:
                on_update()
            return "abandoned"
        if now < now_chicago(resume_at):
            return "waiting"
        # Due (round 9): a manual/main run on this slot must
        # send it through every guard below, not wait forever.
        delivery["status"] = "partial"
        print(f"Deferred delivery {delivery['key']} is due "
              f"({delivery.get('defer_reason')}); sending now.")
    if not test_post and delivery.get("slot") == 1 \
            and enforce_vi_cutoff(state, sched_day, now):
        if on_update:
            on_update()
        return "abandoned"
    if not test_post and now >= day_deadline(sched_day):
        abandon_delivery(state, delivery, now,
                         "at/past 23:00 Chicago deadline")
        if on_update:
            on_update()
        return "abandoned"
    deferral = None if test_post else dead_hour_deferral(
        delivery.get("kind") or "book",
        delivery.get("lang") or "en", now)
    if deferral:
        resume_at, reason = deferral
        if resume_at >= day_deadline(sched_day):
            abandon_delivery(
                state, delivery, now,
                f"resume {resume_at.isoformat()} past 23:00 "
                f"deadline ({reason})")
            if on_update:
                on_update()
            return "abandoned"
        delivery["status"] = "deferred"
        delivery["resume_at"] = resume_at.isoformat(
            timespec="seconds")
        delivery["defer_reason"] = reason
        if on_update:
            on_update()
        return "deferred"
    if not test_post and not any(
            delivery["destinations"][n]["status"] == "sent"
            for n in DESTINATIONS) and actual_sends_on(
            state, now.date()) >= MAX_NEW_DELIVERIES_PER_DAY:
        abandon_delivery(state, delivery, now,
                         "actual-day cap 5 already reached")
        if on_update:
            on_update()
        return "abandoned"
    missing = tuple(n for n in DESTINATIONS
                    if delivery["destinations"][n]["status"]
                    != "sent")
    wait = 0 if test_post else gap_wait_seconds(
        state, now, destinations=missing,
        exclude_key=delivery.get("key"))
    if wait > min(MAX_WAIT_SECONDS, max(budget.remaining(), 0)):
        resume_at = now + timedelta(seconds=wait)
        if not test_post and resume_at >= day_deadline(sched_day):
            abandon_delivery(
                state, delivery, now,
                f"anti-bunch resume {resume_at.isoformat()} "
                f"past 23:00 deadline")
            if on_update:
                on_update()
            return "abandoned"
        delivery["status"] = "deferred"
        delivery["resume_at"] = resume_at.isoformat(
            timespec="seconds")
        delivery["defer_reason"] = "anti_bunch_budget"
        if on_update:
            on_update()
        return "deferred"
    if wait > 0:
        now, _ = wait_for_gap(state, now, sleeper=sleeper,
                              destinations=missing,
                              exclude_key=delivery.get("key"),
                              now_provider=now_provider,
                              budget=budget)
        now = refresh_now(now, now_provider)
        if not test_post and delivery.get("slot") == 1 \
                and enforce_vi_cutoff(state, sched_day, now):
            if on_update:
                on_update()
            return "abandoned"
        if not test_post and now >= day_deadline(sched_day):
            abandon_delivery(state, delivery, now,
                             "gap wait crossed 23:00 deadline")
            if on_update:
                on_update()
            return "abandoned"
    delivery["status"] = "partial"
    delivery["resume_at"] = None
    if callable(image_path):
        image_path = image_path()
    now = refresh_now(now, now_provider)
    ok = attempt_delivery(state, delivery, senders, image_path,
                          now, on_update=on_update,
                          now_provider=now_provider, budget=budget)
    if on_update:
        on_update()
    return "complete" if ok else (
        "deferred" if delivery.get("status") == "deferred"
        else "partial")


# ---------------------------------------------------------- anti-bunching

def last_sent_at(state: dict, destination: str,
                 exclude_key: str | None = None) -> datetime | None:
    """Last actual send time to ONE destination (its ledger
    timestamp), the anti-bunching anchor for that platform."""
    latest = None
    for delivery in state.get("deliveries", []):
        if delivery.get("key") == exclude_key:
            continue
        dest = (delivery.get("destinations") or {}).get(destination) \
            or {}
        if dest.get("status") != "sent" or not dest.get("at"):
            continue
        try:
            moment = datetime.fromisoformat(dest["at"])
        except ValueError:
            continue
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=CHICAGO)
        if latest is None or moment > latest:
            latest = moment
    return latest


def last_delivery_activity(state: dict) -> datetime | None:
    """Most recent send to any destination (fallback anchor)."""
    moments = [last_sent_at(state, name) for name in DESTINATIONS]
    moments = [m for m in moments if m is not None]
    return max(moments) if moments else None


MAX_WAIT_SECONDS = 600  # job timeout budget: defer, don't sleep


def gap_wait_seconds(state: dict, now: datetime,
                     destinations: tuple = DESTINATIONS,
                     exclude_key: str | None = None) -> float:
    wait = 0.0
    for name in destinations:
        last = last_sent_at(state, name, exclude_key=exclude_key)
        if last is not None:
            wait = max(wait, (last + MIN_GAP - now).total_seconds())
    return max(wait, 0.0)


def wait_for_gap(state: dict, now: datetime, sleeper=time.sleep,
                 min_gap: timedelta = MIN_GAP,
                 destinations: tuple = DESTINATIONS,
                 exclude_key: str | None = None,
                 now_provider=None,
                 budget: JobBudget | None = None,
                 ) -> tuple[datetime, float]:
    """Wait (holding the workflow concurrency group) until at
    least min_gap after the last send to EACH destination that
    is about to receive new content. The sleep draws from the
    total job budget and 'now' is recomputed afterwards
    (round 7); dry-runs never call this."""
    budget = job_budget(budget)
    total = 0.0
    while True:
        now = refresh_now(now, now_provider)
        wait = gap_wait_seconds(state, now,
                                destinations=destinations,
                                exclude_key=exclude_key)
        # gap_wait_seconds uses MIN_GAP; honor a custom min_gap.
        if min_gap != MIN_GAP:
            wait = 0.0
            for name in destinations:
                last = last_sent_at(state, name,
                                    exclude_key=exclude_key)
                if last is not None:
                    wait = max(wait, (last + min_gap
                                      - now).total_seconds())
            wait = max(wait, 0.0)
        if wait <= 0:
            return now, total
        # Hard cap (run 73 hung 59m): if the gap exceeds the
        # sleep budget, do NOT sleep at all — caller defers.
        # Budget may be infinite (deadline env missing), so
        # MAX_WAIT_SECONDS must bind on its own, and keep a
        # 30s reserve for send/state-save before deadline.
        if wait > MAX_WAIT_SECONDS or total >= MAX_WAIT_SECONDS:
            return now, total
        sleep_for = min(wait, MAX_WAIT_SECONDS - total,
                        max(budget.remaining() - 30.0, 0.0)
                        if budget.remaining() != float("inf")
                        else wait)
        if sleep_for <= 0:
            return now, total
        print(f"Anti-bunching: waiting {int(sleep_for)}s so new "
              f"deliveries stay at least "
              f"{int(min_gap.total_seconds() // 60)} minutes apart "
              f"per destination.")
        before = now
        sleeper(sleep_for)
        total += sleep_for
        refreshed = refresh_now(now, now_provider)
        # Simulated clocks (injected now, fake sleeper) do not
        # advance on their own: advance by the slept amount.
        now = refreshed if refreshed > before else \
            before + timedelta(seconds=sleep_for)
        if sleep_for < wait:
            return now, total

# -------------------------------------------------------------- preflight

def normalize_webhook_url(value: str) -> str | None:
    url = (value or "").strip().strip('"').strip("'")
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    if "/api/webhooks/" not in url:
        return None
    return url


def preflight(environ: dict) -> tuple[dict | None, str | None]:
    """All three credentials present or nothing. No silent
    default channel: a missing TELEGRAM_CHANNEL is a failure."""
    token = (environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    channel = (environ.get("TELEGRAM_CHANNEL") or "").strip()
    webhook = normalize_webhook_url(environ.get("DISCORD_WEBHOOK_URL") or "")
    missing = []
    if not token:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not channel:
        missing.append("TELEGRAM_CHANNEL")
    if not webhook:
        missing.append("DISCORD_WEBHOOK_URL (valid Discord webhook)")
    if missing:
        return None, ("preflight failed, nothing sent — missing/invalid: "
                      + ", ".join(missing))
    return {"telegram_token": token, "telegram_channel": channel,
            "discord_webhook_url": webhook}, None


def _http_get_json(url: str, timeout: int = 15) -> tuple[int, dict | None]:
    req = urllib.request.Request(
        url, headers={"User-Agent": BROWSER_UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            try:
                return resp.status, json.loads(
                    resp.read().decode("utf-8", "replace"))
            except (ValueError, UnicodeDecodeError):
                return resp.status, None
    except urllib.error.HTTPError as exc:
        return exc.code, None


def live_preflight(config: dict, getter=_http_get_json,
                   budget: JobBudget | None = None) -> str | None:
    """Verify BOTH credentials are alive before sending anywhere:
    Telegram getMe + getChat, Discord webhook GET. Returns an
    error string (sanitized, no secret) or None. A dead
    credential fails the run before any partial retry, so retry
    attempts are not burned."""
    token = config["telegram_token"]
    try:
        status, payload = getter(
            TELEGRAM_API.format(token=token, method="getMe"))
    except Exception as exc:
        return (f"preflight failed, nothing sent — telegram getMe "
                f"unreachable ({sanitize_error(exc)})")
    if status != 200 or not (payload or {}).get("ok"):
        return (f"preflight failed, nothing sent — telegram getMe "
                f"HTTP {status} (bot token dead?)")
    chat = urllib.parse.quote(str(config["telegram_channel"]))
    try:
        status, payload = getter(
            TELEGRAM_API.format(token=token, method="getChat")
            + f"?chat_id={chat}")
    except Exception as exc:
        return (f"preflight failed, nothing sent — telegram getChat "
                f"unreachable ({sanitize_error(exc)})")
    if status != 200 or not (payload or {}).get("ok"):
        return (f"preflight failed, nothing sent — telegram getChat "
                f"HTTP {status} (channel unreachable for this bot?)")
    try:
        status, payload = call_with_timeout(
            getter, (config["discord_webhook_url"],),
            budget.timeout_for(15) if budget else 15)
    except Exception as exc:
        return (f"preflight failed, nothing sent — discord webhook "
                f"unreachable ({sanitize_error(exc)})")
    if status != 200 or not (payload or {}).get("id"):
        return (f"preflight failed, nothing sent — discord webhook "
                f"GET HTTP {status} (webhook dead?)")
    return None


# ---------------------------------------------------------------- senders
# Stdlib-only HTTP so tests need no third-party packages. Each
# sender takes (text, image_path|None, parts, on_progress) and
# returns (ok, error). parts["sent"] lists part keys already
# received by that destination; the sender skips them and calls
# on_progress() after each new part so the ledger persists it.

def _multipart(fields: dict, file_field: str | None,
               file_path: str | None) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{name}"\r\n\r\n{value}\r\n').encode()
    if file_field and file_path:
        mime = mimetypes.guess_type(file_path)[0] or "image/jpeg"
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="{file_field}"; '
                 f'filename="{os.path.basename(file_path)}"\r\n'
                 f"Content-Type: {mime}\r\n\r\n").encode()
        with open(file_path, "rb") as fh:
            body += fh.read()
        body += b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def _http_post(url: str, body: bytes, content_type: str,
               timeout: int = 60) -> tuple[bool, str, str | None]:
    """(ok, error, message_id|None). Telegram returns
    result.message_id; Discord with ?wait=true returns id."""
    # Full browser-like headers: Discord sits behind Cloudflare,
    # which answers bare urllib requests with 403 error 1010.
    headers = {"Content-Type": content_type,
               "User-Agent": BROWSER_UA,
               "Accept": "application/json",
               "Accept-Language": "en-US,en;q=0.9"}
    for attempt in (1, 2):
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                ok = 200 <= resp.status < 300
                message_id = None
                try:
                    payload = json.loads(
                        resp.read().decode("utf-8", "replace"))
                    if isinstance(payload, dict):
                        result = payload.get("result") or payload
                        if isinstance(result, dict) and result.get("message_id"):
                            message_id = str(result["message_id"])
                        elif payload.get("id"):
                            message_id = str(payload["id"])
                except (ValueError, UnicodeDecodeError):
                    pass
                return ok, "" if ok else f"HTTP {resp.status}", message_id
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            # Cloudflare 1010 = blocked before reaching Discord,
            # so one retry cannot double-post.
            if attempt == 1 and exc.code == 403 and "1010" in detail:
                time.sleep(5)
                continue
            return False, sanitize_error(f"HTTP {exc.code} {detail}"), None
        except Exception as exc:
            # No HTTP response: the request may already have
            # reached the server (timeout / connection reset
            # after send). Mark POSSIBLY_SENT so the caller
            # never retries or falls back into a duplicate.
            return False, sanitize_error(
                f"POSSIBLY_SENT {type(exc).__name__}: {exc}"), None


_FOOTER_BLOCK_RE = re.compile(
    r"(?:Books|Sách): [^\n]*\nYouTube: <?https://www\.youtube\.com/@leinguyenpei>?")
_UNIT_RE = re.compile(
    r"(?:Books|Sách): [^\n]*\nYouTube: <?https://www\.youtube\.com/@leinguyenpei>?"
    r"|<https?://\S+?>|https?://\S+|\s+|\S+")


def split_text(message: str, limit: int) -> list[str]:
    """Split into <=limit chunks without ever cutting a URL or
    the two-line Books/YouTube footer (both are atomic units, so
    the footer links always travel together in one chunk and a
    Short/book URL is never broken across messages)."""
    text = message.strip()
    if len(text) <= limit:
        return [text] if text else []
    chunks: list[str] = []
    current = ""
    for unit in _UNIT_RE.findall(text):
        if len(unit) > limit and (unit.startswith("http")
                                  or unit.startswith("<http")
                                  or _FOOTER_BLOCK_RE.fullmatch(unit)):
            # An atomic unit that cannot fit must fail loudly,
            # never be cut and never produce an over-limit chunk.
            raise ValueError(
                f"atomic unit of {len(unit)} chars exceeds split "
                f"limit {limit}: {unit[:60]!r}...")
        if len(unit) > limit:
            pieces = [unit[i:i + limit]
                      for i in range(0, len(unit), limit)]
        else:
            pieces = [unit]
        for piece in pieces:
            if current and len(current) + len(piece) > limit:
                chunks.append(current.rstrip())
                current = piece.lstrip() if piece.isspace() else piece
                if current.isspace():
                    current = ""
            else:
                current += piece
    if current.strip():
        chunks.append(current.strip())
    assert all(len(chunk) <= limit for chunk in chunks)
    return chunks


def _run_parts(plan: list[tuple[str, object]], parts: dict | None,
               on_progress) -> tuple[bool, str]:
    """Execute (key, send_callable) parts in order, skipping keys
    already in parts['sent']; record + persist after each part."""
    sent = parts.setdefault("sent", []) if parts is not None else []
    message_ids = parts.setdefault("message_ids", {}) \
        if parts is not None else {}
    for key, send_one in plan:
        if key in sent:
            continue
        result = send_one()
        ok, err = result[0], result[1]
        message_id = result[2] if len(result) > 2 else None
        if not ok:
            return False, err
        sent.append(key)
        if message_id:
            message_ids[key] = message_id
        if on_progress:
            on_progress()
    return True, ""


def _sender_http(budget, url, body, ctype):
    timeout = budget.timeout_for(60) if budget is not None else 60
    if timeout <= 0:
        return False, "job budget exhausted before HTTP send", None
    return _http_post(url, body, ctype, timeout=timeout)


def make_telegram_sender(token: str, channel: str, budget=None):
    def send(text: str, image_path: str | None, parts: dict | None = None,
             on_progress=None) -> tuple[bool, str]:
        plan: list[tuple[str, object]] = []
        rendered = render_telegram(text)
        is_video = bool(image_path) and image_path.lower().endswith(
            (".mp4", ".mov", ".webm"))
        media_field = "video" if is_video else "photo"
        media_method = "sendVideo" if is_video else "sendPhoto"
        if image_path and len(rendered) <= TELEGRAM_CAPTION_LIMIT:
            def photo_caption():
                body, ctype = _multipart(
                    {"chat_id": channel, "caption": rendered,
                     "parse_mode": "HTML"},
                    media_field, image_path)
                return _sender_http(budget,
                    TELEGRAM_API.format(token=token, method=media_method), body, ctype)
            plan.append(("photo_caption", photo_caption))
            return _run_parts(plan, parts, on_progress)
        if image_path:
            # Too long for a caption: photo bare, then the full
            # text in <=4096 chunks, words identical to Discord.
            def photo():
                body, ctype = _multipart({"chat_id": channel},
                                         media_field, image_path)
                return _sender_http(budget,
                    TELEGRAM_API.format(token=token, method=media_method), body, ctype)
            plan.append(("photo", photo))
        for index, chunk in enumerate(
                split_text(rendered, TELEGRAM_TEXT_LIMIT)):
            main_urls = caption_urls(text)
            def text_chunk(chunk=chunk, index=index):
                fields = {"chat_id": channel, "text": chunk,
                          "parse_mode": "HTML"}
                # Force the MAIN link's preview (Claude round 4):
                # link_preview_options pins the first URL. Poster
                # (image present) and later chunks: no preview.
                if image_path or index > 0 or not main_urls:
                    fields["link_preview_options"] = json.dumps(
                        {"is_disabled": True})
                else:
                    fields["link_preview_options"] = json.dumps({
                        "is_disabled": False, "url": main_urls[0],
                        "prefer_large_media": True,
                        "show_above_text": False})
                body, ctype = _multipart(fields, None, None)
                return _sender_http(budget,
                    TELEGRAM_API.format(token=token, method="sendMessage"), body, ctype)
            plan.append((f"text:{index}", text_chunk))
        return _run_parts(plan, parts, on_progress)
    return send


def make_discord_sender(webhook_url: str, budget=None):
    def send(text: str, image_path: str | None, parts: dict | None = None,
             on_progress=None) -> tuple[bool, str]:
        # Display-only difference: secondary links wrapped in
        # <...> so only the main link unfurls. Same words/links.
        chunks = split_text(render_discord(text),
                            DISCORD_CONTENT_LIMIT) or [""]
        wait_url = webhook_url + ("&" if "?" in webhook_url else "?") \
            + "wait=true"
        plan: list[tuple[str, object]] = []
        for index, chunk in enumerate(chunks):
            def chunk_send(index=index, chunk=chunk):
                # flags 4 = SUPPRESS_EMBEDS on EVERY chunk
                # (round 5): the visual is the attachment
                # (poster image / Reel video / Short thumbnail
                # when a local file exists), never a link embed.
                payload = {"content": chunk, "flags": 4,
                           "allowed_mentions": {"parse": []}}
                if index == 0 and image_path:
                    body, ctype = _multipart(
                        {"payload_json": json.dumps(payload)},
                        "files[0]", image_path)
                    return _sender_http(budget, wait_url, body, ctype)
                return _sender_http(
                    budget, wait_url,
                    json.dumps(payload).encode(),
                    "application/json")
            # Key is chunk:N with or without the photo, so a
            # text-only retry never re-sends chunk 0.
            plan.append((f"chunk:{index}", chunk_send))
        return _run_parts(plan, parts, on_progress)
    return send


def real_senders(config: dict, budget=None) -> dict:
    return {
        "telegram": make_telegram_sender(
            config["telegram_token"], config["telegram_channel"],
            budget=budget),
        "discord": make_discord_sender(
            config["discord_webhook_url"], budget=budget),
    }


# ----------------------------------------------------------------- poster

_IMAGE_MAGIC = (b"\xff\xd8\xff",          # JPEG
                b"\x89PNG\r\n\x1a\n",     # PNG
                b"GIF87a", b"GIF89a")     # GIF


def is_image_bytes(content: bytes) -> bool:
    if any(content.startswith(magic) for magic in _IMAGE_MAGIC):
        return True
    return content[:4] == b"RIFF" and content[8:12] == b"WEBP"


def cover_for(item: dict, fetcher=None,
              root: str | None = None) -> str | None:
    """Cover image for an ACTIVE registry book only (round 8):
    slug must be on the registry allowlist (never derived
    freely from a link); a downloaded cover's final URL must
    stay https://www.kalannestudio.com/covers/<slug>.webp
    after redirects. fetcher(url, timeout) -> (status,
    final_url, content_type, content) injectable for tests."""
    book = book_for_title(item.get("book_title"))
    slug = book["slug"] if book and book["status"] == "active" \
        else None
    if not slug:
        link = item.get("link", "") or ""
        match = re.search(
            r"https://www\.kalannestudio\.com/books/"
            r"([a-z0-9-]+)/?(?:\?|$)", link)
        if match and any(
                b["slug"] == match.group(1)
                and b["status"] == "active"
                for b in BOOKS_BY_ID.values()):
            slug = match.group(1)
    if not slug:
        return None
    covers_dir = os.path.join(root, "assets", "covers") \
        if root else COVERS_DIR
    path = os.path.join(covers_dir, f"{slug}.webp")
    if os.path.exists(path):
        try:
            with open(path, "rb") as fh:
                if is_image_bytes(fh.read(16)):
                    return path
        except OSError:
            pass
        return None
    url = f"https://www.kalannestudio.com/covers/{slug}.webp"
    try:
        if fetcher is not None:
            status, final_url, content_type, content = \
                call_with_timeout(fetcher, (url,), 15)
        else:
            req = urllib.request.Request(
                url, headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(req, timeout=15) as resp:
                status, final_url = resp.status, resp.geturl()
                content_type = resp.headers.get("Content-Type") or ""
                content = resp.read()
    except Exception:
        return None
    if status != 200:
        return None
    final = urllib.parse.urlsplit(final_url or "")
    try:
        port = final.port
    except ValueError:
        return None
    if final.scheme != "https" \
            or (final.hostname or "").lower() != \
            "www.kalannestudio.com" \
            or port is not None or final.username \
            or final.password or final.query or final.fragment \
            or final.path != f"/covers/{slug}.webp":
        return None
    if content_type and not content_type.lower().startswith("image/"):
        return None
    if not content or not is_image_bytes(content):
        return None
    os.makedirs(covers_dir, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


def poster_lines(item: dict) -> tuple[str | None, str | None]:
    book = item.get("book_title")
    if not book:
        link = item.get("link", "")
        if "/books/" in link:
            slug = link.rstrip("/").rsplit("/books/", 1)[-1]
            book = slug.replace("-", " ").title()
        else:
            book = "The Kalanne Library"
    if item.get("attribution"):
        return item["attribution"], book
    return None, book


def render_poster(item: dict, posters_dir: str,
                  style: str = "kalanne") -> str:
    """Render the branded poster. poster.py lives in the repo next to
    this file; imported lazily so dry-run/tests never need it."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from poster import make_poster, element_for  # repo module
    os.makedirs(posters_dir, exist_ok=True)
    image_path = os.path.join(posters_dir, f"{item['id']}.jpg")
    attribution, book_title = poster_lines(item)
    make_poster(item["poster_text"], image_path,
                attribution=attribution, book_title=book_title,
                style=item.get("poster_style", style),
                highlight=item.get("highlight"),
                underline=item.get("underline"),
                element=element_for(book_title),
                cover_path=cover_for(item))
    return image_path


def safe_render(item: dict, posters_dir: str,
                style: str = "kalanne") -> str | None:
    """Render, degrading to text-only (None) on any failure —
    a render crash never blocks the slot or other partials."""
    try:
        return render_poster(item, posters_dir, style)
    except Exception as exc:
        print(f"poster render failed for {item.get('id')} "
              f"({sanitize_error(exc)}); posting text-only")
        return None


def make_image_resolver(items: list[dict], posters_dir: str,
                        style: str = "kalanne", image_override=None):
    by_id = {it["id"]: it for it in items}

    def resolve(delivery: dict) -> str | None:
        if delivery.get("kind") != "book":
            return None
        if image_override:
            return image_override
        item = by_id.get(delivery["item_id"])
        if item is None:
            return None
        return safe_render(item, posters_dir, style)
    return resolve

def download_thumbnail(video_id: str, thumbnail_url: str | None,
                       root: str = ROOT, fetcher=None,
                       budget=None) -> str | None:
    """Download the oEmbed thumbnail at post time (round 6) so
    Discord/Telegram carry a real visual instead of
    none_local. Only https i.ytimg.com URLs, image magic
    bytes required; failure returns None (text-only)."""
    if not thumbnail_url:
        return None
    parsed = urllib.parse.urlsplit(thumbnail_url)
    if parsed.scheme != "https" or (parsed.hostname or "") \
            not in ("i.ytimg.com", "i9.ytimg.com"):
        return None
    try:
        timeout = budget.timeout_for(15) if budget else 15
        if timeout <= 0:
            return None
        if fetcher is not None:
            content = call_with_timeout(
                fetcher, (thumbnail_url,), timeout)
        else:
            req = urllib.request.Request(
                thumbnail_url,
                headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content = resp.read()
    except Exception as exc:
        print(f"thumbnail download failed for {video_id} "
              f"({sanitize_error(exc)}); text-only")
        return None
    if not content or not is_image_bytes(content):
        return None
    ext = ".png" if content.startswith(b"\x89PNG") else ".jpg"
    directory = os.path.join(root, "assets", "thumbnails")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{video_id}{ext}")
    with open(path, "wb") as fh:
        fh.write(content)
    return path


POSTER_ASSETS_FILE = os.path.join(ROOT, "poster_assets.json")


def validate_poster_assets(root: str = ROOT) -> dict:
    """Verify the poster asset manifest: required repo files,
    one cover entry per active registry book, present covers
    must be real image bytes. Missing covers are warnings
    (cover_for downloads them); corrupt/mismatched = problems."""
    problems, warnings = [], []
    path = os.path.join(root, "poster_assets.json")
    try:
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError) as exc:
        return {"problems": [f"poster_assets.json unreadable: {exc}"],
                "warnings": []}
    for rel in manifest.get("required_files") or []:
        if not os.path.exists(os.path.join(root, rel)):
            problems.append(f"required poster file missing at "
                            f"target: {rel}")
    covers = manifest.get("covers") or {}
    active = {b["slug"] for b in BOOKS_BY_ID.values()
              if b["status"] == "active"}
    if set(covers) != active:
        problems.append(
            f"poster cover manifest slugs {sorted(covers)} != "
            f"active registry slugs {sorted(active)}")
    for slug, rel in sorted(covers.items()):
        full = os.path.join(root, rel)
        if not os.path.exists(full):
            warnings.append(f"cover not local yet: {rel} "
                            f"(downloaded at render time)")
            continue
        try:
            with open(full, "rb") as fh:
                if not is_image_bytes(fh.read(16)):
                    problems.append(f"cover {rel} is not image bytes")
        except OSError as exc:
            problems.append(f"cover {rel} unreadable: {exc}")
    return {"problems": problems, "warnings": warnings}



# ------------------------------------------------- schedule / dead hours
# Slots numbered by Chicago wall-clock time (audience windows):
# 1 VI 06:37 Chicago (19:37 ICT in CST, 18:37 ICT in CDT),
# 2 Book 09:37, 3 EN 12:07, 4 Book/Reel 14:37, 5 Book 17:07.
# Cron is 7,22,37,52; due slots are computed in America/Chicago
# via zoneinfo (DST-safe), recovery only within the scheduled
# day, starts strictly before 23:00 Chicago, and NO post (new /
# retry / fallback / recovered) starts 00:00-06:00 Chicago.
# Only slots at/after the go-live activation timestamp exist.


def due_slots(state: dict, day: date, now: datetime) -> list[int]:
    """Eligible slots of this scheduled Chicago date whose
    wall-clock instant has passed, with no delivery yet,
    strictly before 23:00. Slot 1 is never due past its
    11:00 CST cutoff. Backoff holds a slot until its resume."""
    now = now_chicago(now)
    if now >= day_deadline(day):
        return []
    backoff = state.get("slot_backoff") or {}
    due = []
    for slot in eligible_slots(state, day):
        if slot_scheduled_instant(day, slot) > now:
            continue
        if slot == 1 and vi_cutoff_passed(day, now):
            continue
        if find_slot_delivery(state, day, slot) is not None:
            continue
        if f"{day.isoformat()}:slot{slot}" in {
                e.get("key") for e in state.get("lost_slots", [])
                if isinstance(e, dict)}:
            continue
        resume = backoff.get(f"{day.isoformat()}:slot{slot}")
        if resume:
            try:
                resume_at = datetime.fromisoformat(resume)
            except ValueError:
                resume_at = None
            if resume_at and now < now_chicago(resume_at):
                continue
        due.append(slot)
    return due


def dead_hour_deferral(kind: str, lang: str,
                       now: datetime) -> tuple[datetime, str] | None:
    """No post of any kind starts 00:00-06:00 Chicago: defer to
    06:37 Chicago. VI music is also judged in ICT (00:00-06:00
    ICT defers to 19:00 ICT). Returns (resume_at, reason)|None."""
    now = now_chicago(now)
    if now.hour < 6:
        resume = now.replace(hour=6, minute=37, second=0,
                             microsecond=0)
        return resume, f"dead_hour_chicago_{now.hour:02d}"
    if kind == "music" and lang == "vi":
        ict = now.astimezone(ICT)
        if ict.hour < 6:
            resume = ict.replace(hour=19, minute=0, second=0,
                                 microsecond=0).astimezone(CHICAGO)
            return resume, f"vi_dead_hour_ict_{ict.hour:02d}"
    return None


def phase2_slot_times(day: date) -> dict[int, datetime]:
    """External-scheduler phase 2 uses the SAME audience-window
    Chicago wall times; only the trigger changes."""
    return {slot: slot_scheduled_instant(day, slot)
            for slot in SLOT_TIMES_CHICAGO}


def record_alert(state: dict, now: datetime, kind: str,
                 detail: str) -> dict:
    alert = {"at": now_chicago(now).isoformat(timespec="seconds"),
             "kind": kind, "detail": sanitize_error(detail)}
    state.setdefault("alerts", []).append(alert)
    print(f"ALERT {kind}: {alert['detail']}", file=sys.stderr)
    print_annotation("error", f"auto-poster {kind}",
                     alert["detail"])
    return alert


def sent_log_ids(state: dict) -> set[str]:
    """IDs in the SHARED sent-log (main + series posters):
    'main:<date>:slot<n>' and 'series:<post_id>'. The series
    poster checks this before sending so a post can never go
    out twice, even if its own state file is lost."""
    return {e.get("id") for e in state.get("sent_log", [])
            if isinstance(e, dict)}


def record_sent_log(state: dict, entry_id: str,
                    message_id, now: datetime) -> bool:
    """Append to the shared sent-log once. Returns True when
    newly recorded; a duplicate ID is refused (and is itself
    a stop-rule signal for the series poster)."""
    if entry_id in sent_log_ids(state):
        return False
    state.setdefault("sent_log", []).append(
        {"id": entry_id, "message_id": message_id,
         "at": now_chicago(now).isoformat(timespec="seconds")})
    return True


def complete_slots_on(state: dict, day: date) -> set[int]:
    """DISTINCT completed slots (round 7): duplicate deliveries
    for one slot count once; test deliveries never count."""
    return {d.get("slot") for d in state.get("deliveries", [])
            if d.get("date") == day.isoformat()
            and not d.get("test")
            and d.get("slot") in SLOT_TIMES_CHICAGO
            and delivery_complete(d)}


def heartbeat_check(state: dict, day: date,
                    now: datetime) -> str | None:
    """23:00 Chicago heartbeat: fewer complete DISTINCT
    eligible slots than expected = alert once per day. The
    activation day expects only slots at/after go_live_at; an
    after-23:00 activation expects none that day."""
    now = now_chicago(now)
    if now < day_deadline(day):
        return None
    expected = eligible_slots(state, day)
    if not expected:
        return None
    complete = len(complete_slots_on(state, day)
                   & set(expected))
    if complete >= len(expected):
        return None
    detail = (f"heartbeat {day}: {complete}/{len(expected)} "
              f"distinct eligible slots complete by 23:00 "
              f"Chicago")
    if any(a.get("kind") == "heartbeat"
           and a.get("detail", "").startswith(f"heartbeat {day}")
           for a in state.get("alerts", [])):
        return None  # already alerted: non-zero once per day
    record_alert(state, now, "heartbeat", detail)
    return detail


def actual_sends_on(state: dict, day: date) -> int:
    """Deliveries whose first actual send landed on this Chicago
    date (the real-day cap, distinct from scheduled-date cap)."""
    count = 0
    for delivery in state.get("deliveries", []):
        if delivery.get("test"):
            continue
        moments = []
        for dest in (delivery.get("destinations") or {}).values():
            if dest.get("status") == "sent" and dest.get("at"):
                try:
                    moments.append(now_chicago(
                        datetime.fromisoformat(dest["at"])))
                except ValueError:
                    pass
        if moments and min(moments).date() == day:
            count += 1
    return count


def repeat_window_days(pool_size: int,
                       posts_per_week: float) -> int:
    """Dynamic no-repeat window from pool size + LRU: never
    wider than the pool can sustain, never below 7 days, cap
    30. A shrinking pool only narrows the window — registry /
    validator rules never relax."""
    if pool_size <= 0 or posts_per_week <= 0:
        return 7
    sustainable = int(pool_size / posts_per_week * 7) - 7
    return max(7, min(REPEAT_WINDOW_DAYS, sustainable))


def validate_content_bank(items: list) -> dict:
    """Compose + audit EVERY eligible poster in the real content
    bank; report eligible/excluded by reason. Audit failures are
    hard problems (the workflow step fails on them)."""
    eligible, excluded, failures = [], {}, []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not item.get("id") \
                or not (item.get("text") or item.get("story")):
            excluded["missing_id_or_text"] = \
                excluded.get("missing_id_or_text", 0) + 1
            continue
        book = book_for_title(item.get("book_title"))
        if book is None:
            excluded["not_a_registry_book"] = \
                excluded.get("not_a_registry_book", 0) + 1
            continue
        if book["status"] != "active":
            excluded[f"held_book:{book['book_id']}"] = \
                excluded.get(f"held_book:{book['book_id']}", 0) + 1
            continue
        try:
            compose_book_message(item)
        except Exception as exc:
            failures.append(f"{item['id']}: {exc}")
            continue
        eligible.append(item["id"])
    return {"eligible": eligible, "excluded": excluded,
            "audit_failures": failures}


# ------------------------------------------------------------------- main

def commit_state(state_path: str, environ: dict | None = None,
                 runner=subprocess.run,
                 budget: JobBudget | None = None) -> bool:
    """Commit + push state after each send. Push reject ->
    rebase + retry once. Local commits ahead of upstream are
    pushed even when the working tree is clean. Returns False
    only when a commit remains unpushed (caller must end the
    run non-zero); disabled/no-op returns True."""
    environ = os.environ if environ is None else environ
    if environ.get("AUTO_POSTER_COMMIT_STATE") != "1":
        return True

    def run(args, check=False):
        # Git draws from the same remaining budget (round 8):
        # a slow push cannot eat the save-state reserve; the
        # save-state step retries anything left unpushed.
        timeout = None
        if budget is not None:
            # State commit may draw on the reserve between the
            # budget deadline and the workflow timeout (35-min
            # budget inside a 40-min job): recording what was
            # posted outranks the soft deadline, and the hard
            # job timeout still bounds it. Without this floor a
            # run that posts right up to the deadline fails with
            # unpushed state (run #73, Dec 13 2026).
            timeout = max(budget.timeout_for(120, reserve=0.0), 90.0)
        try:
            params = inspect.signature(runner).parameters
            accepts = "timeout" in params or any(
                q.kind == q.VAR_KEYWORD for q in params.values())
        except (TypeError, ValueError):
            accepts = False
        if accepts and timeout is not None:
            return runner(args, check=check, capture_output=True,
                          text=True, timeout=timeout)
        return runner(args, check=check, capture_output=True,
                      text=True)

    def push_with_retry() -> bool:
        if run(["git", "push"]).returncode == 0:
            return True
        print_annotation("warning", "auto-poster state commit",
                         "state push rejected; rebasing and "
                         "retrying")
        if run(["git", "pull", "--rebase"]).returncode != 0:
            return False
        return run(["git", "push"]).returncode == 0

    try:
        run(["git", "add", state_path], check=True)
        diff = run(["git", "diff", "--cached", "--quiet"])
        if diff.returncode != 0:
            run(["git", "commit", "-m",
                 "auto-poster: record delivery [skip ci]"],
                check=True)
            return push_with_retry()
        ahead = run(["git", "rev-list", "--count",
                     "@{upstream}..HEAD"])
        try:
            count = int((ahead.stdout or "0").strip())
        except ValueError:
            count = 0
        if ahead.returncode == 0 and count > 0:
            print(f"{count} local state commit(s) ahead; pushing",
                  file=sys.stderr)
            return push_with_retry()
        return True
    except Exception as exc:
        print_annotation(
            "error", "auto-poster state commit",
            f"state commit failed ({sanitize_error(exc)}); "
            f"unpushed state must fail the run")
        return False


def print_dry_run(kind: str, slot: int, item_id: str, text: str) -> None:
    print(f"DRY RUN kind={kind} slot={slot} item={item_id}")
    print(f"text_hash={text_hash(text)}")
    print("text_begin")
    print(text)
    print("text_end")
    print("DRY RUN — nothing posted, state untouched, no network.")


def main(argv: list[str] | None = None, senders: dict | None = None,
         environ: dict | None = None,
         now: datetime | None = None,
         credential_checker=None,
         sleeper=time.sleep, book_checker=None,
         now_provider=None, budget: JobBudget | None = None,
         budget_seconds: float | None = None,
         clock=time.monotonic) -> int:
    parser = argparse.ArgumentParser(description="Kalanne book poster slot")
    parser.add_argument("--slot", type=int, default=2,
                        choices=[1, 2, 3, 4, 5],
                        help="Slot 1-5 (2/4 only as video fallback)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--bank", default=BANK_FILE)
    parser.add_argument("--state", default=STATE_FILE)
    parser.add_argument("--posters-dir", default=POSTERS_DIR)
    parser.add_argument("--style", default=None,
                        choices=["kalanne", "mindset"])
    parser.add_argument("--image", default=None,
                        help="Use this image instead of rendering (tests)")
    parser.add_argument("--no-retry-partials", action="store_true",
                        help="Skip completing partial deliveries "
                             "(workflow poster fallback in same run)")
    parser.add_argument("--fallback-for", default=None,
                        help="Record fallback_for, e.g. 'video'")
    parser.add_argument("--scheduled-for", default=None,
                        help="Cron instant ISO (workflow); its Chicago "
                             "date drives date/cap/dedupe")
    parser.add_argument("--now", default=None,
                        help="ISO timestamp override (testing)")
    parser.add_argument("--test-post", action="store_true",
                        help="Manual test post: recorded test=true, "
                             "never occupies a scheduled slot/cap")
    parser.add_argument("--validate-poster-assets",
                        action="store_true",
                        help="Verify poster_assets.json cover "
                             "manifest against the registry")
    parser.add_argument("--validate-content-bank",
                        action="store_true",
                        help="Compose+audit every eligible poster "
                             "in --bank and report counts")
    parser.add_argument("--poster-assets-root", default=None,
                        help="Target repo root for poster assets")
    parser.add_argument("--lost-slot-recovered",
                        action="store_true",
                        help="Reconciler: mark delivery recovered")
    args = parser.parse_args(argv)

    if args.validate_poster_assets:
        report = validate_poster_assets(
            root=args.poster_assets_root or ROOT)
        for warning in report["warnings"]:
            print_annotation("warning", "poster assets", warning)
            print(f"poster assets warning: {warning}")
        for problem in report["problems"]:
            print_annotation("error", "poster assets", problem)
            print(f"poster assets problem: {problem}",
                  file=sys.stderr)
        print(f"poster assets: {len(report['problems'])} "
              f"problem(s), {len(report['warnings'])} warning(s)")
        return 1 if report["problems"] else 0

    if args.validate_content_bank:
        report = validate_content_bank(load_bank(args.bank))
        print(f"content bank: {len(report['eligible'])} eligible, "
              f"excluded={report['excluded']}, "
              f"audit_failures={len(report['audit_failures'])}")
        for failure in report["audit_failures"]:
            print_annotation("error", "content bank audit",
                             failure)
        return 1 if report["audit_failures"] else 0

    if args.slot in (1, 3) and not args.fallback_for:
        print(f"ERROR: slot {args.slot} is a music slot; post.py "
              f"may only fill it as a fallback "
              f"(--fallback-for video).", file=sys.stderr)
        return 2

    environ = os.environ if environ is None else environ
    budget = job_budget(budget, budget_seconds, environ,
                        clock=clock)
    if args.now:
        now = datetime.fromisoformat(args.now)
        now_provider = None
    if now is None and now_provider is None:
        now_provider = lambda: datetime.now(CHICAGO)  # noqa: E731
    now = refresh_now(now_chicago(now), now_provider)
    scheduled_for, today, delay_minutes = parse_scheduled_for(
        args.scheduled_for, now)
    style = args.style or environ.get("POSTER_STYLE", "kalanne")

    items = load_bank(args.bank)
    # Activation stamps only on a real, non-test run (round 7).
    try:
        state = ensure_state(load_state(args.state),
                             today=today, now=now,
                             activate=not args.dry_run
                             and not args.test_post)
    except StateError as exc:
        print_annotation("error", "auto-poster state", str(exc))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        item = select_book_item(items, state, args.slot, today)
        if item is None:
            print("No book item available.", file=sys.stderr)
            return 1
        print_dry_run("book", args.slot, item["id"],
                      compose_book_message(item, slot=args.slot))
        return 0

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

    commit_failed = []

    def persist():
        moment = refresh_now(now, now_provider)
        state["last_run"] = moment.isoformat(timespec="seconds")
        save_json(args.state, state)
        if not commit_state(args.state, environ, budget=budget):
            commit_failed.append(True)

    resolver = make_image_resolver(items, args.posters_dir, style,
                                   args.image)
    failures = 0

    # 1) Complete any partial delivery before creating a new one.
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

    # 2) This slot: rerun of a finished/partial/abandoned slot
    #    never duplicates and never re-posts an abandoned slot.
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

    # 3) Daily cap: at most 5 new deliveries per scheduled
    #    Chicago day, abandoned included.
    if not args.test_post and \
            new_deliveries_today(state, today) >= MAX_NEW_DELIVERIES_PER_DAY:
        print(f"Daily cap reached ({MAX_NEW_DELIVERIES_PER_DAY} new "
              f"deliveries on {today}); not posting slot {args.slot}.")
        return 1 if failures else 0
    # Actual-day cap (round 9): manual/non-test runs too, BEFORE
    # any new delivery is created. Test posts are exempt and
    # never count toward it.
    if not args.test_post and actual_sends_on(
            state, now.date()) >= MAX_NEW_DELIVERIES_PER_DAY:
        print(f"Actual-day cap reached "
              f"({MAX_NEW_DELIVERIES_PER_DAY} real sends on "
              f"{now.date()}); not creating slot {args.slot}.")
        return 1 if failures else 0

    # 4) Pick a poster whose specific book page is alive and
    #    really that book (registry title match). A dead or
    #    unverifiable page skips to the next candidate — never
    #    a generic/homepage link instead. Injected fake senders
    #    (tests) skip the network unless a checker is given.
    if book_checker is None:
        # Real run: live book-page check. Injected fake senders
        # (tests) skip network unless a checker is given. The
        # injected flag is captured BEFORE real senders are
        # assigned (round-4 bypass bug).
        if senders_injected:
            book_checker = lambda book_id: "alive"  # noqa: E731
        else:
            book_checker = _default_book_checker
            if isinstance(book_checker, BookPageChecker):
                book_checker.budget = budget
    item = None
    verdicts: dict[str, str] = {}
    for candidate in select_book_candidates(items, state, args.slot,
                                            today):
        book = book_for_title(candidate.get("book_title"))
        if book is None:
            continue
        if book["book_id"] not in verdicts:
            if len(verdicts) >= 10:
                break
            verdicts[book["book_id"]] = check_book_page(
                book["book_id"], book_checker)
            if verdicts[book["book_id"]] != "alive":
                print(f"book page {book['book_id']} is "
                      f"{verdicts[book['book_id']]}; skipping its "
                      f"posters, not degrading the link")
        if verdicts[book["book_id"]] != "alive":
            continue
        item = candidate
        break
    if item is None:
        print("No book item with a verified live book page "
              "available.", file=sys.stderr)
        return 1

    now = refresh_now(now, now_provider)
    if not args.test_post and args.slot == 1 \
            and enforce_vi_cutoff(state, today, now):
        persist()
        return 1
    book = book_for_title(item.get("book_title"))
    if book and book_cooldown_tier(state, book["book_id"], today,
                                   args.slot) == 1:
        print(f"cooldown exception: {book['book_id']} re-exposed "
              f"inside the 3-day/weekly window; no compliant "
              f"candidate existed.")
    text = compose_book_message(item, slot=args.slot)
    # Dead-hour guard: record a deferred delivery (slot/cap/date
    # kept) instead of sleeping past the workflow timeout; a
    # later run sends it when due.
    deferral = None if args.test_post else dead_hour_deferral(
        "book", "en", now)
    if deferral:
        resume_at, reason = deferral
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind="book",
            item_id=item["id"], text=text, now=now,
            fallback_for=args.fallback_for,
            scheduled_for=scheduled_for, delay_minutes=delay_minutes,
            book_id=book["book_id"] if book else None,
            lost_slot_recovered=args.lost_slot_recovered,
            resume_at=resume_at, defer_reason=reason)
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
    # Anti-bunching within the job timeout budget; beyond it,
    # record a deferred delivery with resume_at (7,22,37,52 cron
    # sends it when due) instead of sleeping.
    now = refresh_now(now, now_provider)
    wait = 0 if args.test_post else gap_wait_seconds(state, now)
    if wait > min(MAX_WAIT_SECONDS, max(budget.remaining(), 0)):
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind="book",
            item_id=item["id"], text=text, now=now,
            fallback_for=args.fallback_for,
            scheduled_for=scheduled_for, delay_minutes=delay_minutes,
            book_id=book["book_id"] if book else None,
            lost_slot_recovered=args.lost_slot_recovered,
            resume_at=now + timedelta(seconds=wait),
            defer_reason="anti_bunch_budget")
        if delivery["resume_at"] and datetime.fromisoformat(
                delivery["resume_at"]) >= day_deadline(today):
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
    late_deferral = None if args.test_post else dead_hour_deferral(
        "book", "en", now)
    if late_deferral or (not args.test_post
                         and now >= day_deadline(today)):
        resume_at, reason = late_deferral or (
            now, "deadline_23_chicago")
        delivery = create_delivery(
            state, day=today, slot=args.slot, kind="book",
            item_id=item["id"], text=text, now=now,
            fallback_for=args.fallback_for,
            scheduled_for=scheduled_for, delay_minutes=delay_minutes,
            book_id=book["book_id"] if book else None,
            lost_slot_recovered=args.lost_slot_recovered,
            resume_at=resume_at, defer_reason=reason)
        if reason == "deadline_23_chicago":
            delivery["status"] = "abandoned"
            record_alert(state, now, "deadline_missed",
                         f"{delivery['key']} at/past 23:00 deadline")
        persist()
        return 1
    delivery = create_delivery(
        state, day=today, slot=0 if args.test_post else args.slot,
        kind="book", item_id=item["id"], text=text, now=now,
        fallback_for=args.fallback_for,
        scheduled_for=scheduled_for, delay_minutes=delay_minutes,
        book_id=book["book_id"] if book else None,
        test=args.test_post,
        lost_slot_recovered=args.lost_slot_recovered)
    persist()
    print(f"Posting {delivery['key']} "
          f"(scheduled_for={delivery['scheduled_for']}, "
          f"delay_minutes={delay_minutes})")
    image_path = args.image or safe_render(item, args.posters_dir, style)
    delivery["attachment"] = image_path or "none_text_only"
    now = refresh_now(now, now_provider)
    ok = attempt_delivery(state, delivery, senders, image_path, now,
                          on_update=persist,
                          now_provider=now_provider, budget=budget)
    persist()
    return 0 if ok and not failures and not commit_failed else 1


if __name__ == "__main__":
    sys.exit(main())
