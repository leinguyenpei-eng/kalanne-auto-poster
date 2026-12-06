#!/usr/bin/env python3
"""Kalanne series poster — add-on for the existing kalanne-auto-poster repo.

Posts the dated series (pinned index -> Quiet Restart week -> Lessons 1-25)
to the SAME Telegram channel, with the SAME bot token/secret the daily
auto-poster already uses. It does not touch content_bank.json, post.py or
state.json; its own memory is series_state.json.

Runs on GitHub Actions (post-series.yml) once a day; sends every series post
whose date has arrived (08:00 America/Chicago) and that has not been sent.

Local check:  python3 series_post.py --dry-run
"""
import argparse, json, os, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "series.json")
STATE = os.path.join(ROOT, "series_state.json")
API = "https://api.telegram.org/bot{token}/{method}"

def call(token, method, fields, photo_path=None):
    url = API.format(token=token, method=method)
    if photo_path:
        import uuid
        b = uuid.uuid4().hex
        body = b""
        for k, v in fields.items():
            body += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        with open(photo_path, "rb") as fh:
            body += (f"--{b}\r\nContent-Disposition: form-data; name=\"photo\"; "
                     f"filename=\"{os.path.basename(photo_path)}\"\r\nContent-Type: image/png\r\n\r\n").encode() + fh.read() + b"\r\n"
        body += f"--{b}--\r\n".encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    else:
        req = urllib.request.Request(url, data=json.dumps(fields).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def _is_image(path):
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
        return head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff")
    except OSError:
        return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    data = json.load(open(DATA))
    channel = os.environ.get("TELEGRAM_CHANNEL", data["channel"])
    sent = set(json.load(open(STATE))) if os.path.exists(STATE) else set()
    now = datetime.now(ZoneInfo("America/Chicago"))
    due = []
    for p in data["posts"]:
        if p["id"] in sent:
            continue
        t = datetime.fromisoformat(f"{p['date']}T{p['time']}").replace(tzinfo=ZoneInfo(p["tz"]))
        if t <= now:
            due.append(p)
    if a.dry_run:
        for p in due:
            print(f"DUE {p['date']} [{p['id']}] photo={p.get('photo')} pin={p.get('pin', False)}")
        print(f"{len(due)} due, {len(sent)} already sent. Nothing sent.")
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is not set")
    for p in due:
        res = None
        if p.get("photo"):
            photo_path = os.path.join(ROOT, p["photo"])
            if _is_image(photo_path):
                try:
                    res = call(token, "sendPhoto", {"chat_id": channel, "caption": p["text"]},
                               photo_path)
                except Exception as e:
                    print(f"photo failed for {p['id']} ({e}); sending text only")
                    res = None
        if res is None:
            res = call(token, "sendMessage", {"chat_id": channel, "text": p["text"]})
        mid = res["result"]["message_id"]
        if p.get("pin"):
            call(token, "pinChatMessage", {"chat_id": channel, "message_id": mid})
        sent.add(p["id"])
        json.dump(sorted(sent), open(STATE, "w"), indent=2)
        print(f"sent {p['id']} -> {mid}")
    print(f"done: {len(due)} post(s)")

if __name__ == "__main__":
    main()
