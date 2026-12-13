#!/usr/bin/env python3
"""Báo cáo tuần cho Kalanne auto-poster (chỉ đọc ledger, local).

Đọc state.json (deliveries[]) và in báo cáo markdown ra stdout.
Không đăng bài, không gọi mạng, không cần secret. Stdlib only.

    python weekly_report.py --state state.json \
        --week-start 2026-12-14 [--days 7] [--utm-sessions N]

Slot (vòng 5, giờ America/Chicago):
    1 = nhạc VI 06:37, 2 = sách 09:37, 3 = nhạc EN 12:07,
    4 = sách/Reel 14:37, 5 = sách 17:07.
Dead hour: không bài nào gửi thật 00:00-06:00 Chicago.
Cap 5 bài/ngày, giãn tối thiểu 60 phút/destination.

Quy ước đo (ghi rõ để không hiểu nhầm số):
- Cửa sổ tuần lọc theo `date` (ngày Chicago đã lên lịch) trong
  [week_start, week_start + days). Delivery test=True bị loại
  (có đếm số bị loại ở cuối báo cáo).
- completion % = status complete / tổng delivery trong cửa sổ.
- "Giờ gửi thật" của một bài = thời điểm `at` sớm nhất trong các
  destination có status sent. Bài/ngày thực tế và dead-hour tính
  theo lần gửi đầu tiên đó (không nhân đôi telegram+discord).
- Khoảng cách tính riêng từng destination để tham khảo, nhưng
  verdict bunching đếm SỰ KIỆN dồn theo cặp delivery liên tiếp
  (lần gửi đầu tiên cách nhau <45 phút = 1 sự kiện, vòng 10):
  một lần dồn nhận ở cả telegram lẫn discord vẫn là 1, không
  nhân đôi theo nền tảng.
- Lost slot thật đọc từ `state.lost_slots` (vòng 10) — slot mất
  hẳn có record riêng trong ledger từ vòng 7; verdict cờ đỏ
  khi ≥1 slot mất thật/tuần. `lost_slot_recovered` (slot mất
  đã bù được) báo riêng, không kích verdict.
- YouTube views/subscribers là snapshot nhập tay đầu→cuối kỳ
  kèm nguồn (--youtube-source, vd YouTube Studio Analytics);
  không có nguồn thì số chỉ tham khảo.
- Reel fallback (slot 4, Mon/Wed/Fri Chicago): delivery slot 4
  ngày Mon/Wed/Fri mà kind=book và fallback_for có giá trị
  (poster thay Reel) / tổng delivery slot 4 Mon/Wed/Fri.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import math
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

CHICAGO = ZoneInfo("America/Chicago")
ICT = ZoneInfo("Asia/Ho_Chi_Minh")
DESTINATIONS = ("telegram", "discord")

# slot -> (nhãn, giờ Chicago đã lên lịch)
SLOTS = {
    1: ("Nhạc VI", "06:37"),
    2: ("Sách", "09:37"),
    3: ("Nhạc EN", "12:07"),
    4: ("Sách/Reel", "14:37"),
    5: ("Sách", "17:07"),
}

# Ngưỡng verdict
COMPLETION_MIN_PCT = 95.0
DELAY_MEDIAN_MAX_MIN = 120
LOST_SLOT_FLAG_PER_WEEK = 1
BUNCHING_GAP_MIN = 45          # phút; dưới mức này là dồn bài
BUNCHING_FLAG_PER_WEEK = 2
DEAD_HOUR_FLAG_PCT = 20.0
UTM_MIN_SESSIONS = 30          # đủ dữ liệu để xét giảm tần suất

# Nguồn analytics đã chốt (vòng 10): Cloudflare Web Analytics
# trên kalannestudio.com; Strider xuất CSV mỗi tuần (thứ Hai,
# cho tuần pilot vừa xong) và ghi --utm-source/--utm-export-owner
# đúng hai giá trị này. Pilot chỉ đo sessions tới trang sách
# cho tới khi Stripe client_reference_id mang utm_content —
# không tuyên bố đo doanh thu trước cổng đó.
ANALYTICS_TOOL = "Cloudflare Web Analytics"
ANALYTICS_EXPORT_OWNER = "Strider"


# ---------------------------------------------------------------- helpers
def _parse_date(raw) -> date | None:
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        return None


def _parse_dt(raw) -> datetime | None:
    """ISO -> aware datetime. Naive được coi là giờ Chicago."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CHICAGO)
    return dt


def _median(values):
    return statistics.median(values) if values else None


def _p90(values):
    """Nearest-rank p90."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(0.90 * len(ordered)))
    return ordered[rank - 1]


def _fmt_num(value, suffix=""):
    if value is None:
        return "n/a"
    if float(value) == int(value):
        return f"{int(value)}{suffix}"
    return f"{value:.1f}{suffix}"


def _fmt_pct(part, whole):
    if not whole:
        return "n/a"
    return f"{100.0 * part / whole:.1f}%"


def _fmt_clock(minutes) -> str:
    if minutes is None:
        return "n/a"
    total = int(round(minutes)) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _clock_range_median(dts, tz):
    """(dải HH:MM-HH:MM, median HH:MM) theo giờ trong ngày ở tz."""
    if not dts:
        return "n/a", "n/a"
    mins = []
    for dt in dts:
        local = dt.astimezone(tz)
        mins.append(local.hour * 60 + local.minute
                    + local.second / 60.0)
    return (f"{_fmt_clock(min(mins))}–{_fmt_clock(max(mins))}",
            _fmt_clock(_median(mins)))


def _sent_events(delivery):
    """[(destination, aware datetime)] cho destination đã sent."""
    events = []
    destinations = delivery.get("destinations") or {}
    for name in DESTINATIONS:
        dest = destinations.get(name) or {}
        if dest.get("status") != "sent":
            continue
        at = _parse_dt(dest.get("at"))
        if at is not None:
            events.append((name, at))
    return events


def _first_sent(delivery):
    events = _sent_events(delivery)
    return min((at for _, at in events), default=None)


def _gaps_minutes(dts):
    ordered = sorted(dts)
    return [(b - a).total_seconds() / 60.0
            for a, b in zip(ordered, ordered[1:])]


# ---------------------------------------------------------------- report
def load_utm_csv(path: str) -> dict:
    """utm_content -> sessions. Accepts utm_content/content/
    item_id and sessions/session columns (analytics export)."""
    out = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if not row:
                continue
            key = None
            for name in ("utm_content", "content", "item_id"):
                if row.get(name):
                    key = str(row[name]).strip()
                    break
            raw = row.get("sessions", row.get("session"))
            if not key or raw in (None, ""):
                continue
            try:
                out[key] = out.get(key, 0) + int(float(raw))
            except ValueError:
                continue
    return out


def report(state: dict, week_start, days: int = 7,
           utm_sessions: int | None = None,
           utm_by_content: dict | None = None,
           followers_start: int | None = None,
           followers_end: int | None = None,
           views_per_post_start: float | None = None,
           views_per_post_end: float | None = None,
           utm_source: str | None = None,
           utm_export_owner: str | None = None,
           platform_audience: dict | None = None,
           youtube_views_start: int | None = None,
           youtube_views_end: int | None = None,
           youtube_subs_start: int | None = None,
           youtube_subs_end: int | None = None,
           youtube_source: str | None = None) -> str:
    """platform_audience (round 8): {platform: {followers_start,
    followers_end, views_per_post_start, views_per_post_end}}
    split per platform (telegram/discord never merged);
    utm_source names the analytics tool the export came from
    and utm_export_owner who exported it (owner: Strider).
    youtube_* (round 10): manual channel views/subscriber
    snapshots start->end with youtube_source provenance."""
    """Hàm thuần: ledger dict -> markdown str."""
    start = _parse_date(week_start)
    if start is None:
        raise ValueError(f"week_start không hợp lệ: {week_start!r}")
    if days <= 0:
        raise ValueError("days phải > 0")
    end = start + timedelta(days=days)  # exclusive

    deliveries, excluded_test, ignored = [], 0, 0
    for record in (state or {}).get("deliveries") or []:
        if not isinstance(record, dict):
            ignored += 1
            continue
        day = _parse_date(record.get("date"))
        if day is None or not (start <= day < end):
            if day is None:
                ignored += 1
            continue
        if record.get("test"):
            excluded_test += 1
            continue
        deliveries.append(record)

    total = len(deliveries)
    by_status = Counter(d.get("status") or "?" for d in deliveries)
    complete = by_status.get("complete", 0)
    completion_pct = (100.0 * complete / total) if total else None

    sent = [(d, _first_sent(d)) for d in deliveries]
    sent = [(d, at) for d, at in sent if at is not None]
    delays = [d["delay_minutes"] for d in deliveries
              if isinstance(d.get("delay_minutes"), (int, float))]
    delay_median = _median(delays)
    lost_recovered = sum(1 for d in deliveries
                         if d.get("lost_slot_recovered"))
    # Slot mất THẬT từ state.lost_slots (round 10): mỗi entry
    # {key: "YYYY-MM-DD:slotN", date, slot, reason}; khử trùng
    # theo key, chỉ tính ngày lịch trình trong cửa sổ.
    lost_true_keys = set()
    for entry in (state or {}).get("lost_slots") or []:
        if isinstance(entry, dict):
            day = _parse_date(entry.get("date"))
            key = entry.get("key") or (
                f"{day.isoformat()}:slot{entry.get('slot')}"
                if day else None)
        elif isinstance(entry, str):
            key = entry
            day = _parse_date(entry.split(":")[0])
        else:
            continue
        if day is not None and start <= day < end and key:
            lost_true_keys.add(str(key))
    lost_true = len(lost_true_keys)
    fallbacks = sum(1 for d in deliveries if d.get("fallback_for"))

    # Bài/ngày thực tế theo ngày Chicago của lần gửi đầu tiên.
    per_actual_day = Counter(
        at.astimezone(CHICAGO).date() for _, at in sent)
    dead_hour = [(d, at) for d, at in sent
                 if at.astimezone(CHICAGO).hour < 6]
    dead_hour_pct = (100.0 * len(dead_hour) / len(sent)
                     if sent else None)

    # Khoảng cách + bunching theo từng destination.
    dest_times = {name: [] for name in DESTINATIONS}
    for d in deliveries:
        for name, at in _sent_events(d):
            dest_times[name].append(at)
    dest_gaps = {name: _gaps_minutes(times)
                 for name, times in dest_times.items()}
    bunching = {name: sum(1 for g in gaps if g < BUNCHING_GAP_MIN)
                for name, gaps in dest_gaps.items()}
    # Verdict bunching counts EVENTS (round 10): consecutive
    # deliveries whose first sends land <45 minutes apart.
    # The same bunched pair arriving on both platforms is one
    # incident, not two; per-platform counts stay as reference.
    first_sends = sorted(at for _, at in sent)
    bunching_events = sum(
        1 for g in _gaps_minutes(first_sends)
        if g < BUNCHING_GAP_MIN)
    min_gap = {name: (min(gaps) if gaps else None)
               for name, gaps in dest_gaps.items()}

    # Reel fallback: slot 4 Mon/Wed/Fri (weekday 0/2/4).
    slot4_mwf = [d for d in deliveries
                 if d.get("slot") == 4
                 and (_parse_date(d.get("date")) is not None)
                 and _parse_date(d.get("date")).weekday() in (0, 2, 4)]
    reel_fallback = [d for d in slot4_mwf
                     if d.get("kind") == "book"
                     and d.get("fallback_for")]
    reel_count = sum(1 for d in slot4_mwf
                     if d.get("kind") == "book_reel")

    lines = []
    lines.append(f"# Báo cáo tuần auto-poster "
                 f"{start.isoformat()} → "
                 f"{(end - timedelta(days=1)).isoformat()} "
                 f"({days} ngày, America/Chicago)")
    lines.append("")
    lines.append(f"- Delivery trong cửa sổ: **{total}** "
                 f"(kỳ vọng tối đa {5 * days} = 5/ngày; "
                 f"complete {complete}, "
                 f"partial {by_status.get('partial', 0)}, "
                 f"abandoned {by_status.get('abandoned', 0)}, "
                 f"deferred {by_status.get('deferred', 0)})")
    lines.append(f"- Completion: **{_fmt_pct(complete, total)}**; "
                 f"fallback {fallbacks} "
                 f"({_fmt_pct(fallbacks, total)}); "
                 f"lost-slot recovered {lost_recovered}; "
                 f"slot mất thật (lost_slots) {lost_true}")
    lines.append(f"- Delay (delay_minutes): median "
                 f"{_fmt_num(delay_median, ' phút')}, "
                 f"p90 {_fmt_num(_p90(delays), ' phút')} "
                 f"(n={len(delays)})")
    lines.append("")

    # ---- theo slot
    lines.append("## Theo slot")
    lines.append("")
    lines.append("| Slot | Lịch CST | n | Completion | Fallback | "
                 "Lost-rec. | Delay median/p90 | Gửi thật CST "
                 "(dải / median) | Gửi thật ICT (dải / median) | "
                 "Gap nhỏ nhất cùng destination |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for slot in sorted(SLOTS):
        label, scheduled = SLOTS[slot]
        rows = [d for d in deliveries if d.get("slot") == slot]
        n = len(rows)
        done = sum(1 for d in rows if d.get("status") == "complete")
        fb = sum(1 for d in rows if d.get("fallback_for"))
        lost = sum(1 for d in rows if d.get("lost_slot_recovered"))
        slot_delays = [d["delay_minutes"] for d in rows
                       if isinstance(d.get("delay_minutes"),
                                     (int, float))]
        firsts = [at for at in (_first_sent(d) for d in rows)
                  if at is not None]
        cst_range, cst_med = _clock_range_median(firsts, CHICAGO)
        ict_range, ict_med = _clock_range_median(firsts, ICT)
        slot_dest = defaultdict(list)
        for d in rows:
            for name, at in _sent_events(d):
                slot_dest[name].append(at)
        slot_min_gaps = [min(_gaps_minutes(times))
                         for times in slot_dest.values()
                         if len(times) >= 2]
        lines.append(
            f"| {slot} {label} | {scheduled} | {n} | "
            f"{_fmt_pct(done, n)} ({done}/{n}) | "
            f"{fb} ({_fmt_pct(fb, n)}) | {lost} | "
            f"{_fmt_num(_median(slot_delays))}/"
            f"{_fmt_num(_p90(slot_delays))} phút | "
            f"{cst_range} / {cst_med} | {ict_range} / {ict_med} | "
            f"{_fmt_num(min(slot_min_gaps) if slot_min_gaps else None, ' phút')} |")
    lines.append("")
    lines.append("_Giờ gửi thật = lần gửi đầu tiên của mỗi bài "
                 "(destination sent sớm nhất); gap trong bảng slot "
                 "chỉ tính các lần gửi cùng slot + cùng destination "
                 "— bunching thật xem mục Tổng._")
    lines.append("")

    # ---- tổng
    lines.append("## Tổng")
    lines.append("")
    lines.append("Bài/ngày thực tế (theo ngày Chicago gửi thật):")
    lines.append("")
    actual_days = sorted(set(
        [start + timedelta(days=i) for i in range(days)]
        + list(per_actual_day)))
    for day in actual_days:
        count = per_actual_day.get(day, 0)
        note = ""
        if not (start <= day < end):
            note = " (ngoài cửa sổ lịch — gửi trễ/trước)"
        if count > 5:
            note += " ⚠️ vượt cap 5/ngày"
        lines.append(f"- {day.isoformat()} "
                     f"({day.strftime('%a')}): {count} bài{note}")
    lines.append(f"- Trung bình: {len(sent) / days:.2f} bài/ngày "
                 f"({len(sent)} bài đã gửi / {days} ngày)")
    lines.append(f"- Dead-hour violations (gửi thật 00:00–06:00 "
                 f"Chicago): **{len(dead_hour)}**"
                 + (f" ({dead_hour_pct:.1f}% bài đã gửi)"
                    if dead_hour_pct is not None else ""))
    for d, at in sorted(dead_hour, key=lambda pair: pair[1]):
        lines.append(f"  - slot {d.get('slot')} "
                     f"{d.get('kind')}/{d.get('lang')} "
                     f"lịch {d.get('date')} gửi "
                     f"{at.astimezone(CHICAGO).strftime('%Y-%m-%d %H:%M')} CST"
                     f" / {at.astimezone(ICT).strftime('%H:%M')} ICT")
    lines.append(f"- Abandoned {by_status.get('abandoned', 0)}, "
                 f"partial {by_status.get('partial', 0)}, "
                 f"deferred {by_status.get('deferred', 0)}")
    for name in DESTINATIONS:
        lines.append(f"- {name}: {len(dest_times[name])} lần gửi, "
                     f"gap nhỏ nhất "
                     f"{_fmt_num(min_gap[name], ' phút')}, "
                     f"bunching <{BUNCHING_GAP_MIN} phút: "
                     f"{bunching[name]} lần (tham khảo)")
    lines.append(f"- Sự kiện dồn bài (cặp delivery liên tiếp, "
                 f"lần gửi đầu cách nhau <{BUNCHING_GAP_MIN} "
                 f"phút): **{bunching_events}** — verdict đếm "
                 f"sự kiện này, không cộng hai nền tảng")
    if lost_true:
        lines.append("- Slot mất thật trong cửa sổ: "
                     + ", ".join(sorted(lost_true_keys)))
    lines.append(f"- Reel fallback slot 4 Mon/Wed/Fri: "
                 f"{len(reel_fallback)}/{len(slot4_mwf)} "
                 f"({_fmt_pct(len(reel_fallback), len(slot4_mwf))}) "
                 f"poster thay Reel; book_reel thật: {reel_count}; "
                 f"tỉ lệ dự kiến 0% (9 Reel enabled, 3 slot/tuần, "
                 f"cửa sổ 14 ngày cần 6) — fallback là tín hiệu "
                 f"lỗi, không phải nhịp thường")
    lines.append("")

    # ---- verdict
    def verdict(ok, text):
        mark = "✅ PASS" if ok else "❌ FAIL"
        return f"- {mark} — {text}"

    lines.append("## Verdict theo ngưỡng")
    lines.append("")
    if completion_pct is None:
        lines.append("- ⚠️ Chưa đủ dữ liệu — completion "
                     "(không có delivery trong cửa sổ)")
    else:
        lines.append(verdict(
            completion_pct >= COMPLETION_MIN_PCT,
            f"completion {completion_pct:.1f}% "
            f"(ngưỡng ≥{COMPLETION_MIN_PCT:.0f}%)"))
    if delay_median is None:
        lines.append("- ⚠️ Chưa đủ dữ liệu — delay median")
    else:
        lines.append(verdict(
            delay_median <= DELAY_MEDIAN_MAX_MIN,
            f"delay median {_fmt_num(delay_median, ' phút')} "
            f"(ngưỡng ≤{DELAY_MEDIAN_MAX_MIN} phút = 2h; "
            f"p90 {_fmt_num(_p90(delays), ' phút')})"))
    lines.append(verdict(
        lost_true < LOST_SLOT_FLAG_PER_WEEK,
        f"slot mất thật {lost_true}/tuần từ lost_slots "
        f"(cờ đỏ khi ≥{LOST_SLOT_FLAG_PER_WEEK}/tuần; "
        f"lost-slot recovered {lost_recovered} báo riêng, "
        f"không kích verdict)"))
    lines.append(verdict(
        bunching_events < BUNCHING_FLAG_PER_WEEK,
        f"bunching <{BUNCHING_GAP_MIN} phút: {bunching_events} "
        f"sự kiện/tuần (cờ đỏ khi ≥{BUNCHING_FLAG_PER_WEEK}"
        f"/tuần; đếm theo cặp delivery, không nhân đôi nền "
        f"tảng — tham khảo telegram {bunching['telegram']}, "
        f"discord {bunching['discord']})"))
    if dead_hour_pct is None:
        lines.append("- ⚠️ Chưa đủ dữ liệu — dead-hour "
                     "(chưa có bài gửi thật)")
    else:
        lines.append(verdict(
            dead_hour_pct <= DEAD_HOUR_FLAG_PCT,
            f"dead-hour {len(dead_hour)}/{len(sent)} = "
            f"{dead_hour_pct:.1f}% (cờ đỏ khi "
            f">{DEAD_HOUR_FLAG_PCT:.0f}%)"))
    lines.append(f"- ℹ️ Reel fallback rate slot 4 Mon/Wed/Fri: "
                 f"{_fmt_pct(len(reel_fallback), len(slot4_mwf))} "
                 f"({len(reel_fallback)}/{len(slot4_mwf)}) so với "
                 f"dự kiến 0% cấu trúc (9 Reel enabled / 3 slot "
                 f"mỗi tuần / cửa sổ lặp 14 ngày cần 6 Reel); "
                 f"bất kỳ fallback nào cũng là tín hiệu lỗi "
                 f"(Reel DEAD/không verified, kho compliant cạn, "
                 f"cooldown) cần xem nguyên nhân, không phải "
                 f"tỉ lệ thường được chấp nhận")
    lines.append("")

    # ---- đo lường / tần suất
    lines.append("## Đo lường & tần suất")
    lines.append("")
    lines.append("- Chỉ số chính: **UTM sessions/bài** "
                 "(sessions từ link UTM của bài đăng / số bài "
                 "complete). Nguồn analytics đã chốt: "
                 f"**{ANALYTICS_TOOL}**; {ANALYTICS_EXPORT_OWNER} "
                 "xuất CSV mỗi tuần (thứ Hai, cho tuần vừa xong). "
                 "Pilot chỉ đo **sessions tới trang sách** cho "
                 "tới khi Stripe `client_reference_id` mang "
                 "`utm_content` — chưa đo doanh thu.")
    # YouTube channel snapshot (round 10): half the goal is
    # pulling audience to the channel, so weekly views/subs
    # are recorded next to UTM, manual entry with provenance.
    yt_pairs = (("YouTube views kênh", youtube_views_start,
                 youtube_views_end),
                ("YouTube subscribers", youtube_subs_start,
                 youtube_subs_end))
    yt_any = any(v is not None for _, a, b in yt_pairs
                 for v in (a, b))
    for label, y_start, y_end in yt_pairs:
        if y_start is not None and y_end is not None:
            lines.append(f"- {label} đầu→cuối kỳ: {y_start} → "
                         f"{y_end} ({y_end - y_start:+d})")
        elif y_start is not None or y_end is not None:
            lines.append(f"- {label}: thiếu một mốc đầu/cuối "
                         f"(start={y_start}, end={y_end}) — "
                         f"chưa tính được thay đổi")
    if yt_any:
        lines.append("- Nguồn số YouTube: "
                     + (youtube_source or
                        "CHƯA GHI nguồn (--youtube-source, vd "
                        "YouTube Studio Analytics) — số chỉ "
                        "tham khảo"))
    else:
        lines.append("- YouTube views/subscribers: chưa nhập "
                     "snapshot tuần này (--youtube-views-start/"
                     "end, --youtube-subs-start/end, "
                     "--youtube-source).")
    utm_by_content = utm_by_content or {}
    if utm_sessions is None and utm_by_content:
        utm_sessions = sum(utm_by_content.values())
    if utm_sessions is None:
        lines.append("- UTM sessions tuần này: chưa nhập "
                     "(--utm-sessions hoặc --utm-csv).")
    else:
        per_post = (utm_sessions / complete) if complete else None
        lines.append(f"- UTM sessions tuần này: {utm_sessions}"
                     + (f" = {per_post:.2f} sessions/bài "
                        f"({complete} bài complete)"
                        if per_post is not None else
                        " (chưa có bài complete để chia)"))
    if utm_sessions is not None:
        lines.append(
            "- Nguồn UTM: "
            + (utm_source or "CHƯA GHI nguồn analytics "
               "(--utm-source) — số chưa đủ provenance để xét "
               "tần suất")
            + "; chủ xuất: "
            + (utm_export_owner or "CHƯA GHI (--utm-export-owner; "
               "chủ xuất mặc định Strider, xuất mỗi tuần từ "
               "analytics của website)"))
    if utm_by_content:
        # Sessions/post by slot and by book, matched on
        # utm_content == delivery item_id (round 6).
        by_slot_sessions, by_slot_posts = Counter(), Counter()
        by_book_sessions, by_book_posts = Counter(), Counter()
        matched = set()
        for d in deliveries:
            if d.get("status") != "complete":
                continue
            content = str(d.get("item_id"))
            sessions = utm_by_content.get(content, 0)
            if content in utm_by_content:
                matched.add(content)
            by_slot_sessions[d.get("slot")] += sessions
            by_slot_posts[d.get("slot")] += 1
            book = d.get("book_id")
            if not book:
                m = re.search(
                    r"kalannestudio\.com/books/([a-z0-9-]+)",
                    d.get("text") or "")
                book = m.group(1) if m else "(thư viện/không sách)"
            by_book_sessions[book] += sessions
            by_book_posts[book] += 1
        lines.append("")
        lines.append("UTM sessions/bài theo slot:")
        lines.append("")
        lines.append("| Slot | Sessions | Bài complete | "
                     "Sessions/bài |")
        lines.append("|---|---|---|---|")
        for slot in sorted(SLOTS):
            posts = by_slot_posts.get(slot, 0)
            sess = by_slot_sessions.get(slot, 0)
            lines.append(
                f"| {slot} {SLOTS[slot][0]} | {sess} | {posts} | "
                f"{sess / posts:.2f} |" if posts else
                f"| {slot} {SLOTS[slot][0]} | {sess} | 0 | n/a |")
        lines.append("")
        lines.append("UTM sessions/bài theo cuốn sách:")
        lines.append("")
        lines.append("| Sách | Sessions | Bài complete | "
                     "Sessions/bài |")
        lines.append("|---|---|---|---|")
        for book in sorted(by_book_posts,
                           key=lambda b: -by_book_sessions[b]):
            posts = by_book_posts[book]
            sess = by_book_sessions[book]
            lines.append(f"| {book} | {sess} | {posts} | "
                         f"{sess / posts:.2f} |")
        unmatched = {k: v for k, v in utm_by_content.items()
                     if k not in matched}
        if unmatched:
            lines.append("")
            lines.append("- UTM content không khớp bài complete "
                         "trong cửa sổ: " + ", ".join(
                             f"{k}={v}" for k, v in
                             sorted(unmatched.items())))
        lines.append("")
    # Audience fatigue, SPLIT per platform (round 8):
    # telegram followers/views and discord members/views are
    # never merged into one number. Legacy combined args are
    # reported as legacy only and cannot drive the verdict
    # when platform data exists.
    audience = {}
    for name in DESTINATIONS:
        data = (platform_audience or {}).get(name) or {}
        f_start, f_end = data.get("followers_start"), data.get("followers_end")
        v_start = data.get("views_per_post_start")
        v_end = data.get("views_per_post_end")
        delta = (f_end - f_start) if f_start is not None and f_end is not None else None
        drop = (100.0 * (v_start - v_end) / v_start
                if v_start and v_end is not None else None)
        audience[name] = {"delta": delta, "drop": drop}
        label = "Telegram followers" if name == "telegram" else "Discord members"
        if delta is not None:
            lines.append(f"- {label} đầu→cuối kỳ: {f_start} → "
                         f"{f_end} ({delta:+d})")
        if drop is not None:
            lines.append(f"- {name} views/bài đầu→cuối kỳ: "
                         f"{v_start:g} → {v_end:g} "
                         f"(giảm {drop:.1f}%)")
    has_platform = any(v["delta"] is not None or v["drop"] is not None
                       for v in audience.values())
    follower_delta = views_drop_pct = None
    if not has_platform:
        if followers_start is not None and followers_end is not None:
            follower_delta = followers_end - followers_start
            lines.append(f"- Followers đầu→cuối kỳ (legacy, chưa "
                         f"tách nền tảng): {followers_start} → "
                         f"{followers_end} ({follower_delta:+d})")
        if views_per_post_start and views_per_post_end is not None:
            views_drop_pct = 100.0 * (
                views_per_post_start - views_per_post_end) / \
                views_per_post_start
            lines.append(f"- Views/bài đầu→cuối kỳ (legacy, chưa "
                         f"tách nền tảng): "
                         f"{views_per_post_start:g} → "
                         f"{views_per_post_end:g} "
                         f"(giảm {views_drop_pct:.1f}%)")
    tired_platforms = [name for name, v in audience.items()
                       if v["delta"] is not None and v["delta"] < 0
                       and v["drop"] is not None and v["drop"] > 40]
    one_bad = [name for name, v in audience.items()
               if (v["delta"] is not None and v["delta"] < 0)
               or (v["drop"] is not None and v["drop"] > 40)]
    utm_provenance_ok = bool(utm_source and utm_export_owner)
    if utm_sessions is None or utm_sessions < UTM_MIN_SESSIONS:
        lines.append(f"- Verdict tần suất: **chưa đủ dữ liệu, "
                     f"kéo dài đo** (cần ≥{UTM_MIN_SESSIONS} UTM "
                     f"sessions mới xét giảm tần suất); "
                     f"giảm tần suất là đề xuất Trang duyệt, "
                     f"không tự động.")
    elif not utm_provenance_ok:
        lines.append("- Verdict tần suất: **chưa xét được — UTM "
                     "thiếu provenance** (ghi --utm-source nguồn "
                     "analytics và --utm-export-owner chủ xuất; "
                     "chủ xuất mặc định Strider).")
    elif tired_platforms:
        lines.append("- Verdict mệt khán giả: **có dấu hiệu mệt ở "
                     + ", ".join(tired_platforms)
                     + "** (mất followers/members và views/bài "
                     "giảm >40% trên cùng nền tảng) — đề xuất "
                     "Trang duyệt giảm tần suất theo thứ tự cắt "
                     "dưới đây; không tự động giảm.")
    elif one_bad:
        lines.append("- Verdict mệt khán giả: **theo dõi thêm ở "
                     + ", ".join(one_bad)
                     + "** (một chỉ số xấu trên nền tảng đó) "
                     "— giữ 5 bài/ngày, đo thêm một kỳ.")
    elif has_platform:
        lines.append("- Verdict mệt khán giả: **chưa thấy mệt** "
                     "(followers/members + views từng nền tảng "
                     "ổn) — giữ 5 bài/ngày.")
    elif follower_delta is not None and follower_delta < 0 \
            and views_drop_pct is not None and views_drop_pct > 40:
        lines.append("- Verdict mệt khán giả: **có dấu hiệu mệt "
                     "(legacy chưa tách nền tảng)** — nhập số "
                     "tách telegram/discord trước khi đề xuất "
                     "Trang giảm tần suất.")
    elif follower_delta is None and views_drop_pct is None:
        lines.append(f"- Verdict tần suất: đã đủ "
                     f"≥{UTM_MIN_SESSIONS} UTM sessions để xét "
                     f"giảm tần suất; nhập followers/members + "
                     f"views đầu-cuối TÁCH theo telegram/discord "
                     f"để xét mệt khán giả. Giảm tần suất là đề "
                     f"xuất Trang duyệt, không tự động.")
    else:
        lines.append("- Verdict mệt khán giả: **chưa thấy mệt "
                     "(legacy)** — giữ 5 bài/ngày.")
    lines.append("- Thứ tự cắt nếu Trang duyệt giảm: 5→4 bỏ slot 5 "
                 "(sách cuối ngày 17:07); 4→2 giữ một sách/Reel + "
                 "một nhạc, nhạc xen kẽ EN/VI.")
    if excluded_test or ignored:
        lines.append("")
        lines.append(f"_Đã loại {excluded_test} delivery test, "
                     f"bỏ qua {ignored} record không đọc được._")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Báo cáo tuần auto-poster từ ledger state.json "
                    "(chỉ đọc, in markdown ra stdout)")
    parser.add_argument("--state", required=True,
                        help="đường dẫn state.json")
    parser.add_argument("--week-start", required=True,
                        help="ngày bắt đầu YYYY-MM-DD (Chicago)")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--utm-sessions", type=int, default=None,
                        help="UTM sessions trong tuần (nếu đã đo)")
    parser.add_argument("--utm-csv", default=None,
                        help="CSV utm_content,sessions từ analytics")
    parser.add_argument("--followers-start", type=int, default=None)
    parser.add_argument("--followers-end", type=int, default=None)
    parser.add_argument("--views-per-post-start", type=float,
                        default=None)
    parser.add_argument("--views-per-post-end", type=float,
                        default=None)
    parser.add_argument("--utm-source", default=None,
                        help="nguồn analytics của UTM export "
                             "(vd Cloudflare Web Analytics/GA4)")
    parser.add_argument("--utm-export-owner", default=None,
                        help="chủ xuất UTM (mặc định Strider)")
    parser.add_argument("--youtube-views-start", type=int,
                        default=None,
                        help="views kênh YouTube đầu kỳ (nhập tay)")
    parser.add_argument("--youtube-views-end", type=int,
                        default=None)
    parser.add_argument("--youtube-subs-start", type=int,
                        default=None,
                        help="subscribers đầu kỳ (nhập tay)")
    parser.add_argument("--youtube-subs-end", type=int,
                        default=None)
    parser.add_argument("--youtube-source", default=None,
                        help="nguồn số YouTube (vd YouTube "
                             "Studio Analytics)")
    for _name in DESTINATIONS:
        parser.add_argument(f"--{_name}-followers-start",
                            type=int, default=None)
        parser.add_argument(f"--{_name}-followers-end",
                            type=int, default=None)
        parser.add_argument(f"--{_name}-views-per-post-start",
                            type=float, default=None)
        parser.add_argument(f"--{_name}-views-per-post-end",
                            type=float, default=None)
    args = parser.parse_args(argv)
    if args.days <= 0:
        parser.error("--days phải > 0")
    if args.utm_sessions is not None and args.utm_sessions < 0:
        parser.error("--utm-sessions phải ≥ 0")
    try:
        week_start = date.fromisoformat(args.week_start)
    except ValueError:
        parser.error("--week-start phải dạng YYYY-MM-DD")
    with open(args.state, encoding="utf-8") as fh:
        state = json.load(fh)
    utm_by_content = load_utm_csv(args.utm_csv) \
        if args.utm_csv else None
    sys.stdout.write(report(
        state, week_start, days=args.days,
        utm_sessions=args.utm_sessions,
        utm_by_content=utm_by_content,
        followers_start=args.followers_start,
        followers_end=args.followers_end,
        views_per_post_start=args.views_per_post_start,
        views_per_post_end=args.views_per_post_end,
        utm_source=args.utm_source,
        utm_export_owner=args.utm_export_owner,
        youtube_views_start=args.youtube_views_start,
        youtube_views_end=args.youtube_views_end,
        youtube_subs_start=args.youtube_subs_start,
        youtube_subs_end=args.youtube_subs_end,
        youtube_source=args.youtube_source,
        platform_audience={
            name: {
                "followers_start": getattr(
                    args, f"{name}_followers_start"),
                "followers_end": getattr(
                    args, f"{name}_followers_end"),
                "views_per_post_start": getattr(
                    args, f"{name}_views_per_post_start"),
                "views_per_post_end": getattr(
                    args, f"{name}_views_per_post_end"),
            } for name in DESTINATIONS}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
