#!/usr/bin/env python3
"""Round-4 tests: alive-check bypass, strict URL/oEmbed parsing,
schema strictness, content-bank validation, cooldown, hooks,
VI footer, 600-char captions, platform previews, dead-hour
deferral, reconciler, per-destination gap, test posts, DST,
heartbeat workflow contract. Fake senders/mocks only."""
import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import post  # noqa: E402
import reconcile  # noqa: E402
import video_post  # noqa: E402
from test_combine import ENV, NOW, book_items, fake_senders  # noqa: E402


class Round4Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.state_path = os.path.join(self.dir, "state.json")
        self.bank_path = os.path.join(self.dir, "content_bank.json")
        with open(self.bank_path, "w", encoding="utf-8") as fh:
            json.dump({"items": book_items()}, fh)
        self.video_bank = video_post.load_video_bank(
            os.path.join(ROOT, "video_bank.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def read_state(self):
        with open(self.state_path, encoding="utf-8") as fh:
            return json.load(fh)


class AliveBypassTests(Round4Case):
    """1) senders=None must use the REAL default checkers."""

    def test_post_main_default_book_checker_called(self):
        calls = []
        original = post._default_book_checker
        post._default_book_checker = lambda book_id: (
            calls.append(book_id), "alive")[1]
        self.addCleanup(setattr, post, "_default_book_checker",
                        original)
        sent = []
        original_senders = post.real_senders
        post.real_senders = lambda config, budget=None: {
            name: (lambda text, image, parts=None, on_progress=None:
                   (sent.append(text), (True, ""))[1])
            for name in post.DESTINATIONS}
        self.addCleanup(setattr, post, "real_senders",
                        original_senders)
        code = post.main(
            ["--slot", "2", "--bank", self.bank_path,
             "--state", self.state_path],
            senders=None, environ=ENV, now=NOW,
            credential_checker=lambda config: None,
            sleeper=lambda s: None)
        self.assertEqual(code, 0)
        self.assertTrue(calls, "default book checker bypassed")

    def test_video_main_default_book_checker_called(self):
        calls = []
        original = video_post._default_book_checker
        video_post._default_book_checker = lambda book_id: (
            calls.append(book_id), "alive")[1]
        self.addCleanup(setattr, video_post,
                        "_default_book_checker", original)
        original_senders = video_post.real_senders
        video_post.real_senders = lambda config, budget=None: {
            name: (lambda text, image, parts=None, on_progress=None:
                   (True, ""))
            for name in post.DESTINATIONS}
        self.addCleanup(setattr, video_post, "real_senders",
                        original_senders)
        titles = {e["id"]: e["title"] for e in self.video_bank["songs"]}
        code = video_post.main(
            ["--kind", "music", "--lang", "en", "--slot", "3",
             "--bank", os.path.join(ROOT, "video_bank.json"),
             "--content-bank", self.bank_path,
             "--state", self.state_path],
            senders=None, environ=ENV, now=NOW,
            oembed_fetcher=lambda vid: (200, {
                "author_url": "https://www.youtube.com/@leinguyenpei",
                "title": titles[vid]}),
            rss_fetcher=lambda: "<feed xmlns='http://www.w3.org/2005/Atom'></feed>",
            credential_checker=lambda config: None,
            sleeper=lambda s: None)
        self.assertEqual(code, 0)
        self.assertTrue(calls, "default book checker bypassed")


class StrictParsingTests(Round4Case):
    def audit(self, text):
        return post.audit_caption_links(
            text, kind="music", book_id="think-like-a-stoic",
            video_id="5DUbayOJBYI", utm_content="5DUbayOJBYI")

    def test_audit_rejects_spoof_hosts(self):
        good = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en", "think-like-a-stoic")
        self.assertEqual(self.audit(good), [])
        spoofs = [
            good.replace("www.kalannestudio.com",
                         "kalannestudio.com.evil.example"),
            good.replace("www.kalannestudio.com",
                         "books.kalannestudio.com"),
            good.replace("www.kalannestudio.com",
                         "www.kalannestudio.com.evil.example"),
            good.replace("https://www.kalannestudio.com",
                         "http://www.kalannestudio.com"),
            good.replace("www.kalannestudio.com",
                         "user@www.kalannestudio.com"),
            good.replace("www.kalannestudio.com",
                         "www.kalannestudio.com:8443"),
            good + "\nhttps://evil.example/?x=kalannestudio.com",
            good.replace("utm_content=5DUbayOJBYI",
                         "utm_content=5DUbayOJBYI&next=evil"),
            good.replace("utm_content=5DUbayOJBYI",
                         "utm_content=5DUbayOJBYI#frag"),
        ]
        for text in spoofs:
            self.assertTrue(self.audit(text), text)

    def test_oembed_author_spoof_and_title_mismatch(self):
        def alive(author_url, title="Here and Now"):
            return video_post.check_alive(
                "5DUbayOJBYI",
                lambda v: (200, {"author_url": author_url,
                                  "title": title}),
                expected_title="Here and Now")
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei"), "alive")
        self.assertEqual(alive(
            f"https://www.youtube.com/channel/{video_post.CHANNEL_ID}"),
            "alive")
        for bad in ("https://youtube.com.evil.example/@leinguyenpei",
                    "https://evil-youtube.com/@leinguyenpei",
                    "https://www.youtube.com/@leinguyenpei.evil",
                    "https://www.youtube.com/@leinguyenpei/extra",
                    "http://www.youtube.com/@leinguyenpei"):
            self.assertEqual(alive(bad), "dead", bad)
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei",
            title="Completely Different Song"), "unverifiable")
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei",
            title="Here and Now #shorts"), "alive")
        # Real oEmbed shape 2026-12-13: '<Song> | Alexia Le
        # #Shorts', author_name 'Alexia' — alive on right channel.
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei",
            title="Here and Now | Alexia Le #Shorts"), "alive")
        # Same title shape on a stranger's channel: still dead.
        self.assertEqual(alive(
            "https://www.youtube.com/@other",
            title="Here and Now | Alexia Le #Shorts"), "dead")
        # Right channel, different song before the '|': unverifiable.
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei",
            title="Another Song | Alexia Le #Shorts"),
            "unverifiable")
        # Bank title only in the suffix segment does not count.
        self.assertEqual(alive(
            "https://www.youtube.com/@leinguyenpei",
            title="Alexia Le | Here and Now #Shorts"),
            "unverifiable")

    def test_split_atomic_overflow_fails(self):
        with self.assertRaises(ValueError):
            post.split_text("https://youtube.com/shorts/" + "x" * 100,
                            50)
        chunks = post.split_text("word " * 500, 200)
        self.assertTrue(all(len(c) <= 200 for c in chunks))


class SchemaTests(Round4Case):
    def test_corrupted_entries_clean_problems(self):
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][0] = "not-a-dict"
        bank["songs"][1]["id"] = "bad id!"
        bank["songs"][2]["source_order"] = "3"
        bank["songs"][3]["batch1_freeze"] = "yes"
        bank["songs"][4]["added_at"] = "2999-01-01"
        bank["songs"][5]["title"] = bank["songs"][6]["title"]
        problems = video_post.validate_bank(bank)
        self.assertGreaterEqual(len(problems), 5)
        registry = copy.deepcopy(post._REGISTRY)
        registry["books"][0] = 42
        registry["books"][1]["slug"] = "Bad Slug!"
        registry["books"][2]["recheck_by"] = "2020-01-01"
        problems = post.validate_registry(registry)
        self.assertGreaterEqual(len(problems), 3)

    def test_needs_context_and_recheck_and_evidence(self):
        bank = copy.deepcopy(self.video_bank)
        reel = next(r for r in bank["book_reels"]
                    if r["id"] == "mVrzEKK8Z3U")
        self.assertFalse(reel["enabled"])
        self.assertEqual(reel["hold_reason"],
                         "needs_context_evidence")
        reel["enabled"] = True
        del reel["hold_reason"]
        self.assertTrue(any("needs_context_evidence" in p for p in
                            video_post.validate_bank(bank)))
        bank = copy.deepcopy(self.video_bank)
        mapped = next(s for s in bank["songs"] if s["book_id"])
        mapped["mapping"]["recheck_by"] = "2020-01-01"
        self.assertTrue(any("recheck_by" in p for p in
                            video_post.validate_bank(bank)))
        bank = copy.deepcopy(self.video_bank)
        mapped = next(s for s in bank["songs"] if s["book_id"])
        mapped["mapping"]["evidence_ref"] = "NO_SUCH_FILE.md#x"
        self.assertTrue(any("evidence_ref" in p for p in
                            video_post.validate_bank(bank)))

    def test_hooks_verified_pairs(self):
        hooked = [s for s in self.video_bank["songs"] if s["hook"]]
        self.assertGreaterEqual(len(hooked), 70)
        for song in hooked:
            self.assertTrue(song["hook_source"].startswith(
                "evidence/lyrics/"))
            self.assertNotIn("cover", song["hook"].lower())
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][0]["hook_source"] = None
        self.assertTrue(any("hook" in p for p in
                            video_post.validate_bank(bank)))


class CaptionRound4Tests(Round4Case):
    def test_vi_footer_and_english_book_marked(self):
        text = post.compose_music_message(
            "Lặng Lẽ Buông", "abc12345678", "vi", "think-like-a-stoic",
            hook="Lại một lần nữa, em đứng trước vực sâu", slot=1)
        self.assertIn("Sách: Think Like a Stoic, Live Like One "
                      "(sách tiếng Anh) — ", text)
        self.assertNotIn("Books:", text)
        self.assertIn("Lại một lần nữa", text)
        self.assertIn("utm_source=dt&utm_medium=auto", text)

    def test_poster_title_heading_and_600_cap(self):
        item = {"id": "k777", "book_title": "Quietly Rich",
                "text": " ".join(["A calm money lesson."] * 80)}
        text = post.compose_book_message(item)
        self.assertTrue(text.startswith(
            "BOOKS — Kalanne\n\nQuietly Rich\n\n"))
        self.assertLessEqual(len(text), 600)
        for song in self.video_bank["songs"]:
            if song["enabled"]:
                caption = post.compose_music_message(
                    song["title"], song["id"], song["lang"],
                    song["book_id"], hook=song["hook"],
                    slot=3 if song["lang"] == "en" else 1)
                self.assertLessEqual(len(caption), 600, song["id"])

    def test_platform_display_variants_same_links(self):
        text = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en", "think-like-a-stoic")
        discord = post.platform_text(text, "discord")
        telegram = post.platform_text(text, "telegram")
        self.assertEqual(post.caption_urls(discord),
                         post.caption_urls(text))
        self.assertEqual(post.visible_text(discord, "discord"), text)
        self.assertEqual(post.visible_text(telegram, "telegram"),
                         text)

    def test_telegram_forces_main_preview(self):
        calls = []
        original = post._http_post
        post._http_post = lambda url, body, ctype, timeout=60: (
            calls.append(body), (True, ""))[1]
        self.addCleanup(setattr, post, "_http_post", original)
        text = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en", "think-like-a-stoic")
        send = post.make_telegram_sender("tok", "@chan")
        ok, _ = send(text, None, {"sent": []}, None)
        self.assertTrue(ok)
        self.assertIn(b"link_preview_options", calls[0])
        self.assertIn(b"https://youtube.com/shorts/5DUbayOJBYI",
                      calls[0])
        self.assertIn(b'"prefer_large_media": true', calls[0])


class CooldownTests(Round4Case):
    def delivery(self, state, day, slot, book_id, kind="book"):
        post.create_delivery(
            state, day=day, slot=slot, kind=kind,
            item_id=f"item-{day}-{slot}", text="x", now=NOW,
            book_id=book_id)

    def test_cooldown_tiers(self):
        today = date(2026, 12, 14)
        state = post.empty_state()
        self.delivery(state, today, 1, "quietly-rich")
        self.assertEqual(post.book_cooldown_tier(
            state, "quietly-rich", today, 3), 2)  # same day
        state = post.empty_state()
        self.delivery(state, today - timedelta(days=1), 5,
                      "quietly-rich")
        self.assertEqual(post.book_cooldown_tier(
            state, "quietly-rich", today, 1), 1)  # <3 day gap
        state = post.empty_state()
        self.delivery(state, today - timedelta(days=3), 5,
                      "quietly-rich")
        self.assertEqual(post.book_cooldown_tier(
            state, "quietly-rich", today, 1), 0)
        # Weekly cap: 2 exposures in 7 days, last one 3+ days ago.
        self.delivery(state, today - timedelta(days=6), 5,
                      "quietly-rich")
        self.assertEqual(post.book_cooldown_tier(
            state, "quietly-rich", today, 1), 1)
        # Previous slot same book hard-blocks.
        state = post.empty_state()
        self.delivery(state, today, 2, "quietly-rich", kind="music")
        self.assertEqual(post.book_cooldown_tier(
            state, "quietly-rich", today, 3), 2)

    def test_poster_selection_respects_cooldown(self):
        today = NOW.date()
        state = post.empty_state()
        self.delivery(state, today, 2, "metabolic-sabotage",
                      kind="music")
        picks = post.select_book_candidates(
            book_items(), state, 3, today)
        self.assertNotIn("k001", [i["id"] for i in picks])


class ScheduleTests(Round4Case):
    def test_dead_hour_deferral_rules(self):
        night = datetime(2026, 12, 14, 3, 0, tzinfo=post.CHICAGO)
        resume, reason = post.dead_hour_deferral("book", "en", night)
        self.assertEqual(resume.hour, 6)
        self.assertIn("dead_hour", reason)
        self.assertIsNone(post.dead_hour_deferral(
            "music", "en", NOW))
        # 15:37 CST = 04:37 ICT next day: VI defers to 19:00 ICT.
        vi_now = datetime(2026, 12, 14, 15, 37, tzinfo=post.CHICAGO)
        resume, reason = post.dead_hour_deferral("music", "vi", vi_now)
        self.assertEqual(resume.astimezone(post.ICT).hour, 19)
        # 07:07 CST = 20:07 ICT: inside preferred window.
        self.assertIsNone(post.dead_hour_deferral(
            "music", "vi",
            datetime(2026, 12, 14, 7, 7, tzinfo=post.CHICAGO)))

    def test_deferred_delivery_waits_then_sends(self):
        night = datetime(2026, 12, 14, 3, 0, tzinfo=post.CHICAGO)
        senders = fake_senders()
        code = post.main(
            ["--slot", "2", "--bank", self.bank_path,
             "--state", self.state_path],
            senders=senders, environ=ENV, now=night,
            sleeper=lambda s: None)
        self.assertEqual(code, 0)
        self.assertEqual(senders["telegram"].calls, [])
        delivery = self.read_state()["deliveries"][0]
        self.assertEqual(delivery["status"], "deferred")
        self.assertIn("dead_hour", delivery["defer_reason"])
        # Later run after 06:00 completes it via retry.
        morning = datetime(2026, 12, 14, 6, 45, tzinfo=post.CHICAGO)
        code = post.main(
            ["--slot", "2", "--bank", self.bank_path,
             "--state", self.state_path],
            senders=senders, environ=ENV, now=morning,
            sleeper=lambda s: None)
        self.assertEqual(code, 0)
        self.assertEqual(len(senders["telegram"].calls), 1)
        self.assertEqual(self.read_state()["deliveries"][0]["status"],
                         "complete")

    def test_reconciler_recovers_due_slots_in_order(self):
        day = date(2026, 12, 14)  # Monday
        state = post.empty_state()
        state["go_live_at"] = "2026-12-14T00:00:00-06:00"
        state["go_live_date"] = "2026-12-14"
        post.save_json(self.state_path, state)
        now = datetime(2026, 12, 14, 13, 0, tzinfo=post.CHICAGO)
        calls = []
        result = reconcile.reconcile(
            day, now, exclude_slot=4, state_path=self.state_path,
            runner=lambda slot, kind, lang: (
                calls.append((slot, kind, lang)), 0)[1])
        # Round 7 VI cutoff: slot 1 past 11:00 CST is lost,
        # never recovered; slots 2-3 recover in order.
        self.assertEqual(calls, [(2, "book", "en"),
                                 (3, "music", "en")])
        self.assertEqual(result["recovered"], [2, 3])
        self.assertTrue(result["vi_cutoff"])
        self.assertEqual(reconcile.slot_kind(day, 4),
                         ("book_reel", "en"))
        self.assertEqual(reconcile.slot_kind(date(2026, 12, 15), 4),
                         ("book", "en"))

    def test_phase2_dst(self):
        winter = post.phase2_slot_times(date(2026, 1, 15))
        summer = post.phase2_slot_times(date(2026, 7, 15))
        self.assertEqual(winter[2].utcoffset(), timedelta(hours=-6))
        self.assertEqual(summer[2].utcoffset(), timedelta(hours=-5))
        self.assertEqual(winter[1].hour, 6)

    def test_test_post_occupies_no_slot_or_cap(self):
        senders = fake_senders()
        code = post.main(
            ["--slot", "2", "--bank", self.bank_path,
             "--state", self.state_path, "--test-post"],
            senders=senders, environ=ENV, now=NOW,
            sleeper=lambda s: None)
        self.assertEqual(code, 0)
        state = self.read_state()
        self.assertTrue(state["deliveries"][0]["test"])
        self.assertIsNone(post.find_slot_delivery(
            state, NOW.date(), 1))
        self.assertEqual(post.new_deliveries_today(state, NOW.date()),
                         0)


class ContentBankAndWorkflowTests(Round4Case):
    def test_validate_content_bank_report(self):
        items = book_items() + [
            {"id": "k950", "text": "Library",
             "book_title": "The Kalanne Library"},
            {"id": "k951", "text": "Lottery",
             "book_title": "The Winning Illusion"},
            {"text": "no id", "book_title": "Quietly Rich"}]
        report = post.validate_content_bank(items)
        self.assertEqual(len(report["eligible"]), 3)
        self.assertEqual(report["excluded"]["not_a_registry_book"], 1)
        self.assertEqual(
            report["excluded"]["held_book:the-winning-illusion"], 1)
        self.assertEqual(report["audit_failures"], [])

    def test_workflow_contract_round4(self):
        with open(os.path.join(
                ROOT, ".github/workflows/post-daily.yml"),
                encoding="utf-8") as fh:
            workflow = fh.read()
        for needle in ("--validate-content-bank", "reconcile.py",
                       ".auto-poster-heartbeat", "test_post",
                       "7,22,37,52 * * * *", "reconcile.py --auto", "RECONCILE_CODE"):
            self.assertIn(needle, workflow)


if __name__ == "__main__":
    unittest.main()
