#!/usr/bin/env python3
"""Tests weekly_report: ledger mẫu tự dựng, không mạng/secret."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import weekly_report  # noqa: E402

CHICAGO = ZoneInfo("America/Chicago")
MON = date(2026, 12, 14)  # Monday
SLOT_TIME = {1: (6, 37), 2: (9, 37), 3: (12, 7), 4: (14, 37),
             5: (17, 7)}
SLOT_KIND = {1: ("music", "vi"), 2: ("book", "en"),
             3: ("music", "en"), 4: ("book", "en"),
             5: ("book", "en")}


def delivery(day, slot, *, status="complete", delay=10, kind=None,
             lang=None, sent_at=None, fallback_for=None, lost=False,
             test=False, defer_reason=None):
    kind, lang = kind or SLOT_KIND[slot][0], lang or SLOT_KIND[slot][1]
    hour, minute = SLOT_TIME[slot]
    scheduled = datetime(day.year, day.month, day.day, hour, minute,
                         tzinfo=CHICAGO)
    if sent_at is None and status == "complete":
        sent_at = scheduled + timedelta(minutes=delay)
    destinations = {}
    for name in ("telegram", "discord"):
        if sent_at is not None and status in ("complete", "partial"):
            at = sent_at + (timedelta(minutes=1)
                            if name == "discord" else timedelta())
            destinations[name] = {
                "status": "sent", "attempts": 1,
                "at": at.isoformat(timespec="seconds"),
                "error": None, "parts": {"sent": ["text"]}}
        else:
            destinations[name] = {
                "status": "pending", "attempts": 0, "at": None,
                "error": None, "parts": {"sent": []}}
    if status == "partial":  # chỉ telegram gửi được
        destinations["discord"] = {
            "status": "failed", "attempts": 3, "at": None,
            "error": "boom", "parts": {"sent": []}}
    return {
        "key": f"{day.isoformat()}:{slot}:{kind}:item-{slot}",
        "date": day.isoformat(), "slot": slot, "kind": kind,
        "lang": lang, "item_id": f"item-{slot}", "book_id": None,
        "test": test, "status": status,
        "scheduled_for": scheduled.isoformat(timespec="seconds"),
        "delay_minutes": delay, "lost_slot_recovered": lost,
        "fallback_for": fallback_for, "defer_reason": defer_reason,
        "created_at": scheduled.isoformat(timespec="seconds"),
        "updated_at": scheduled.isoformat(timespec="seconds"),
        "destinations": destinations,
    }


def full_week(**overrides):
    rows = []
    for offset in range(7):
        day = MON + timedelta(days=offset)
        for slot in range(1, 6):
            kw = dict(overrides)
            if slot == 4 and day.weekday() in (0, 2, 4):
                kw.setdefault("kind", "book_reel")
            rows.append(delivery(day, slot, **kw))
    return {"deliveries": rows}


class WeeklyReportTests(unittest.TestCase):
    def test_monday_fixture(self):
        self.assertEqual(MON.weekday(), 0)

    def test_full_week_all_slots(self):
        out = weekly_report.report(full_week(), MON)
        self.assertIn("Delivery trong cửa sổ: **35**", out)
        self.assertIn("Completion: **100.0%**", out)
        self.assertIn("| 1 Nhạc VI | 06:37 | 7 | 100.0% (7/7)", out)
        self.assertIn("| 4 Sách/Reel | 14:37 | 7 |", out)
        self.assertIn("2026-12-14 (Mon): 5 bài", out)
        self.assertIn("Trung bình: 5.00 bài/ngày", out)
        self.assertIn("Dead-hour violations", out)
        self.assertIn("**0**", out)
        self.assertIn("✅ PASS — completion 100.0%", out)
        # Reel thật cả 3 ngày Mon/Wed/Fri, không fallback
        self.assertIn("Reel fallback slot 4 Mon/Wed/Fri: 0/3", out)

    def test_ict_conversion_slot1(self):
        # 06:37 CST + delay 10 = 06:47 CST = 19:47 ICT
        out = weekly_report.report(full_week(), MON)
        self.assertIn("06:47–06:47 / 06:47", out)
        self.assertIn("19:47–19:47 / 19:47", out)

    def test_delay_median_p90(self):
        rows = [delivery(MON, slot, delay=d) for slot, d in
                zip(range(1, 6), [0, 10, 20, 30, 1000])]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("median 20 phút, p90 1000 phút", out)
        self.assertIn("✅ PASS — delay median 20 phút", out)

    def test_delay_median_fail(self):
        out = weekly_report.report(full_week(delay=300), MON)
        self.assertIn("❌ FAIL — delay median 300 phút", out)

    def test_completion_fail_and_status_counts(self):
        rows = [delivery(MON, 1),
                delivery(MON, 2, status="abandoned", sent_at=None),
                delivery(MON, 3, status="partial"),
                delivery(MON, 4, status="deferred", sent_at=None,
                         defer_reason="dead_hour_cst_02"),
                delivery(MON, 5)]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("Completion: **40.0%**", out)
        self.assertIn("Abandoned 1, partial 1, deferred 1", out)
        self.assertIn("❌ FAIL — completion 40.0%", out)

    def test_fallback_and_reel_fallback_rate(self):
        state = full_week()
        for row in state["deliveries"]:
            if row["slot"] == 4 and row["date"] == "2026-12-14":
                row["kind"] = "book"          # poster thay Reel
                row["fallback_for"] = "book_reel"
            if row["slot"] == 3 and row["date"] == "2026-12-15":
                row["kind"] = "book"
                row["fallback_for"] = "video"
        out = weekly_report.report(state, MON)
        self.assertIn("fallback 2 (5.7%)", out)
        self.assertIn("Reel fallback slot 4 Mon/Wed/Fri: 1/3 "
                      "(33.3%)", out)
        self.assertIn("book_reel thật: 2", out)

    def test_lost_slot_recovered_flag(self):
        # Round 10: recovered no longer fires the verdict; only
        # truly lost slots in state.lost_slots do.
        state = full_week()
        state["deliveries"][0]["lost_slot_recovered"] = True
        out = weekly_report.report(state, MON)
        self.assertIn("lost-slot recovered 1", out)
        self.assertIn("✅ PASS — slot mất thật 0/tuần", out)
        self.assertNotIn("❌ FAIL — lost slot", out)

    def test_dead_hour_violation(self):
        rows = []
        for slot in range(1, 6):
            sent = datetime(2026, 12, 14, 2, 0, tzinfo=CHICAGO) \
                + timedelta(hours=slot)  # 03:00..07:00, 3 bài <06:00
            rows.append(delivery(MON, slot, sent_at=sent, delay=600))
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("Dead-hour violations (gửi thật 00:00–06:00 "
                      "Chicago): **3** (60.0% bài đã gửi)", out)
        self.assertIn("❌ FAIL — dead-hour 3/5 = 60.0%", out)
        self.assertIn("slot 1 music/vi lịch 2026-12-14 gửi "
                      "2026-12-14 03:00 CST / 16:00 ICT", out)

    def test_bunching_and_min_gap(self):
        base = datetime(2026, 12, 14, 9, 0, tzinfo=CHICAGO)
        rows = [delivery(MON, slot,
                         sent_at=base + timedelta(minutes=30 * i),
                         delay=0)
                for i, slot in enumerate(range(1, 6))]
        # Round 10: 4 consecutive pairs 30 min apart = 4 events
        # (per-platform counts 4+4 are reference only).
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("telegram: 5 lần gửi, gap nhỏ nhất 30 phút, "
                      "bunching <45 phút: 4 lần", out)
        self.assertIn("❌ FAIL — bunching <45 phút: 4 sự kiện/tuần",
                      out)

    def test_no_bunching_full_week(self):
        out = weekly_report.report(full_week(), MON)
        self.assertIn("✅ PASS — bunching <45 phút: 0 sự kiện/tuần",
                      out)
        # gap nhỏ nhất toàn cục: slot4 14:47 -> slot5 17:17 = 150'
        self.assertIn("gap nhỏ nhất 150 phút", out)

    def test_utm_insufficient_default_and_low(self):
        for utm in (None, 0, 29):
            out = weekly_report.report(full_week(), MON,
                                       utm_sessions=utm)
            self.assertIn("chưa đủ dữ liệu, kéo dài đo", out)
            self.assertIn("đề xuất Trang duyệt, không tự động", out)
            self.assertIn("5→4 bỏ slot 5", out)
            self.assertIn("4→2 giữ một sách/Reel + một nhạc, "
                          "nhạc xen kẽ EN/VI", out)

    def test_utm_enough_sessions_per_post(self):
        out = weekly_report.report(full_week(), MON, utm_sessions=70,
            utm_source="Cloudflare Web Analytics",
            utm_export_owner="Strider")
        self.assertIn("UTM sessions tuần này: 70 = 2.00 "
                      "sessions/bài (35 bài complete)", out)
        self.assertIn("đã đủ ≥30 UTM sessions để xét giảm tần suất",
                      out)
        self.assertNotIn("chưa đủ dữ liệu, kéo dài đo", out)

    def test_test_and_out_of_window_excluded(self):
        state = full_week()
        state["deliveries"].append(delivery(MON, 1, test=True))
        state["deliveries"].append(
            delivery(MON - timedelta(days=1), 1))
        state["deliveries"].append(
            delivery(MON + timedelta(days=7), 1))
        out = weekly_report.report(state, MON)
        self.assertIn("Delivery trong cửa sổ: **35**", out)
        self.assertIn("Đã loại 1 delivery test", out)

    def test_actual_day_counts_late_send_next_day(self):
        late = datetime(2026, 12, 15, 1, 30, tzinfo=CHICAGO)
        rows = [delivery(MON, 5, sent_at=late, delay=500)]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("2026-12-14 (Mon): 0 bài", out)
        self.assertIn("2026-12-15 (Tue): 1 bài "
                      "(ngoài cửa sổ lịch", out)

    def test_empty_state_no_crash(self):
        out = weekly_report.report({}, MON)
        self.assertIn("Delivery trong cửa sổ: **0**", out)
        self.assertIn("⚠️ Chưa đủ dữ liệu — completion", out)
        self.assertIn("chưa đủ dữ liệu, kéo dài đo", out)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(full_week(), fh)
            proc = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "weekly_report.py"),
                 "--state", path, "--week-start", "2026-12-14",
                 "--days", "7", "--utm-sessions", "45"],
                capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("# Báo cáo tuần auto-poster 2026-12-14 → "
                      "2026-12-20", proc.stdout)
        self.assertIn("UTM sessions tuần này: 45", proc.stdout)


if __name__ == "__main__":
    unittest.main()
