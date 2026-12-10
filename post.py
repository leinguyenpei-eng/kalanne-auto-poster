#!/usr/bin/env python3
"""Kalanne by Le — daily auto-poster.

Picks fresh items from content_bank.json (no repeat within 30 days),
renders a branded poster for each, and sends the same text + poster to:
  1. Telegram channel @kalannestudio  (Bot API, TELEGRAM_BOT_TOKEN)
  2. Facebook Page (Graph API photos, FACEBOOK_PAGE_ID +
     FACEBOOK_PAGE_ACCESS_TOKEN)
  3. Facebook Messenger group run by the Page (Messenger Send API,
     same FACEBOOK_PAGE_ACCESS_TOKEN + MESSENGER_GROUP_THREAD_ID)
  4. Discord channel (channel webhook, DISCORD_WEBHOOK_URL)

Usage:
    python post.py --dry-run --count 5     # print what would post, post nothing
    python post.py --count 1               # post one item (GitHub Actions mode)
    python post.py --count 5                # post five items (one day's batch)

Environment (never commit tokens; use GitHub repo secrets in Actions):
    TELEGRAM_BOT_TOKEN          Bot token from @BotFather
    TELEGRAM_CHANNEL            Default: @kalannestudio
    FACEBOOK_PAGE_ID            Page asset id (Kalanne by Le: 123903207797093)
    FACEBOOK_PAGE_ACCESS_TOKEN  Page access token (long-lived)
    MESSENGER_GROUP_THREAD_ID   Thread id of the Page-run Messenger group chat
    DISCORD_WEBHOOK_URL         Webhook URL of the Discord channel to post in

Destinations with missing credentials are skipped (logged, not fatal).
State (posted ids + dates) lives in state.json; the GitHub workflow
commits it back to the repo after each run so the 30-day rule holds
across runs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta

import requests

try:
    from poster import make_poster, element_for
except ImportError:  # running from another directory
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from poster import make_poster, element_for

BANK_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "content_bank.json")
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "state.json")
POSTERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "posters", "generated")
COVERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "assets", "covers")

# Book title -> cover slug (covers are the real files from
# kalannestudio.com/covers/<slug>.webp, downloaded 2026-11-29).
SLUG_BY_TITLE = {
    "Metabolic Sabotage": "metabolic-sabotage",
    "In Sync With Yourself": "in-sync-with-yourself",
    "Quietly Rich": "quietly-rich",
    "When Love Becomes Chains": "when-love-becomes-chains",
    "The Geyser Effect": "the-geyser-effect",
    "The Woman He Cannot Possess": "the-woman-he-cannot-possess",
    "Borrowed Death": "borrowed-death",
    "Burned Out and Still Standing": "burned-out-and-still-standing",
    "The Resilience Equation": "the-resilience-equation",
    "The Three Non-Negotiables": "the-three-non-negotiables",
    "Hired by Friday": "hired-by-friday",
    "The Time You Actually Control": "the-time-you-actually-control",
    "The Mindset You Inherited": "the-mindset-you-inherited",
    "The No You Keep": "the-no-you-keep",
    "The Winning Illusion": "the-winning-illusion",
    "Think Like a Stoic, Live Like One": "think-like-a-stoic",
    "The Last Thirty-Four Seconds": "the-last-thirty-four-seconds",
    "Cracking the Baccarat Code": "cracking-the-baccarat-code",
}


def cover_for(item: dict) -> str | None:
    """Local cover file for an item's book, or None.

    Book items get their real cover thumbnail on the poster (v2 design);
    tools / newsletter / community / digest / poll / element items have
    no single book cover and render spine-only. Missing files fall back
    to no cover, never to a fake image.

    The repo cannot carry the binary cover files through the snapshot
    push, so when the local file is absent this downloads the real cover
    from the public site (kalannestudio.com/covers/<slug>.webp), caches
    it next to the other covers, and uses it. Any download failure falls
    back to spine-only — the run never fails over a cover.
    """
    slug = None
    link = item.get("link", "")
    if "/books/" in link:
        slug = link.rstrip("/").rsplit("/books/", 1)[-1]
    if not slug:
        slug = SLUG_BY_TITLE.get(item.get("book_title", ""))
    if not slug:
        return None
    path = os.path.join(COVERS_DIR, f"{slug}.webp")
    if os.path.exists(path):
        return path
    try:
        import requests
        url = f"https://www.kalannestudio.com/covers/{slug}.webp"
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200 and resp.content:
            os.makedirs(COVERS_DIR, exist_ok=True)
            with open(path, "wb") as f:
                f.write(resp.content)
            return path
    except Exception:
        pass
    return None

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"
GRAPH_API = "https://graph.facebook.com/v21.0"

# Footer kept on every post: the 3 contact points (website, YouTube, Telegram).
FOOTER = "\n\n—\nkalannestudio.com · youtube.com/@leinguyenpei · t.me/kalannestudio"

# Full join invitation, added to one post per day (the 3rd selected item).
TELEGRAM_CTA = (
    "\n\nJoin our Telegram @kalannestudio — https://t.me/kalannestudio"
    " — daily lessons, quotes and first chapters free."
)

REPEAT_WINDOW_DAYS = 30
TELEGRAM_CAPTION_LIMIT = 1024


def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def load_bank(path: str) -> list[dict]:
    data = load_json(path, None)
    if not data or "items" not in data:
        raise SystemExit(f"content bank not found or invalid: {path}")
    return data["items"]


def last_posted_dates(state: dict) -> dict[str, date]:
    """Map item id -> most recent posted date."""
    out: dict[str, date] = {}
    for entry in state.get("posted", []):
        try:
            d = date.fromisoformat(entry["date"])
        except (KeyError, ValueError):
            continue
        if entry["id"] not in out or d > out[entry["id"]]:
            out[entry["id"]] = d
    return out


def select_items(items: list[dict], state: dict, count: int,
                 today: date) -> list[dict]:
    """Pick `count` items: no repeat within 30 days, one per slot first.

    Slot hint for this run comes from how many items already went out
    today, so five separate --count 1 runs spread across slots 1-5.
    """
    posted = last_posted_dates(state)
    cutoff = today - timedelta(days=REPEAT_WINDOW_DAYS)
    fresh = [it for it in items if posted.get(it["id"], date.min) < cutoff]
    if len(fresh) < count:
        # Bank exhausted inside the window: reuse the oldest-posted items.
        stale = sorted(items, key=lambda it: posted.get(it["id"], date.min))
        fresh = fresh + [it for it in stale if it not in fresh]
        print(f"WARNING: only {len(fresh)} fresh items; reusing oldest posts.",
              file=sys.stderr)

    posted_today = [e for e in state.get("posted", [])
                    if e.get("date") == today.isoformat()]
    start_slot = (len(posted_today) % 5) + 1

    chosen: list[dict] = []
    for offset in range(5):
        if len(chosen) >= count:
            break
        slot = ((start_slot - 1 + offset) % 5) + 1
        for it in fresh:
            if it["slot"] == slot and it not in chosen:
                chosen.append(it)
                break
    for it in fresh:  # fill any remaining places in bank order
        if len(chosen) >= count:
            break
        if it not in chosen:
            chosen.append(it)
    return chosen[:count]


def poster_lines(item: dict) -> tuple[str | None, str | None]:
    """Attribution + book title for the poster, from the item's fields.

    Poster layout (NHAT's format): quote -> author line -> (Book Title) ->
    kalannestudio.com -> logo. The author line is the real author for
    verified quotes, "Vietnamese proverb" for proverbs, and absent for
    original aphorisms (the book title alone carries them).
    """
    book = item.get("book_title")
    if not book:  # fallback for banks written before book_title existed
        link = item["link"]
        if "/books/" in link:
            slug = link.rstrip("/").rsplit("/books/", 1)[-1]
            book = slug.replace("-", " ").title()
        else:
            book = "The Kalanne Library"
    if item.get("type") == "verified-quote":
        return item.get("attribution"), book
    if item.get("attribution"):
        return item["attribution"], book
    return None, book


def compose_message(item: dict, add_cta: bool) -> str:
    """Build the caption for one item.

    SHORT (default): the item's text as written — quote + benefit +
    (Book Title) + hook + link.
    STORY: the item's hand-written story (3-6 sentences ending in the
    mantra quote + "Share this with a friend."), then the book line.
    Both get the 3-point footer; one post a day also gets the Telegram CTA.
    """
    if item.get("caption_shape") == "story" and item.get("story"):
        msg = (item["story"] + "\n\n"
               + f"({item['book_title']}) First chapters free. {item['link']}")
    else:
        msg = item["text"]
    msg += FOOTER
    if add_cta:
        msg += TELEGRAM_CTA
    return msg


# ---------------------------------------------------------------- destinations

def send_telegram(token: str, channel: str, message: str,
                  image_path: str) -> tuple[bool, str]:
    """Send photo + message to the Telegram channel via the Bot API."""
    with open(image_path, "rb") as fh:
        files = {"photo": fh}
        if len(message) <= TELEGRAM_CAPTION_LIMIT:
            data = {"chat_id": channel, "caption": message}
            resp = requests.post(TELEGRAM_API.format(token=token,
                                                     method="sendPhoto"),
                                 data=data, files=files, timeout=60)
        else:
            # Caption too long: photo with a short caption, then full text.
            data = {"chat_id": channel,
                    "caption": message[:TELEGRAM_CAPTION_LIMIT]}
            resp = requests.post(TELEGRAM_API.format(token=token,
                                                     method="sendPhoto"),
                                 data=data, files=files, timeout=60)
            if not resp.ok:
                return False, f"sendPhoto failed: {resp.status_code} {resp.text[:200]}"
            resp2 = requests.post(
                TELEGRAM_API.format(token=token, method="sendMessage"),
                data={"chat_id": channel, "text": message}, timeout=60)
            return resp2.ok, ("" if resp2.ok
                              else f"sendMessage failed: {resp2.status_code} {resp2.text[:200]}")
    return resp.ok, ("" if resp.ok
                     else f"sendPhoto failed: {resp.status_code} {resp.text[:200]}")


def send_facebook_page(page_id: str, token: str, message: str,
                       image_path: str) -> tuple[bool, str]:
    """Publish photo + message to the Facebook Page via the Graph API."""
    url = f"{GRAPH_API}/{page_id}/photos"
    with open(image_path, "rb") as fh:
        files = {"source": fh}
        data = {"message": message, "access_token": token}
        resp = requests.post(url, data=data, files=files, timeout=60)
    return resp.ok, ("" if resp.ok
                     else f"Graph API failed: {resp.status_code} {resp.text[:200]}")


def send_messenger_group(token: str, thread_id: str, message: str,
                         image_path: str) -> tuple[bool, str]:
    """Send the same text + poster to the Page-run Messenger group.

    Uses the Messenger Platform Send API: upload the image once, then
    send it plus the text to the group thread.

    NOTE: Meta documents the Send API for 1:1 Page conversations. Group
    threads are often rejected by the API (error 100/200). That failure
    is reported loudly, never hidden — see README "Messenger group
    (mirror of Telegram)" for the fallback (a Facebook Group linked to
    the Page) if group-thread sending is not possible.
    """
    # 1. Upload the image, get a reusable attachment id.
    upload_url = f"{GRAPH_API}/me/message_attachments"
    with open(image_path, "rb") as fh:
        files = {"filedata": fh}
        data = {
            "message": json.dumps({"attachment": {
                "type": "image",
                "payload": {"is_reusable": True}}}),
            "access_token": token,
        }
        up = requests.post(upload_url, data=data, files=files, timeout=60)
    if not up.ok:
        return False, (f"attachment upload failed: {up.status_code} "
                       f"{up.text[:200]}")
    attachment_id = up.json().get("attachment_id")
    if not attachment_id:
        return False, f"attachment upload returned no id: {up.text[:200]}"

    # 2. Send the image to the group thread.
    send_url = f"{GRAPH_API}/me/messages"
    payload = {
        "recipient": {"id": thread_id},
        "message": {"attachment": {"type": "image",
                                   "payload": {"attachment_id": attachment_id}}},
        "access_token": token,
    }
    resp = requests.post(send_url, json=payload, timeout=60)
    if not resp.ok:
        return False, (f"Send API rejected the group thread: "
                       f"{resp.status_code} {resp.text[:300]} — Meta's Send API "
                       f"is documented for 1:1 Page conversations; see README "
                       f"for the Facebook Group fallback.")
    # 3. Send the text.
    resp2 = requests.post(send_url, json={
        "recipient": {"id": thread_id},
        "message": {"text": message},
        "access_token": token,
    }, timeout=60)
    return resp2.ok, ("" if resp2.ok
                      else f"text send failed: {resp2.status_code} {resp2.text[:200]}")


DISCORD_CONTENT_LIMIT = 2000


def _split_for_discord(message: str) -> list[str]:
    """Split text into chunks under Discord's 2,000-character limit,
    breaking at paragraph or line ends where possible."""
    chunks: list[str] = []
    rest = message.strip()
    while len(rest) > DISCORD_CONTENT_LIMIT:
        cut = rest.rfind("\n\n", 0, DISCORD_CONTENT_LIMIT)
        if cut < DISCORD_CONTENT_LIMIT // 2:
            cut = rest.rfind("\n", 0, DISCORD_CONTENT_LIMIT)
        if cut < DISCORD_CONTENT_LIMIT // 2:
            cut = rest.rfind(" ", 0, DISCORD_CONTENT_LIMIT)
        if cut <= 0:
            cut = DISCORD_CONTENT_LIMIT
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        chunks.append(rest)
    return chunks


def send_discord(webhook_url: str, message: str,
                 image_path: str) -> tuple[bool, str]:
    """Post poster + text to a Discord channel through a channel webhook.

    The first chunk of text goes with the image; any overflow past
    Discord's 2,000-character limit follows as plain messages.
    """
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        return False, ("DISCORD_WEBHOOK_URL is not a Discord webhook link "
                       "(it should look like https://discord.com/api/webhooks/...)")
    try:
        return _send_discord(webhook_url, message, image_path)
    except requests.RequestException as exc:
        return False, f"webhook error: {type(exc).__name__}"


def normalize_webhook_url(value: str) -> str | None:
    """Accept the webhook link with or without https://, trimmed; return
    None when it is not a Discord webhook link at all."""
    url = (value or "").strip().strip('"').strip("'")
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    if "/api/webhooks/" not in url:
        return None
    return url


def _send_discord(webhook_url: str, message: str,
                  image_path: str) -> tuple[bool, str]:
    chunks = _split_for_discord(message) or [""]
    with open(image_path, "rb") as fh:
        files = {"files[0]": (os.path.basename(image_path), fh, "image/jpeg")}
        data = {"payload_json": json.dumps({
            "content": chunks[0],
            "allowed_mentions": {"parse": []},
        })}
        resp = requests.post(webhook_url, data=data, files=files, timeout=60)
    if not resp.ok:
        return False, f"webhook failed: {resp.status_code} {resp.text[:200]}"
    for chunk in chunks[1:]:
        r = requests.post(webhook_url, json={
            "content": chunk, "allowed_mentions": {"parse": []}}, timeout=60)
        if not r.ok:
            return False, f"webhook (overflow) failed: {r.status_code} {r.text[:200]}"
    return True, ""


def configured_destinations() -> dict[str, dict]:
    """Which destinations have credentials right now."""
    dests: dict[str, dict] = {}
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tg_token:
        dests["telegram"] = {
            "token": tg_token,
            "channel": os.environ.get("TELEGRAM_CHANNEL", "@kalannestudio"),
        }
    fb_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN")
    fb_page = os.environ.get("FACEBOOK_PAGE_ID")
    if fb_token and fb_page:
        dests["facebook"] = {"token": fb_token, "page_id": fb_page}
    thread_id = os.environ.get("MESSENGER_GROUP_THREAD_ID")
    if fb_token and thread_id:
        dests["messenger"] = {"token": fb_token, "thread_id": thread_id}
    discord_url = os.environ.get("DISCORD_WEBHOOK_URL")
    if discord_url:
        dests["discord"] = {"webhook_url": discord_url}
    # ONLY_DESTINATION=discord (manual test runs) keeps just that one.
    only = os.environ.get("ONLY_DESTINATION", "").strip().lower()
    if only and only != "all":
        dests = {k: v for k, v in dests.items() if k == only}
    return dests


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kalanne daily auto-poster")
    parser.add_argument("--count", type=int, default=5,
                        help="How many items to post (default 5)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would post, post nothing")
    parser.add_argument("--bank", default=BANK_FILE)
    parser.add_argument("--state", default=STATE_FILE)
    parser.add_argument("--posters-dir", default=POSTERS_DIR)
    parser.add_argument("--style", default=None,
                        choices=["kalanne", "mindset"],
                        help="Poster style (default: POSTER_STYLE env or "
                             "'kalanne'). Items may set poster_style to "
                             "override per item.")
    args = parser.parse_args(argv)

    poster_style = (args.style
                    or os.environ.get("POSTER_STYLE", "kalanne"))

    items = load_bank(args.bank)
    state = load_json(args.state, {"posted": [], "last_run": None})
    today = date.today()

    chosen = select_items(items, state, args.count, today)
    if not chosen:
        print("No items to post.", file=sys.stderr)
        return 1

    dests = configured_destinations()
    if not args.dry_run and not dests:
        print("ERROR: no destination is configured. Set TELEGRAM_BOT_TOKEN "
              "and/or FACEBOOK_PAGE_ACCESS_TOKEN (+ FACEBOOK_PAGE_ID, "
              "optionally MESSENGER_GROUP_THREAD_ID) and/or "
              "DISCORD_WEBHOOK_URL.", file=sys.stderr)
        return 1

    failures = 0
    for index, item in enumerate(chosen):
        # One Telegram join CTA per day: the 3rd selected item.
        message = compose_message(item, add_cta=(index == 2))
        image_path = os.path.join(args.posters_dir, f"{item['id']}.jpg")

        print(f"\n--- [{index + 1}/{len(chosen)}] {item['id']} "
              f"(slot {item['slot']}, {item['type']}, "
              f"caption: {item.get('caption_shape', 'short')}) ---")
        print(f"link: {item['link']}")
        print(f"poster: {image_path}")
        print(f"message:\n{message}")

        if args.dry_run:
            print("DRY RUN — nothing posted. Destinations that would be "
                  f"used (if configured): telegram, facebook, messenger, discord.")
            continue

        os.makedirs(args.posters_dir, exist_ok=True)
        attribution, book_title = poster_lines(item)
        make_poster(item["poster_text"], image_path,
                    attribution=attribution, book_title=book_title,
                    style=item.get("poster_style", poster_style),
                    highlight=item.get("highlight"),
                    underline=item.get("underline"),
                    element=element_for(book_title),
                    cover_path=cover_for(item))

        sent: list[str] = []
        if "telegram" in dests:
            ok, err = send_telegram(dests["telegram"]["token"],
                                    dests["telegram"]["channel"],
                                    message, image_path)
            print(f"telegram: {'OK' if ok else 'FAILED — ' + err}")
            if ok:
                sent.append("telegram")
            else:
                failures += 1
        if "facebook" in dests:
            ok, err = send_facebook_page(dests["facebook"]["page_id"],
                                         dests["facebook"]["token"],
                                         message, image_path)
            print(f"facebook: {'OK' if ok else 'FAILED — ' + err}")
            if ok:
                sent.append("facebook")
            else:
                failures += 1
        if "messenger" in dests:
            ok, err = send_messenger_group(dests["messenger"]["token"],
                                           dests["messenger"]["thread_id"],
                                           message, image_path)
            print(f"messenger: {'OK' if ok else 'FAILED — ' + err}")
            if ok:
                sent.append("messenger")
            else:
                failures += 1
        if "discord" in dests:
            # Discord gets the post without the "join our Telegram" CTA.
            ok, err = send_discord(dests["discord"]["webhook_url"],
                                   compose_message(item, add_cta=False),
                                   image_path)
            print(f"discord: {'OK' if ok else 'FAILED — ' + err}")
            if ok:
                sent.append("discord")
            else:
                failures += 1
        if not dests:
            print("No destination configured — item skipped.")
            failures += 1
            continue

        state.setdefault("posted", []).append({
            "id": item["id"],
            "date": today.isoformat(),
            "destinations": sent,
        })

    if not args.dry_run:
        state["last_run"] = datetime.now().isoformat(timespec="seconds")
        save_json(args.state, state)
        print(f"\nState saved to {args.state}.")

    print(f"\nDone: {len(chosen)} item(s), {failures} destination failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
