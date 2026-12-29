#!/usr/bin/env python3
"""Kalanne series poster — add-on for the kalanne-auto-poster repo.

Posts the dated series (pinned index -> Quiet Restart week ->
Lessons 1-25) to the SAME Telegram channel, with the SAME bot
token/secret the daily auto-poster already uses.

Launch window: Jan 3-Feb 15, 2027, ONE post per day due from
08:00 America/Chicago (deferral window Jan 10-Feb 22 if the
Jan 2 checks fail; see SERIES_LAUNCH_CHECKLIST.md). The workflow
(post-series.yml) ships DISABLED; enabling is a separate commit
after the checklist passes.

Safety rules (panel-approved Dec 28, 2026):
  * At most ONE post per run — the earliest unsent due post.
    A late run still sends that day's post; missed posts are
    never dumped in a burst.
  * No-duplicate guard: the shared sent-log in state.json
    (series:<post_id>) is checked before sending and recorded
    after, alongside series_state.json.
  * Possibly-sent guard: an ambiguous send outcome (timeout /
    connection error, no HTTP response) is recorded in
    state.json possibly_sent and NEVER retried or fallen back
    to text-only — the post may already be live.
  * Stop rule: a duplicate series ID in the sent-log, or 2
    consecutive missed days (no series delivery by 23:59
    Chicago), sets series_paused in state.json; the poster
    then exits without posting until manually cleared.
  * Art cards in the repo are base64 TEXT (connector stores
    text only); they are decoded to a temp file at send time.
    Real binary PNGs also work unchanged.

Local check:  python3 series_post.py --dry-run
Simulation:   python3 series_post.py --dry-run --now 2027-01-03T09:00
"""
import argparse, base64, binascii, json, os, sys, tempfile
import urllib.error, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "series.json")
STATE = os.path.join(ROOT, "series_state.json")
MAIN_STATE = os.path.join(ROOT, "state.json")
API = "https://api.telegram.org/bot{token}/{method}"
CHICAGO = ZoneInfo("America/Chicago")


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


def _image_path(path):
    """Real binary image -> path. Base64-text image (how the
    connector stored the art cards) -> decoded temp file.
    Anything else -> None (send text only)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
    except OSError:
        return None
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff"):
        return path
    try:
        raw = base64.b64decode(open(path, "rb").read(), validate=False)
    except (binascii.Error, ValueError, OSError):
        return None
    if not (raw.startswith(b"\x89PNG") or raw.startswith(b"\xff\xd8\xff")):
        return None
    fd, tmp = tempfile.mkstemp(suffix=".png", prefix="kalanne-card-")
    with os.fdopen(fd, "wb") as fh:
        fh.write(raw)
    return tmp


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def _sent_log_ids(main_state):
    return [e.get("id") for e in main_state.get("sent_log", [])
            if isinstance(e, dict)]


def _due_post(posts, sent_ids, now):
    """Earliest unsent post whose due instant has arrived."""
    for p in posts:
        if p["id"] in sent_ids:
            continue
        t = datetime.fromisoformat(
            f"{p['date']}T{p['time']}").replace(
                tzinfo=ZoneInfo(p["tz"]))
        if t <= now:
            return p
        return None  # posts are in date order
    return None


def _missed_streak(posts, sent_ids, now):
    """Consecutive scheduled days before today with no series
    delivery (missed = nothing by 23:59 Chicago that day)."""
    today = now.date()
    streak = 0
    day = today - timedelta(days=1)
    scheduled = {}
    for p in posts:
        scheduled.setdefault(p["date"], []).append(p["id"])
    while day.isoformat() in scheduled:
        if any(pid in sent_ids for pid in scheduled[day.isoformat()]):
            break
        streak += 1
        day -= timedelta(days=1)
    return streak


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", default=None,
                    help="ISO timestamp override (testing)")
    a = ap.parse_args()

    data = _load_json(DATA, {"channel": "@kalannestudio", "posts": []})
    channel = os.environ.get("TELEGRAM_CHANNEL", data["channel"])
    sent = set(_load_json(STATE, []))
    main_state = _load_json(MAIN_STATE, {})
    if not isinstance(main_state, dict):
        main_state = {}
    log_ids = _sent_log_ids(main_state)
    # Sent-log is authoritative too: a post recorded there is
    # never sent again even if series_state.json was lost.
    sent |= {i.split("series:", 1)[1] for i in log_ids
             if i and i.startswith("series:")}
    now = (datetime.fromisoformat(a.now).replace(tzinfo=CHICAGO)
           if a.now else datetime.now(CHICAGO))

    # Stop rule, part 1: duplicate series ID in the sent-log.
    series_log = [i for i in log_ids if i and i.startswith("series:")]
    duplicate = len(series_log) != len(set(series_log))
    # Stop rule, part 2: 2 consecutive missed days.
    streak = _missed_streak(data["posts"], sent, now)
    if (duplicate or streak >= 2) and not main_state.get("series_paused"):
        main_state["series_paused"] = True
        main_state.setdefault("alerts", []).append({
            "at": now.isoformat(timespec="seconds"),
            "kind": "series_paused",
            "detail": ("duplicate series ID in sent-log"
                       if duplicate else
                       f"{streak} consecutive missed series days")})
        if not a.dry_run:
            _save_json(MAIN_STATE, main_state)
        print(f"STOP RULE: series paused "
              f"({'duplicate' if duplicate else f'{streak} missed days'}). "
              f"Nothing sent.")
        return 1
    if main_state.get("series_paused"):
        print("Series is PAUSED (series_paused in state.json); "
              "nothing sent. Clear manually after fixing cause.")
        return 1

    due = _due_post(data["posts"], sent, now)
    if a.dry_run:
        if due:
            print(f"DUE {due['date']} [{due['id']}] "
                  f"photo={due.get('photo')} pin={due.get('pin', False)} "
                  f"(would send this one post only)")
        else:
            print("No series post due.")
        print(f"{len(sent)} already sent, missed streak {streak}, "
              f"paused={bool(main_state.get('series_paused'))}. "
              f"Nothing sent.")
        return 0
    if due is None:
        print(f"No series post due; {len(sent)} already sent.")
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is not set")

    p = due
    res = None
    photo_path = None
    if p.get("photo"):
        photo_path = _image_path(os.path.join(ROOT, p["photo"]))
        if photo_path:
            try:
                res = call(token, "sendPhoto",
                           {"chat_id": channel, "caption": p["text"]},
                           photo_path)
            except urllib.error.HTTPError as e:
                # Definitive rejection: nothing was posted, so a
                # text-only send cannot duplicate.
                print(f"photo rejected for {p['id']} (HTTP {e.code}); "
                      f"sending text only")
                res = None
            except Exception as e:
                # Ambiguous: the photo post may already be live.
                # Never fall back, never retry.
                main_state.setdefault("possibly_sent", []).append({
                    "key": f"series:{p['id']}",
                    "destination": "telegram",
                    "at": now.isoformat(timespec="seconds"),
                    "error": f"POSSIBLY_SENT {type(e).__name__}: {e}"[:300]})
                main_state.setdefault("alerts", []).append({
                    "at": now.isoformat(timespec="seconds"),
                    "kind": "possibly_sent",
                    "detail": f"series:{p['id']} photo send outcome "
                              f"unknown; NOT retried, manual check"})
                _save_json(MAIN_STATE, main_state)
                print(f"POSSIBLY_SENT series:{p['id']} — recorded, "
                      f"not retried.")
                return 1
    if res is None:
        try:
            res = call(token, "sendMessage",
                       {"chat_id": channel, "text": p["text"]})
        except urllib.error.HTTPError as e:
            print(f"send rejected for {p['id']} (HTTP {e.code}); "
                  f"will retry next run")
            return 1
        except Exception as e:
            main_state.setdefault("possibly_sent", []).append({
                "key": f"series:{p['id']}",
                "destination": "telegram",
                "at": now.isoformat(timespec="seconds"),
                "error": f"POSSIBLY_SENT {type(e).__name__}: {e}"[:300]})
            main_state.setdefault("alerts", []).append({
                "at": now.isoformat(timespec="seconds"),
                "kind": "possibly_sent",
                "detail": f"series:{p['id']} send outcome unknown; "
                          f"NOT retried, manual check"})
            _save_json(MAIN_STATE, main_state)
            print(f"POSSIBLY_SENT series:{p['id']} — recorded, "
                  f"not retried.")
            return 1
    mid = res["result"]["message_id"]
    if p.get("pin"):
        try:
            call(token, "pinChatMessage",
                 {"chat_id": channel, "message_id": mid})
        except Exception as e:
            print(f"pin failed for {p['id']} ({e}); post is live")
    sent.add(p["id"])
    _save_json(STATE, sorted(sent))
    main_state.setdefault("sent_log", []).append({
        "id": f"series:{p['id']}", "message_id": mid,
        "at": now.isoformat(timespec="seconds")})
    _save_json(MAIN_STATE, main_state)
    print(f"sent {p['id']} -> {mid} (one post this run)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
