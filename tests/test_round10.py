"""Round 10: manifest lists every test file (copy + rollback),
neutral verb openings (no unverified chorus/slow promise),
hook terminal-period display normalization, five title-repeat
hooks replaced with next verbatim chorus lines + validator
ban, weekly lost_slots true-loss trigger, bunching counted as
events not platforms, YouTube views/subs snapshot with source,
analytics tool + external scheduler decisions recorded."""
import copy
import glob
import json
import os
import sys
import unittest
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post  # noqa: E402
import video_post  # noqa: E402
import weekly_report  # noqa: E402
from test_weekly_report import MON, delivery  # noqa: E402

CHICAGO = post.CHICAGO


class ManifestContractTests(unittest.TestCase):
    def test_every_test_file_in_copy_and_rollback(self):
        manifest = open(os.path.join(ROOT, "DEPLOY_MANIFEST.md"),
                        encoding="utf-8").read()
        copy_part, _, rollback_part = manifest.partition(
            "## Rollback list")
        self.assertTrue(rollback_part)
        test_files = sorted(
            os.path.relpath(p, ROOT)
            for p in glob.glob(os.path.join(ROOT, "tests", "*.py")))
        self.assertIn("tests/test_round9.py", test_files)
        self.assertIn("tests/test_round10.py", test_files)
        for rel in test_files:
            self.assertIn(f"- `{rel}`", copy_part, rel)
            self.assertIn(f"- `{rel}`", rollback_part, rel)


class VerbHookDisplayTests(unittest.TestCase):
    def test_verb_openings_make_no_unverified_promise(self):
        for lang in ("en", "vi"):
            variants = [post.verb_line(lang, date(2026, 12, d))
                        for d in range(13, 18)]
            self.assertEqual(len(set(variants)), 5)
            joined = " ".join(variants).lower()
            for promise in ("chorus first", "điệp khúc trước",
                            "hát thật chậm", "nghe trọn bài",
                            "full song"):
                self.assertNotIn(promise, joined)

    def test_hook_terminal_period_normalized_display_only(self):
        cases = (
            ("Keep your head up.", "“Keep your head up”"),
            ("Tạm biệt anh, phiên bản ngây thơ ngày xưa của em.",
             "“Tạm biệt anh, phiên bản ngây thơ ngày xưa của em”"),
            # ? / ! are the lyric's own emphasis: kept.
            ("Tell me, what am I even applying for?",
             "“Tell me, what am I even applying for?”"),
            ("Clock in for the money, clock out for me!",
             "“Clock in for the money, clock out for me!”"),
            ("Chạm rồi tan mau", "“Chạm rồi tan mau”"),
        )
        for hook, shown in cases:
            text = post.compose_music_message(
                "T", "rK8tSIPAxrQ", "en", hook=hook)
            self.assertIn(shown, text, hook)
            self.assertNotIn(".”", text, hook)


class TitleRepeatHookTests(unittest.TestCase):
    EXPECTED = {
        "Hai Đời Lệch Nhau": "Chạm rồi tan mau",
        "Yêu Em Trước Đã": "Rồi hãy yêu ai",
        "Ocean on Hold": "Far apart, still us",
        "Still The Same Pull": "We changed our names",
        "Im lặng, rồi thôi": "Tình tan trước khi biết",
    }

    def bank(self):
        return json.load(open(os.path.join(ROOT, "video_bank.json"),
                              encoding="utf-8"))

    def test_five_hooks_are_next_verbatim_chorus_lines(self):
        bank = self.bank()
        by_title = {s["title"]: s for s in bank["songs"]}
        for title, hook in self.EXPECTED.items():
            song = by_title[title]
            self.assertEqual(song["hook"], hook, title)
            source = open(os.path.join(ROOT, song["hook_source"]),
                          encoding="utf-8").read()
            self.assertIn(hook, source, title)
            text = post.compose_music_message(
                title, song["id"], song["lang"], hook=hook)
            self.assertIn(f"“{hook}”", text, title)
        self.assertEqual(video_post.validate_bank(bank), [])

    def test_no_enabled_song_bare_without_decision(self):
        bank = self.bank()
        bare = [s["title"] for s in bank["songs"]
                if s["enabled"] and not s.get("hook")]
        self.assertEqual(bare, ["Calgary — Hẹn Ngày Gặp Lại"])

    def test_validator_rejects_hook_repeating_title(self):
        bank = self.bank()
        mutated = copy.deepcopy(bank)
        song = [s for s in mutated["songs"]
                if s["title"] == "Ocean on Hold"][0]
        song["hook"] = "Ocean on hold"  # verbatim in source, still bad
        problems = video_post.validate_bank(mutated)
        self.assertTrue(any("hook repeats the title" in p
                            for p in problems), problems)


class WeeklyLostBunchingTests(unittest.TestCase):
    def test_lost_slots_true_loss_fires_verdict(self):
        state = {"deliveries": [], "lost_slots": [
            {"key": "2026-12-14:slot1", "date": "2026-12-14",
             "slot": 1, "reason": "vi_cutoff"},
            {"key": "2026-12-15:slot3", "date": "2026-12-15",
             "slot": 3, "reason": "deadline"},
            # duplicate key + out-of-window: not double counted
            {"key": "2026-12-14:slot1", "date": "2026-12-14",
             "slot": 1, "reason": "vi_cutoff"},
            {"key": "2026-12-01:slot1", "date": "2026-12-01",
             "slot": 1, "reason": "old"},
        ]}
        out = weekly_report.report(state, MON)
        self.assertIn("slot mất thật (lost_slots) 2", out)
        self.assertIn("❌ FAIL — slot mất thật 2/tuần", out)
        self.assertIn("2026-12-14:slot1", out)

    def test_recovered_alone_never_fires_lost_verdict(self):
        rows = [delivery(MON, 1, lost=True)]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("✅ PASS — slot mất thật 0/tuần", out)
        self.assertIn("lost-slot recovered 1", out)

    def test_one_bunched_pair_is_one_event(self):
        base = datetime(2026, 12, 14, 9, 0, tzinfo=CHICAGO)
        rows = [delivery(MON, 2, sent_at=base, delay=0),
                delivery(MON, 3,
                         sent_at=base + timedelta(minutes=10),
                         delay=0)]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        # Both platforms received the pair 10 minutes apart, but
        # that is ONE incident: PASS under the >=2/week flag.
        self.assertIn("Sự kiện dồn bài", out)
        self.assertIn("✅ PASS — bunching <45 phút: 1 sự kiện/tuần",
                      out)
        self.assertIn("telegram 1, discord 1", out)

    def test_two_bunched_pairs_fire(self):
        base = datetime(2026, 12, 14, 9, 0, tzinfo=CHICAGO)
        rows = [delivery(MON, slot,
                         sent_at=base + timedelta(minutes=10 * i),
                         delay=0)
                for i, slot in enumerate((2, 3, 4))]
        out = weekly_report.report({"deliveries": rows}, MON, days=1)
        self.assertIn("❌ FAIL — bunching <45 phút: 2 sự kiện/tuần",
                      out)


class WeeklyYouTubeAnalyticsTests(unittest.TestCase):
    def test_youtube_snapshot_with_source(self):
        out = weekly_report.report(
            {"deliveries": []}, MON,
            youtube_views_start=1000, youtube_views_end=1250,
            youtube_subs_start=43, youtube_subs_end=47,
            youtube_source="YouTube Studio Analytics")
        self.assertIn("YouTube views kênh đầu→cuối kỳ: "
                      "1000 → 1250 (+250)", out)
        self.assertIn("YouTube subscribers đầu→cuối kỳ: "
                      "43 → 47 (+4)", out)
        self.assertIn("Nguồn số YouTube: YouTube Studio Analytics",
                      out)

    def test_youtube_snapshot_without_source_warns(self):
        out = weekly_report.report(
            {"deliveries": []}, MON,
            youtube_views_start=1000, youtube_views_end=900,
            youtube_subs_start=43)
        self.assertIn("1000 → 900 (-100)", out)
        self.assertIn("CHƯA GHI nguồn (--youtube-source", out)
        self.assertIn("thiếu một mốc", out)  # subs not entered

    def test_analytics_tool_and_sessions_only_recorded(self):
        out = weekly_report.report({"deliveries": []}, MON)
        self.assertIn("Cloudflare Web Analytics", out)
        self.assertIn("Strider", out)
        self.assertIn("chỉ đo **sessions tới trang sách**", out)
        self.assertEqual(weekly_report.ANALYTICS_TOOL,
                         "Cloudflare Web Analytics")
        self.assertEqual(weekly_report.ANALYTICS_EXPORT_OWNER,
                         "Strider")

    def test_readme_decisions_recorded(self):
        readme = open(os.path.join(ROOT, "README_COMBINE.md"),
                      encoding="utf-8").read()
        self.assertIn("round-10 revision", readme)
        self.assertNotIn("round-8 revision", readme)
        # Analytics: named tool, owner, weekly export day.
        self.assertIn("Cloudflare Web Analytics", readme)
        self.assertIn("Strider exports the CSV every Monday", readme)
        self.assertIn("split sessions by `utm_content`", readme)
        # Pilot measures sessions only until Stripe gate closes.
        self.assertIn("pilot measures sessions to book pages only",
                      readme.lower())
        # External scheduler: owner + tool + deadline before day 7.
        self.assertIn("owner Strider", readme)
        self.assertIn("Cloudflare Workers Cron", readme)
        self.assertIn("pilot day 5", readme)


class DiscordUaAndGapCapTests(unittest.TestCase):
    def test_browser_ua_on_all_requests(self):
        self.assertIn("Mozilla/5.0", post.BROWSER_UA)
        for name in ("post.py", "video_post.py"):
            src = open(os.path.join(ROOT, name), encoding="utf-8").read()
            self.assertNotIn('"kalanne-auto-poster"', src)
        # _http_post (Discord webhook POST) carries the UA.
        src = open(os.path.join(ROOT, "post.py"), encoding="utf-8").read()
        self.assertIn('"User-Agent": BROWSER_UA', src)

    def test_wait_for_gap_never_sleeps_past_cap_or_budget(self):
        state = post.empty_state()
        now = datetime(2026, 12, 13, 15, 0, tzinfo=CHICAGO)
        d = post.create_delivery(state, day=now.date(), slot=4,
                                 kind="book_reel", item_id="x",
                                 text="x", now=now)
        for dest in d["destinations"].values():
            dest.update(status="sent", at=now.isoformat())
        waits = []
        # 59m gap, infinite budget (deadline env missing): no sleep.
        _, waited = post.wait_for_gap(
            state, now + timedelta(minutes=1), sleeper=waits.append)
        self.assertEqual((waits, waited), ([], 0.0))
        # 5m gap but only 60s budget: sleep <= budget-30 reserve.
        _, waited = post.wait_for_gap(
            state, now + timedelta(minutes=55), sleeper=waits.append,
            budget=post.JobBudget(60))
        self.assertLessEqual(waited, 30.0)


if __name__ == "__main__":
    unittest.main()
