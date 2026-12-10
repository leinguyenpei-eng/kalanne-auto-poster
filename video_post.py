#!/usr/bin/env python3
"""Kalanne by Le — daily video slot.

Once a day the workflow runs this instead of post.py: it reads the public
RSS feed of the YouTube channel @leinguyenpei, picks the newest video not
shared in the last 30 days (book promo videos — the ones whose description
links to kalannestudio.com — come first), and shares it as a link to:

  - Telegram channel (TELEGRAM_BOT_TOKEN / TELEGRAM_CHANNEL)
  - Discord channel (DISCORD_WEBHOOK_URL)

Both apps show a playable YouTube preview under a link, so there is no file
to upload and no size limit. Facebook is skipped on purpose: the Page
already gets these videos as Reels through Metricool.

If the feed cannot be read or every video was shared recently, it exits 3
so the workflow falls back to a normal poster post.

Usage:
    python video_post.py --dry-run
    python video_post.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post import (FOOTER, STATE_FILE, TELEGRAM_API,  # noqa: E402
                  load_json, save_json, _split_for_discord,
                  normalize_webhook_url)

CHANNEL_ID = "UCQBro0Y8xi_EWag7aO-5k3w"  # @leinguyenpei
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
REPEAT_WINDOW_DAYS = 30
NO_VIDEO = 3

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

URL_RE = re.compile(r"https?://\S+")


def parse_feed(xml_text: str) -> list[dict]:
    """Videos in the feed, newest first: id, title, description."""
    root = ET.fromstring(xml_text)
    videos = []
    for entry in root.findall("atom:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS)
        title = entry.findtext("atom:title", default="", namespaces=NS)
        desc = entry.findtext("media:group/media:description",
                              default="", namespaces=NS)
        published = entry.findtext("atom:published", default="", namespaces=NS)
        if vid:
            videos.append({"id": vid, "title": title.strip(),
                           "description": (desc or "").strip(),
                           "published": published})
    videos.sort(key=lambda v: v["published"], reverse=True)
    return videos


def is_book_promo(video: dict) -> bool:
    return "kalannestudio.com" in video["description"].lower()


def pick_video(videos: list[dict], state: dict, today: date) -> dict | None:
    cutoff = today - timedelta(days=REPEAT_WINDOW_DAYS)
    recent = {v["id"] for v in state.get("videos_posted", [])
              if date.fromisoformat(v["date"]) > cutoff}
    fresh = [v for v in videos if v["id"] not in recent]
    promos = [v for v in fresh if is_book_promo(v)]
    return (promos or fresh or [None])[0]


def buy_link(description: str) -> str | None:
    for url in URL_RE.findall(description):
        if "kalannestudio.com" in url.lower():
            return url.rstrip(".,)")
    return None


def compose(video: dict) -> str:
    """Hook (the video's title) + buy link + the YouTube link last, so the
    apps build the player preview from it."""
    lines = [video["title"]]
    link = buy_link(video["description"])
    if link:
        lines.append(f"Read it: {link}")
    lines.append(f"https://youtube.com/shorts/{video['id']}")
    return "\n\n".join(lines) + FOOTER


def send_telegram_link(token: str, channel: str, text: str) -> tuple[bool, str]:
    resp = requests.post(TELEGRAM_API.format(token=token, method="sendMessage"),
                         data={"chat_id": channel, "text": text}, timeout=60)
    return resp.ok, "" if resp.ok else f"{resp.status_code} {resp.text[:200]}"


def send_discord_link(webhook_url: str, text: str) -> tuple[bool, str]:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        return False, "DISCORD_WEBHOOK_URL is not a Discord webhook link"
    try:
        return _send_discord_link(webhook_url, text)
    except requests.RequestException as exc:
        return False, f"webhook error: {type(exc).__name__}"


def _send_discord_link(webhook_url: str, text: str) -> tuple[bool, str]:
    for chunk in _split_for_discord(text):
        resp = requests.post(webhook_url, json={
            "content": chunk, "allowed_mentions": {"parse": []}}, timeout=60)
        if not resp.ok:
            return False, f"{resp.status_code} {resp.text[:200]}"
    return True, ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kalanne daily video slot")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--state", default=STATE_FILE)
    parser.add_argument("--feed-file", default=None,
                        help="Read the feed from a local file (testing)")
    args = parser.parse_args(argv)

    try:
        if args.feed_file:
            with open(args.feed_file, encoding="utf-8") as fh:
                xml_text = fh.read()
        else:
            resp = requests.get(FEED_URL, timeout=30)
            resp.raise_for_status()
            xml_text = resp.text
        videos = parse_feed(xml_text)
    except Exception as exc:  # feed down: fall back to a poster post
        print(f"Could not read the YouTube feed: {exc}", file=sys.stderr)
        return NO_VIDEO

    state = load_json(args.state, {"posted": [], "last_run": None})
    today = date.today()
    video = pick_video(videos, state, today)
    if not video:
        print("No video left that was not shared in the last 30 days.")
        return NO_VIDEO

    text = compose(video)
    print(f"video: {video['id']} ({'book promo' if is_book_promo(video) else 'other'})")
    print(f"message:\n{text}")
    if args.dry_run:
        print("DRY RUN — nothing posted.")
        return 0

    sent, failures = [], 0
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tg_token:
        ok, err = send_telegram_link(
            tg_token, os.environ.get("TELEGRAM_CHANNEL", "@kalannestudio"), text)
        print(f"telegram: {'OK' if ok else 'FAILED — ' + err}")
        sent.append("telegram") if ok else None
        failures += 0 if ok else 1
    discord_url = os.environ.get("DISCORD_WEBHOOK_URL")
    if discord_url:
        ok, err = send_discord_link(discord_url, text)
        print(f"discord: {'OK' if ok else 'FAILED — ' + err}")
        sent.append("discord") if ok else None
        failures += 0 if ok else 1
    if not tg_token and not discord_url:
        print("ERROR: set TELEGRAM_BOT_TOKEN and/or DISCORD_WEBHOOK_URL.",
              file=sys.stderr)
        return 1

    if sent:
        state.setdefault("videos_posted", []).append(
            {"id": video["id"], "date": today.isoformat(), "destinations": sent})
        state["last_run"] = datetime.now().isoformat(timespec="seconds")
        save_json(args.state, state)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
