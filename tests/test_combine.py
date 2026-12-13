#!/usr/bin/env python3
"""Tests for the combined auto-poster. Fake senders + mocked
oEmbed/RSS only — no network, no real secrets, no real posting.

Run:  python3 -m unittest discover -s tests -v
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import post  # noqa: E402
import video_post  # noqa: E402

NOW = datetime(2026, 12, 13, 10, 0, tzinfo=post.CHICAGO)  # Sunday
ENV = {
    "TELEGRAM_BOT_TOKEN": "fake-token",
    "TELEGRAM_CHANNEL": "@kalannestudio",
    "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/1/fake",
}
ALIVE = (200, {"author_name": "Alexia Le",
               "author_url": "https://www.youtube.com/@leinguyenpei"})


class FakeSender:
    def __init__(self, fail_times=0):
        self.calls = []
        self.fail_times = fail_times

    def __call__(self, text, image_path, parts=None, on_progress=None):
        self.calls.append((text, image_path))
        if self.fail_times > 0:
            self.fail_times -= 1
            return False, "fake failure"
        return True, ""


def fake_senders(tg_fail=0, dc_fail=0):
    return {"telegram": FakeSender(tg_fail),
            "discord": FakeSender(dc_fail)}


def book_items():
    return [
        {"id": "k001", "slot": 2, "type": "quote",
         "text": "A quiet lesson.\n\n(Metabolic Sabotage) First chapters free. "
                 "https://www.kalannestudio.com/books/metabolic-sabotage\n\n—\n"
                 "kalannestudio.com · youtube.com/@leinguyenpei · "
                 "t.me/kalannestudio\n\nJoin our Telegram @kalannestudio "
                 "— https://t.me/kalannestudio",
         "link": "https://www.kalannestudio.com/books/metabolic-sabotage",
         "book_title": "Metabolic Sabotage", "poster_text": "A quiet lesson."},
        {"id": "k002", "slot": 4, "type": "quote",
         "text": "Another lesson. https://www.kalannestudio.com/books/quietly-rich",
         "link": "https://www.kalannestudio.com/books/quietly-rich",
         "book_title": "Quietly Rich", "poster_text": "Another lesson."},
        {"id": "k003", "slot": 5, "type": "quote",
         "text": "Third lesson. https://www.kalannestudio.com/books/borrowed-death",
         "link": "https://www.kalannestudio.com/books/borrowed-death",
         "book_title": "Borrowed Death", "poster_text": "Third lesson."},
    ]


class CombineTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.state_path = os.path.join(self.dir, "state.json")
        self.bank_path = os.path.join(self.dir, "content_bank.json")
        with open(self.bank_path, "w", encoding="utf-8") as fh:
            json.dump({"items": book_items()}, fh)
        self.image = os.path.join(self.dir, "poster.jpg")
        with open(self.image, "wb") as fh:
            fh.write(b"\xff\xd8fake")
        self.video_bank = video_post.load_video_bank(
            os.path.join(ROOT, "video_bank.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def read_state(self):
        with open(self.state_path, encoding="utf-8") as fh:
            return json.load(fh)

    def write_state(self, state):
        with open(self.state_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh)

    def run_book(self, slot=2, senders=None, env=None, now=NOW,
                 extra=(), image=True, credential_checker=None):
        argv = ["--slot", str(slot), "--bank", self.bank_path,
                "--state", self.state_path] + list(extra)
        if image:
            argv += ["--image", self.image]
        return post.main(
            argv,
            senders=senders or fake_senders(),
            environ=ENV if env is None else env, now=now,
            credential_checker=credential_checker,
            sleeper=lambda seconds: None)

    def run_video(self, kind="music", lang="en", slot=3, senders=None,
                  env=None, now=NOW, oembed=None, rss=None, extra=(),
                  bank_path=None, credential_checker=None):
        return video_post.main(
            ["--kind", kind, "--lang", lang, "--slot", str(slot),
             "--bank", bank_path or os.path.join(ROOT, "video_bank.json"),
             "--content-bank", self.bank_path,
             "--state", self.state_path] + list(extra),
            senders=senders or fake_senders(),
            environ=ENV if env is None else env, now=now,
            oembed_fetcher=oembed or (lambda vid: (200, {
                "author_name": "Alexia Le",
                "author_url": "https://www.youtube.com/@leinguyenpei",
                "title": next(
                    (e["title"] for e in
                     self.video_bank["songs"]
                     + self.video_bank["book_reels"]
                     if e["id"] == vid), "")})),
            rss_fetcher=rss or (lambda: "<feed xmlns='http://www.w3.org/2005/Atom'></feed>"),
            credential_checker=credential_checker,
            sleeper=lambda seconds: None)


class BankValidationTests(CombineTestCase):
    def test_real_bank_valid(self):
        self.assertEqual(video_post.validate_bank(self.video_bank), [])
        songs = self.video_bank["songs"]
        self.assertEqual(len(songs), 79)
        self.assertEqual(sum(s["lang"] == "en" for s in songs), 43)
        self.assertEqual(sum(s["lang"] == "vi" for s in songs), 36)
        self.assertEqual(len(self.video_bank["book_reels"]), 14)
        ids = [s["id"] for s in songs] + \
              [r["id"] for r in self.video_bank["book_reels"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_duplicate_id_fails(self):
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][1]["id"] = bank["songs"][0]["id"]
        self.assertTrue(any("duplicate" in p
                            for p in video_post.validate_bank(bank)))

    def test_count_drift_is_warning_not_failure(self):
        # Adding a song / count drift must not stop the poster.
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][0]["lang"] = "vi"
        self.assertEqual(video_post.validate_bank(bank), [])
        self.assertTrue(any("EN 42" in w for w in
                            video_post.validate_bank_warnings(bank)))
        bank = copy.deepcopy(self.video_bank)
        new = copy.deepcopy(bank["songs"][0])
        new.update({"id": "NEWSONG1234", "title": "Brand New Song",
                    "source_order": 80, "batch1_freeze": False,
                    "added_at": "2026-12-13", "book_id": None,
                    "mapping": None})
        bank["songs"].append(new)
        self.assertEqual(video_post.validate_bank(bank), [])
        self.assertTrue(video_post.validate_bank_warnings(bank))

    def test_hashtag_title_fails_and_shorts_stripped(self):
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][0]["title"] += " #shorts"
        self.assertTrue(any("hashtag" in p
                            for p in video_post.validate_bank(bank)))
        reel = next(r for r in self.video_bank["book_reels"]
                    if r["id"] == "Y7wvu7UklPs")
        self.assertNotIn("#", reel["title"])

    def test_enabled_book_reel_needs_specific_book_url(self):
        # Round 4: 9 enabled; 4 needs_context_evidence reels
        # disabled until context evidence; ced3Qs5LpNo no book.
        reels = self.video_bank["book_reels"]
        self.assertEqual(sum(r["enabled"] for r in reels), 9)
        ced = next(r for r in reels if r["id"] == "ced3Qs5LpNo")
        self.assertFalse(ced["enabled"])
        self.assertEqual(ced["hold_reason"], "no_book_named")
        self.assertIsNone(ced["book_id"])
        for reel in reels:
            if reel["enabled"]:
                book = post.BOOKS_BY_ID[reel["book_id"]]
                self.assertEqual(book["status"], "active")
                self.assertEqual(reel["mapping"]["status"], "verified")
                self.assertEqual(reel["mapping"]["source"],
                                 "youtube_description")
                self.assertEqual(reel["mapping"]["verified_at"],
                                 "2026-12-13")
        self.assertEqual(video_post.validate_bank(self.video_bank), [])
        bank = copy.deepcopy(self.video_bank)
        bank["book_reels"][6]["book_id"] = None
        bank["book_reels"][6]["mapping"] = None
        self.assertTrue(any("book_id" in p
                            for p in video_post.validate_bank(bank)))

    def test_missing_lang_fails(self):
        bank = copy.deepcopy(self.video_bank)
        del bank["songs"][0]["lang"]
        self.assertTrue(video_post.validate_bank(bank))

    def test_forbidden_ids_fail(self):
        for bad in ("2Hz8i8SbtCU", "1SC22JytvYA", "HbxVwqCDXz4"):
            bank = copy.deepcopy(self.video_bank)
            bank["book_reels"][0]["id"] = bad
            self.assertTrue(any("forbidden" in p for p in
                                video_post.validate_bank(bank)), bad)

    def test_lottery_must_stay_disabled(self):
        bank = copy.deepcopy(self.video_bank)
        for song in bank["songs"]:
            if song["title"] == "When You Win the Lottery":
                song["enabled"] = True
        self.assertTrue(any("lottery" in p.lower() for p in
                            video_post.validate_bank(bank)))


class CaptionTests(CombineTestCase):
    FOOTER_YT = "YouTube: https://www.youtube.com/@leinguyenpei"

    def assert_shared_footer(self, text, books_line, prefix="Books"):
        # Books/Sách line, then channel link LAST.
        self.assertTrue(text.endswith(
            prefix + ": " + books_line + "\n" + self.FOOTER_YT), text)

    def test_book_caption_specific_book_link_and_shared_footer(self):
        text = post.compose_book_message(book_items()[0])
        self.assertTrue(text.startswith("BOOKS — Kalanne\n\n"))
        self.assert_shared_footer(
            text, "https://www.kalannestudio.com/books/metabolic-sabotage"
                  "?utm_source=dt&utm_medium=auto"
                  "&utm_content=k001", prefix="Read")
        self.assertEqual(text.count("Metabolic Sabotage"), 1)
        # Body URLs stripped: book page is the FIRST url, no dup.
        urls = post.caption_urls(text)
        self.assertEqual(len(urls), 2)
        self.assertIn("/books/metabolic-sabotage", urls[0])
        # Never the generic homepage as the Books line.
        self.assertNotRegex(
            text, r"(?m)^Books: https://www\.kalannestudio\.com/?$")
        for banned in ("t.me/", "Join our Telegram", "MUSIC —",
                       "First chapters free"):
            self.assertNotIn(banned, text)

    def test_book_caption_story_no_first_chapters(self):
        item = {"id": "k900", "caption_shape": "story",
                "story": "A quiet story about rest.",
                "book_title": "Burned Out and Still Standing",
                "link": "https://www.kalannestudio.com/books/"
                        "burned-out-and-still-standing",
                "text": "", "poster_text": "x"}
        text = post.compose_book_message(item)
        self.assertNotIn("First chapters free", text)
        self.assert_shared_footer(
            text, "https://www.kalannestudio.com/books/"
                  "burned-out-and-still-standing"
                  "?utm_source=dt&utm_medium=auto"
                  "&utm_content=k900", prefix="Read")

    def test_book_caption_price_sentences_stripped(self):
        item = {"id": "k901", "caption_shape": "short",
                "text": "A calm lesson. One book $9.99. "
                        "Up to 25% off ten or more books. "
                        "Choose any books after checkout. "
                        "$1 a day at 5% becomes $1,577.50 in 30 years. "
                        "(Quietly Rich) https://www.kalannestudio.com"
                        "/books/quietly-rich",
                "book_title": "Quietly Rich",
                "link": "https://www.kalannestudio.com/books/quietly-rich",
                "poster_text": "x"}
        text = post.compose_book_message(item)
        for banned in ("$9.99", "25% off", "checkout"):
            self.assertNotIn(banned, text)
        self.assertIn("$1,577.50", text)  # lesson amount kept
        self.assertIn("A calm lesson.", text)

    def test_non_real_book_item_excluded_from_selection(self):
        items = book_items() + [
            {"id": "k950", "slot": 1, "type": "bundle",
             "text": "Library promo", "book_title": "The Kalanne Library",
             "link": "https://www.kalannestudio.com/",
             "poster_text": "x"},
            {"id": "k951", "slot": 1, "type": "community",
             "text": "Join us", "book_title": "Telegram @kalannestudio",
             "link": "https://t.me/kalannestudio", "poster_text": "x"}]
        state = post.empty_state()
        for item in items[:3]:  # block the real ones today
            post.create_delivery(state, day=NOW.date(), slot=1,
                                 kind="book", item_id=item["id"],
                                 text="x", now=NOW)
        self.assertIsNone(post.select_book_item(items, state, 1,
                                                NOW.date()))
        with self.assertRaises(ValueError):
            post.compose_book_message(items[3])

    def test_music_caption_en_vi_shared_footer(self):
        en = post.compose_music_message("Way Up High", "rK8tSIPAxrQ", "en", slot=3, day=date(2026, 12, 15))
        self.assertTrue(en.startswith("MUSIC — Alexia Le\n\nWay Up High\n\n"))
        self.assertIn(post.verb_line("en", date(2026, 12, 15)) + "\n"
                      "https://youtube.com/shorts/rK8tSIPAxrQ", en)
        self.assert_shared_footer(
            en, "Kalanne library — https://www.kalannestudio.com/books"
                "?utm_source=dt&utm_medium=auto"
                "&utm_content=rK8tSIPAxrQ")
        self.assertEqual(en.count("Alexia Le"), 1)  # no name repeat
        vi = post.compose_music_message("Mưa Trên Mái Tôn", "abc12345678", "vi", slot=1, day=date(2026, 12, 15))
        self.assertIn(post.verb_line("vi", date(2026, 12, 15)) + "\n"
                      "https://youtube.com/shorts/abc12345678", vi)
        self.assert_shared_footer(
            vi, "Thư viện Kalanne — https://www.kalannestudio.com/books"
                "?utm_source=dt&utm_medium=auto"
                "&utm_content=abc12345678", prefix="Sách")
        for text in (en, vi):
            for banned in ("#", "$", "BOOKS —"):
                self.assertNotIn(banned, text)
            self.assertNotIn("cover", text.lower())

    def test_music_mapped_song_specific_book_unmapped_library(self):
        mapped = [s for s in self.video_bank["songs"] if s["book_id"]]
        self.assertEqual(len(mapped), 24)  # SONG_EBOOK_MAP.md
        here = next(s for s in mapped if s["title"] == "Here and Now")
        text = post.compose_music_message(
            here["title"], here["id"], here["lang"], here["book_id"])
        urls = post.caption_urls(text)
        self.assertEqual(urls[0],
                         f"https://youtube.com/shorts/{here['id']}")
        self.assert_shared_footer(
            text, "Think Like a Stoic, Live Like One — "
                  "https://www.kalannestudio.com/books/think-like-a-stoic"
                  "?utm_source=dt&utm_medium=auto"
                  f"&utm_content={here['id']}")
        unmapped = next(s for s in self.video_bank["songs"]
                        if not s["book_id"] and s["lang"] == "vi")
        text = post.compose_music_message(
            unmapped["title"], unmapped["id"], "vi",
            unmapped["book_id"])
        self.assertIn("Thư viện Kalanne — "
                      "https://www.kalannestudio.com/books?", text)
        self.assertNotIn("/books/", text)  # index, not a slug
        self.assertNotIn("kalannestudio.com/?", text)  # not homepage
        # Dangling stored pairing data is a validator failure.
        bank = copy.deepcopy(self.video_bank)
        bank["songs"][0]["book_url"] = (
            "https://www.kalannestudio.com/books/quietly-rich")
        self.assertTrue(any("registry is canonical" in p
                            for p in video_post.validate_bank(bank)))

    def test_book_reel_caption_specific_book(self):
        text = post.compose_book_reel_message(
            "A lesson", "mVrzEKK8Z3U", "quietly-rich")
        self.assertTrue(text.startswith("BOOKS — Kalanne"))
        urls = post.caption_urls(text)
        self.assertEqual(urls[0],
                         "https://youtube.com/shorts/mVrzEKK8Z3U")
        self.assert_shared_footer(
            text, "https://www.kalannestudio.com/books/quietly-rich"
                  "?utm_source=dt&utm_medium=auto"
                  "&utm_content=mVrzEKK8Z3U", prefix="Read")
        self.assertIn("Book Reel — watch on YouTube", text)
        self.assertEqual(text.count("Quietly Rich"), 1)
        with self.assertRaises(ValueError):
            post.compose_book_reel_message(
                "A lesson", "mVrzEKK8Z3U", None)
        with self.assertRaises(ValueError):
            post.compose_book_reel_message(
                "A lesson", "mVrzEKK8Z3U", "the-winning-illusion")


class DeliveryTests(CombineTestCase):
    def test_identical_text_both_destinations(self):
        senders = fake_senders()
        self.assertEqual(self.run_book(2, senders), 0)
        self.assertEqual(len(senders["telegram"].calls), 1)
        self.assertEqual(len(senders["discord"].calls), 1)
        self.assertEqual(senders["telegram"].calls[0][0],
                         senders["discord"].calls[0][0])
        state = self.read_state()
        delivery = state["deliveries"][0]
        self.assertEqual(delivery["status"], "complete")
        self.assertEqual(delivery["key"], "2026-12-13:slot2:book:k001")
        self.assertEqual(delivery["text_hash"],
                         post.text_hash(delivery["text"]))
        self.assertEqual(state["posted"][0]["destinations"],
                         ["telegram", "discord"])

    def test_partial_failure_retry_only_missing(self):
        senders = fake_senders(dc_fail=1)
        self.assertEqual(self.run_book(2, senders), 1)
        state = self.read_state()
        self.assertEqual(state["deliveries"][0]["status"], "partial")
        # Next slot run completes the partial first; the new
        # slot defers (60-min gap exceeds the sleep budget).
        self.assertEqual(self.run_book(4, senders), 0)
        self.assertEqual(self.read_state()["deliveries"][1]["status"],
                         "deferred")
        self.assertEqual(self.run_book(
            4, senders, now=NOW + timedelta(minutes=61)), 0)
        state = self.read_state()
        first, second = state["deliveries"]
        self.assertEqual(first["status"], "complete")
        self.assertEqual(first["destinations"]["telegram"]["attempts"], 1)
        self.assertEqual(first["destinations"]["discord"]["attempts"], 2)
        self.assertEqual(second["slot"], 4)
        # Telegram got slot1 once + slot3 once; Discord slot1 twice + slot3.
        self.assertEqual(len(senders["telegram"].calls), 2)
        self.assertEqual(len(senders["discord"].calls), 3)

    def test_rerun_same_slot_no_duplicate(self):
        senders = fake_senders()
        self.assertEqual(self.run_book(2, senders), 0)
        self.assertEqual(self.run_book(2, senders), 0)
        self.assertEqual(len(senders["telegram"].calls), 1)
        self.assertEqual(len(senders["discord"].calls), 1)
        self.assertEqual(len(self.read_state()["deliveries"]), 1)

    def test_missing_credential_preflight_sends_nothing(self):
        for env in ({"TELEGRAM_BOT_TOKEN": "x"},
                    {"DISCORD_WEBHOOK_URL":
                     "https://discord.com/api/webhooks/1/fake"},
                    {}):
            senders = fake_senders()
            self.assertEqual(self.run_book(2, senders, env=env), 2)
            self.assertEqual(senders["telegram"].calls, [])
            self.assertEqual(senders["discord"].calls, [])
        senders = fake_senders()
        self.assertEqual(self.run_video(senders=senders, env={}), 2)
        self.assertEqual(senders["telegram"].calls, [])

    def test_daily_cap_five_new_deliveries(self):
        state = post.empty_state()
        for i, slot in enumerate([1, 3, 4, 5, 1]):
            d = post.create_delivery(
                state, day=NOW.date(), slot=slot, kind="book",
                item_id=f"old{i}", text="x", now=NOW)
            d["status"] = "complete"
            for name in post.DESTINATIONS:
                d["destinations"][name]["status"] = "sent"
        self.write_state(state)
        senders = fake_senders()
        self.assertEqual(self.run_video(slot=3, senders=senders), 0)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(len(self.read_state()["deliveries"]), 5)

    def test_abandoned_after_24h(self):
        state = post.empty_state()
        old = NOW - timedelta(hours=25)
        d = post.create_delivery(state, day=old.date(), slot=5,
                                 kind="book", item_id="k003",
                                 text="old", now=old)
        d["destinations"]["telegram"]["status"] = "sent"
        d["destinations"]["discord"]["status"] = "failed"
        d["destinations"]["discord"]["attempts"] = 1
        self.write_state(state)
        senders = fake_senders()
        self.assertEqual(self.run_book(2, senders), 1)  # error reported
        state = self.read_state()
        self.assertEqual(state["deliveries"][0]["status"], "abandoned")
        self.assertEqual(state["deliveries"][1]["status"], "complete")
        # Discord never retried for the abandoned item.
        self.assertEqual(len(senders["discord"].calls), 1)

    def test_abandoned_after_max_attempts(self):
        state = post.empty_state()
        d = post.create_delivery(state, day=NOW.date(), slot=5,
                                 kind="book", item_id="k003",
                                 text="x", now=NOW - timedelta(hours=1))
        d["destinations"]["telegram"]["status"] = "sent"
        d["destinations"]["discord"].update(
            {"status": "failed", "attempts": 3})
        self.write_state(state)
        senders = fake_senders()
        self.run_book(2, senders)
        self.assertEqual(self.read_state()["deliveries"][0]["status"],
                         "abandoned")


class VideoSelectionTests(CombineTestCase):
    def test_freeze_unconfirmed_lottery_excluded(self):
        state = post.empty_state()
        en = video_post.music_candidates(self.video_bank, state, "en",
                                         date(2026, 12, 13))
        self.assertFalse(any(s["batch1_freeze"] for s in en))
        self.assertNotIn("When You Win the Lottery",
                         [s["title"] for s in en])
        vi = video_post.music_candidates(self.video_bank, state, "vi",
                                         date(2026, 12, 13))
        self.assertFalse(any(s["title_unconfirmed"] for s in vi))
        self.assertFalse(any(s["batch1_freeze"] for s in vi))
        # After the freeze the frozen songs return, in source order.
        en_after = video_post.music_candidates(
            self.video_bank, state, "en", date(2026, 12, 17))
        self.assertEqual(en_after[0]["title"], "Clock Out For Me")

    def test_added_at_new_entry_priority(self):
        bank = copy.deepcopy(self.video_bank)
        for song in bank["songs"]:
            if song["title"] == "Motivation":
                song["added_at"] = "2026-12-12"
        picks = video_post.music_candidates(bank, post.empty_state(),
                                            "en", date(2026, 12, 13))
        self.assertEqual(picks[0]["title"], "Motivation")
        # Once posted, it loses the new-entry priority.
        state = post.empty_state()
        state["videos_posted"] = [{
            "id": picks[0]["id"], "date": "2026-12-13",
            "destinations": ["telegram", "discord"]}]
        picks2 = video_post.music_candidates(bank, state, "en",
                                             date(2026, 12, 14))
        self.assertNotEqual(picks2[0]["title"], "Motivation")

    def test_oldest_complete_first_then_source_order(self):
        state = post.empty_state()
        first = video_post.music_candidates(
            self.video_bank, state, "en", date(2026, 12, 13))[0]
        state["videos_posted"] = [{
            "id": first["id"], "date": "2026-12-01",
            "destinations": ["telegram", "discord"]}]
        picks = video_post.music_candidates(self.video_bank, state, "en",
                                            date(2026, 12, 13))
        self.assertNotEqual(picks[0]["id"], first["id"])  # never-posted win
        # A partial legacy record does not count as complete.
        state["videos_posted"][0]["destinations"] = ["telegram"]
        picks = video_post.music_candidates(self.video_bank, state, "en",
                                            date(2026, 12, 13))
        self.assertEqual(picks[0]["id"], first["id"])

    def test_book_reel_30_day_rotation(self):
        bank = self.video_bank
        state = post.empty_state()
        first = video_post.book_reel_candidates(
            bank, state, date(2026, 12, 14))[0]
        state["videos_posted"] = [{
            "id": first["id"], "date": "2026-12-04",
            "destinations": ["telegram", "discord"]}]
        picks = video_post.book_reel_candidates(
            bank, state, date(2026, 12, 14))
        self.assertNotEqual(picks[0]["id"], first["id"])
        state["videos_posted"][0]["date"] = "2026-11-01"
        picks = video_post.book_reel_candidates(
            bank, state, date(2026, 12, 14))
        # Eligible again after 30 days, but never-posted reels go first.
        self.assertIn(first["id"], [r["id"] for r in picks])
        self.assertEqual(picks[-1]["id"], first["id"])


class VideoDeliveryTests(CombineTestCase):
    def test_dead_video_picks_next_and_records(self):
        picks = video_post.music_candidates(
            self.video_bank, post.empty_state(), "en", NOW.date())
        dead_id, next_id = picks[0]["id"], picks[1]["id"]

        titles = {e["id"]: e["title"] for e in
                  self.video_bank["songs"]}
        def oembed(vid):
            if vid == dead_id:
                return (404, None)
            return (200, {"author_url":
                          "https://www.youtube.com/@leinguyenpei",
                          "title": titles[vid]})

        senders = fake_senders()
        self.assertEqual(self.run_video(senders=senders, oembed=oembed), 0)
        state = self.read_state()
        self.assertEqual([d["id"] for d in state["dead_videos"]], [dead_id])
        self.assertEqual(state["deliveries"][0]["item_id"], next_id)
        self.assertEqual(senders["telegram"].calls[0][0],
                         senders["discord"].calls[0][0])

    def test_unverifiable_candidates_unknown_no_delivery(self):
        def oembed(vid):
            raise TimeoutError("slow")

        senders = fake_senders()
        self.assertEqual(self.run_video(senders=senders, oembed=oembed),
                         video_post.UNKNOWN_RETRY)
        state = self.read_state()
        self.assertEqual(state["deliveries"], [])
        self.assertEqual(state["dead_videos"], [])
        self.assertEqual(senders["telegram"].calls, [])

    def test_check_alive_verdicts(self):
        self.assertEqual(video_post.check_alive("x", lambda v: ALIVE),
                         "alive")
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (401, None)), "dead")
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (429, None)), "unverifiable")
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (503, None)), "unverifiable")
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (200, {"author_name": "Someone Else",
                                  "author_url": "https://youtube.com/@other"})),
            "dead")
        # Name matches but author_url is someone else's: dead.
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (200, {"author_name": "Alexia Le",
                                  "author_url": "https://youtube.com/@other"})),
            "dead")
        # Name-only (no author_url) proves nothing: unverifiable.
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (200, {"author_name": "Alexia Le"})),
            "unverifiable")
        # author_url matches even if the display name changed: alive.
        self.assertEqual(video_post.check_alive(
            "x", lambda v: (200, {"author_name": "Renamed Channel",
                                  "author_url": "https://www.youtube.com/@leinguyenpei"})),
            "alive")

    def test_rss_unknown_id_logged_never_posted(self):
        feed = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom"
              xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry><yt:videoId>UNKNOWN1234</yt:videoId>
                 <title>Brand new mystery</title></entry>
          <entry><yt:videoId>rK8tSIPAxrQ</yt:videoId>
                 <title>Way Up High</title></entry>
        </feed>"""
        senders = fake_senders()
        self.assertEqual(self.run_video(senders=senders,
                                        rss=lambda: feed), 0)
        state = self.read_state()
        self.assertEqual([p["id"] for p in state["pending_classification"]],
                         ["UNKNOWN1234"])
        self.assertNotEqual(state["deliveries"][0]["item_id"],
                            "UNKNOWN1234")
        self.assertNotIn("UNKNOWN1234", senders["telegram"].calls[0][0])


class DryRunAndWorkflowTests(CombineTestCase):
    def test_dry_run_cli_no_state_no_network(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ENV}
        for cmd in (
            [sys.executable, os.path.join(ROOT, "post.py"), "--slot", "2",
             "--bank", self.bank_path, "--state", self.state_path,
             "--dry-run", "--now", "2026-12-13T10:00:00"],
            [sys.executable, os.path.join(ROOT, "video_post.py"),
             "--kind", "music", "--lang", "vi", "--slot", "1",
             "--state", self.state_path, "--dry-run", "--offline",
             "--now", "2026-12-13T10:00:00"],
        ):
            out = subprocess.run(cmd, capture_output=True, text=True,
                                 env=env, timeout=30)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("text_hash=", out.stdout)
            self.assertIn("text_begin", out.stdout)
        self.assertFalse(os.path.exists(self.state_path))

    def test_workflow_contract(self):
        with open(os.path.join(ROOT, ".github", "workflows",
                               "post-daily.yml"), encoding="utf-8") as fh:
            yml = fh.read()
        self.assertIn('"7,22,37,52 * * * *"', yml)
        self.assertIn("reconcile.py --auto", yml)
        self.assertIn("concurrency:", yml)
        self.assertIn("cancel-in-progress: false", yml)
        self.assertIn("timeout-minutes: 25", yml)
        self.assertIn("--fallback-for video", yml)
        self.assertIn("git pull --rebase", yml)
        for secret in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHANNEL",
                       "DISCORD_WEBHOOK_URL"):
            self.assertIn(secret, yml)
        self.assertNotIn("FACEBOOK", yml)
        self.assertNotIn("MESSENGER", yml)
        self.assertIn("refs/heads/main", yml)
        self.assertIn("RECONCILE_CODE", yml)
        self.assertIn("belongs to slot", yml)
        self.assertIn("AUTO_POSTER_COMMIT_STATE", yml)

class Round2Tests(CombineTestCase):
    # 1) fallback crash + slot/kind guards
    def test_fallback_slots_2_and_4_end_to_end(self):
        for slot in (1, 3):
            senders = fake_senders()
            code = self.run_book(
                slot, senders,
                extra=["--fallback-for", "video", "--no-retry-partials"])
            self.assertEqual(code, 0, slot)
            delivery = self.read_state()["deliveries"][-1]
            self.assertEqual(delivery["slot"], slot)
            self.assertEqual(delivery["kind"], "book")
            self.assertEqual(delivery["fallback_for"], "video")
            self.assertEqual(senders["telegram"].calls[0][0],
                             senders["discord"].calls[0][0])
            os.remove(self.state_path)

    def test_music_slot_without_fallback_and_mismatch_guards(self):
        senders = fake_senders()
        self.assertEqual(self.run_book(1, senders), 2)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(self.run_video(kind="music", lang="en",
                                        slot=1, senders=senders), 2)
        self.assertEqual(self.run_video(kind="book_reel", slot=3,
                                        senders=senders), 2)
        self.assertEqual(senders["telegram"].calls, [])

    # 2) partial exclusion + abandoned cap/slot/same-day block
    def test_live_partial_item_never_reselected_any_kind(self):
        state = post.empty_state()
        old = NOW - timedelta(days=2)
        post.create_delivery(state, day=old.date(), slot=2, kind="music",
                             item_id="rK8tSIPAxrQ", text="x", now=old)
        post.create_delivery(state, day=old.date(), slot=1, kind="book",
                             item_id="k001", text="x", now=old)
        en = video_post.music_candidates(self.video_bank, state, "en",
                                         NOW.date())
        self.assertNotIn("rK8tSIPAxrQ", [s["id"] for s in en])
        picked = post.select_book_item(book_items(), state, 1, NOW.date())
        self.assertNotEqual(picked["id"], "k001")

    def test_abandoned_counts_cap_occupies_slot_blocks_item(self):
        state = post.empty_state()
        for slot in (1, 2, 3, 4):
            d = post.create_delivery(state, day=NOW.date(), slot=slot,
                                     kind="book", item_id=f"old{slot}",
                                     text="x", now=NOW)
            d["status"] = "complete"
        abandoned = post.create_delivery(
            state, day=NOW.date(), slot=5, kind="book",
            item_id="k003", text="x", now=NOW)
        abandoned["status"] = "abandoned"
        self.assertEqual(post.new_deliveries_today(state, NOW.date()), 5)
        self.assertIs(post.find_slot_delivery(state, NOW.date(), 5),
                      abandoned)
        picked = post.select_book_item(book_items(), state, 5, NOW.date())
        self.assertNotEqual(picked["id"], "k003")
        self.write_state(state)
        senders = fake_senders()
        # Slot 5 occupied by the abandoned delivery: error, no send.
        self.assertEqual(self.run_book(5, senders), 1)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(len(self.read_state()["deliveries"]), 5)

    # 3) scheduled date / delay across Chicago midnight
    def test_scheduled_date_delay_across_midnight(self):
        state = post.empty_state()
        state["go_live_at"] = "2026-12-14T00:00:00-06:00"
        state["go_live_date"] = "2026-12-14"
        self.write_state(state)
        run_now = datetime(2026, 12, 15, 4, 0, tzinfo=post.CHICAGO)
        senders = fake_senders()
        code = self.run_book(
            5, senders, now=run_now,
            extra=["--scheduled-for", "2026-12-14T23:37:00+00:00"])
        # Round 6: resume past the 23:00 deadline abandons +
        # alerts immediately, run non-zero, never deferred.
        self.assertEqual(code, 1)
        # Round 7: a slot first seen after its 23:00 deadline is
        # marked lost + alerted, never created/revived next day.
        saved = self.read_state()
        self.assertEqual(saved["deliveries"], [])
        self.assertEqual(saved["lost_slots"][0]["key"],
                         "2026-12-14:slot5")
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(self.run_book(
            5, senders, now=run_now + timedelta(hours=3),
            extra=["--scheduled-for", "2026-12-14T23:37:00+00:00"]), 1)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertTrue(self.read_state().get("alerts"))

    def test_manual_dispatch_uses_current_chicago_date(self):
        scheduled, day, delay = post.parse_scheduled_for(None, NOW)
        self.assertEqual((day, delay), (NOW.date(), 0))

    # 4) anti-bunching wait (mock sleeper/clock)
    def test_gap_wait_sixty_minutes_mocked(self):
        state = post.empty_state()
        delivery = post.create_delivery(
            state, day=NOW.date(), slot=1, kind="book",
            item_id="k001", text="x", now=NOW)
        for dest in delivery["destinations"].values():
            dest.update(status="sent", at=NOW.isoformat())
        waits = []
        effective, waited = post.wait_for_gap(
            state, NOW + timedelta(minutes=10),
            sleeper=waits.append)
        # Run-73 fix: gap > MAX_WAIT never sleeps (caller defers).
        self.assertEqual(waits, [])
        self.assertEqual(waited, 0.0)
        self.assertEqual(effective, NOW + timedelta(minutes=10))
        # No wait when the gap already passed / no prior delivery.
        self.assertEqual(post.wait_for_gap(
            state, NOW + timedelta(minutes=61),
            sleeper=waits.append)[1], 0.0)
        self.assertEqual(post.wait_for_gap(
            post.empty_state(), NOW, sleeper=waits.append)[1], 0.0)
        self.assertEqual(len(waits), 0)

    def test_new_delivery_waits_in_main_retry_exempt(self):
        senders = fake_senders()
        self.assertEqual(self.run_book(2, senders), 0)
        waits = []
        code = post.main(
            ["--slot", "4", "--bank", self.bank_path,
             "--state", self.state_path, "--image", self.image],
            senders=senders, environ=ENV,
            now=NOW + timedelta(minutes=5), sleeper=waits.append)
        self.assertEqual(code, 0)
        # Wait exceeds the 10-min job budget: deferred with
        # resume_at instead of sleeping 55 minutes.
        self.assertEqual(waits, [])
        delivery = self.read_state()["deliveries"][1]
        self.assertEqual(delivery["status"], "deferred")
        self.assertEqual(delivery["defer_reason"],
                         "anti_bunch_budget")
        self.assertTrue(delivery["resume_at"].startswith(
            "2026-12-13T11:00"))

    # 5) long captions: split + per-part progress + resume
    def _mock_http(self, fail_on_call=None):
        calls = []
        original = post._http_post

        def fake(url, body, ctype, timeout=60):
            calls.append(body)
            if fail_on_call is not None and len(calls) == fail_on_call:
                return False, "HTTP 500"
            return True, ""
        post._http_post = fake
        self.addCleanup(setattr, post, "_http_post", original)
        return calls

    def test_telegram_long_caption_photo_then_text_chunks(self):
        calls = self._mock_http()
        send = post.make_telegram_sender("tok", "@chan")
        parts = {"sent": []}
        text = "word " * 1000  # 5000 chars > 1024 and > 4096
        ok, _ = send(text.strip(), self.image, parts, None)
        self.assertTrue(ok)
        self.assertEqual(parts["sent"], ["photo", "text:0", "text:1"])
        self.assertEqual(len(calls), 3)
        # Short caption rides on the photo in one part.
        parts2 = {"sent": []}
        ok, _ = send("short", self.image, parts2, None)
        self.assertTrue(ok)
        self.assertEqual(parts2["sent"], ["photo_caption"])

    def test_discord_split_and_retry_resumes_parts(self):
        text = ("para one " * 300).strip()  # >2000, two chunks
        calls = self._mock_http(fail_on_call=2)
        send = post.make_discord_sender(
            "https://discord.com/api/webhooks/1/fake")
        parts = {"sent": []}
        ok, _ = send(text, self.image, parts, None)
        self.assertFalse(ok)
        self.assertEqual(parts["sent"], ["chunk:0"])
        # Retry (even text-only) sends only the missing chunk.
        calls.clear()
        self._mock_http()
        ok, _ = send(text, None, parts, None)
        self.assertTrue(ok)
        self.assertEqual(parts["sent"], ["chunk:0", "chunk:1"])

    def test_telegram_retry_mid_caption_no_duplicate_photo(self):
        text = "word " * 300  # >1024 caption, one text chunk
        self._mock_http(fail_on_call=2)
        send = post.make_telegram_sender("tok", "@chan")
        parts = {"sent": []}
        ok, _ = send(text.strip(), self.image, parts, None)
        self.assertFalse(ok)
        self.assertEqual(parts["sent"], ["photo"])
        calls = self._mock_http()
        ok, _ = send(text.strip(), self.image, parts, None)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)  # only the text chunk
        self.assertEqual(parts["sent"], ["photo", "text:0"])

    # 6) render failure degrades to text-only; cover magic check
    def test_render_failure_posts_text_only(self):
        original = post.render_poster

        def boom(item, posters_dir, style="kalanne"):
            raise RuntimeError("poster exploded")
        post.render_poster = boom
        self.addCleanup(setattr, post, "render_poster", original)
        senders = fake_senders()
        code = self.run_book(2, senders, image=False)
        self.assertEqual(code, 0)
        self.assertIsNone(senders["telegram"].calls[0][1])
        self.assertEqual(self.read_state()["deliveries"][0]["status"],
                         "complete")
        resolver = post.make_image_resolver(book_items(), self.dir)
        self.assertIsNone(resolver({"kind": "book", "item_id": "k001"}))

    def test_cover_magic_bytes_and_content_type(self):
        self.assertTrue(post.is_image_bytes(b"\xff\xd8\xff\xe0rest"))
        self.assertTrue(post.is_image_bytes(b"RIFF\x00\x00\x00\x00WEBP"))
        self.assertFalse(post.is_image_bytes(b"<html>not image</html>"))

        class FakeResp:
            headers = {"Content-Type": "text/html"}

            def read(self):
                return b"<html>error page</html>"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        original = post.urllib.request.urlopen
        post.urllib.request.urlopen = lambda url, timeout=15: FakeResp()
        self.addCleanup(setattr, post.urllib.request, "urlopen", original)
        self.assertIsNone(post.cover_for(book_items()[0]))

    # 7) live preflight both credentials, no attempts burned
    def test_live_preflight_mocked(self):
        config, error = post.preflight(ENV)
        self.assertIsNone(error)

        def good(url, timeout=15):
            if "getMe" in url or "getChat" in url:
                return 200, {"ok": True}
            return 200, {"id": "123"}
        self.assertIsNone(post.live_preflight(config, getter=good))

        def dead_webhook(url, timeout=15):
            if "getMe" in url or "getChat" in url:
                return 200, {"ok": True}
            return 404, None
        error = post.live_preflight(config, getter=dead_webhook)
        self.assertIn("discord", error)
        self.assertNotIn("fake", error)  # no secret in the message

        def dead_bot(url, timeout=15):
            return 401, None
        self.assertIn("telegram",
                      post.live_preflight(config, getter=dead_bot))
        # Missing channel is a failure, not a silent default.
        config, error = post.preflight(
            {"TELEGRAM_BOT_TOKEN": "x",
             "DISCORD_WEBHOOK_URL":
                 "https://discord.com/api/webhooks/1/fake"})
        self.assertIsNone(config)
        self.assertIn("TELEGRAM_CHANNEL", error)

    def test_dead_credential_burns_no_partial_attempts(self):
        state = post.empty_state()
        d = post.create_delivery(state, day=NOW.date(), slot=5,
                                 kind="book", item_id="k003",
                                 text="x", now=NOW)
        d["destinations"]["telegram"]["status"] = "sent"
        d["destinations"]["discord"].update(
            {"status": "failed", "attempts": 1})
        self.write_state(state)
        senders = fake_senders()
        code = self.run_book(
            1, senders,
            credential_checker=lambda cfg: "preflight failed — dead")
        self.assertEqual(code, 2)
        self.assertEqual(senders["telegram"].calls, [])
        after = self.read_state()["deliveries"][0]
        self.assertEqual(after["destinations"]["discord"]["attempts"], 1)
        self.assertEqual(after["status"], "partial")

    # 8) fallback does not swallow unresolved partials (exit 4)
    def test_no_video_with_unresolved_partial_exits_4(self):
        state = post.empty_state()
        d = post.create_delivery(state, day=NOW.date(), slot=1,
                                 kind="book", item_id="k001",
                                 text="x", now=NOW)
        d["destinations"]["telegram"]["status"] = "sent"
        d["destinations"]["discord"].update(
            {"status": "failed", "attempts": 1})
        self.write_state(state)
        senders = fake_senders(dc_fail=1)  # retry fails again

        def oembed(vid):
            raise TimeoutError("slow")
        code = self.run_video(senders=senders, oembed=oembed)
        self.assertEqual(code, video_post.UNKNOWN_RETRY)
        # Fallback poster itself succeeds in the same slot...
        code = self.run_book(
            3, fake_senders(),
            extra=["--fallback-for", "video", "--no-retry-partials"])
        self.assertEqual(code, 0)
        # ...but the workflow contract keeps the run red (code 4).
        with open(os.path.join(ROOT, ".github", "workflows",
                               "post-daily.yml"), encoding="utf-8") as fh:
            self.assertIn('"$MAIN_CODE" -eq 4', fh.read())

    # 12) sender errors sanitized before state.json
    def test_error_sanitized_no_url_token_webhook(self):
        class LeakySender:
            def __call__(self, text, image, parts=None, on_progress=None):
                raise RuntimeError(
                    "POST https://discord.com/api/webhooks/123/SECRET "
                    "failed for bot 123456789:AAEsecret-token-value-here")
        senders = {"telegram": LeakySender(), "discord": FakeSender()}
        self.assertEqual(self.run_book(2, senders), 1)
        with open(self.state_path, encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn("SECRET", raw)
        self.assertNotIn("AAEsecret", raw)
        self.assertNotIn("api/webhooks", raw)
        delivery = self.read_state()["deliveries"][0]
        self.assertIn("[url]", delivery["destinations"]
                      ["telegram"]["error"])

    # Book Reel end-to-end with the verified mapping
    def test_book_reel_e2e_specific_book_caption(self):
        senders = fake_senders()
        code = self.run_video(kind="book_reel", slot=4, senders=senders)
        self.assertEqual(code, 0)
        text = senders["telegram"].calls[0][0]
        self.assertEqual(text, senders["discord"].calls[0][0])
        self.assertIn("YouTube: https://www.youtube.com/@leinguyenpei",
                      text)
        # First enabled reel is LNNdiF_5VGo (the 4
        # needs_context_evidence reels are disabled in round 4).
        self.assertIn("https://youtube.com/shorts/LNNdiF_5VGo", text)
        self.assertTrue(text.endswith(
            "Read: https://www.kalannestudio.com/books/"
            "the-woman-he-cannot-possess"
            "?utm_source=dt&utm_medium=auto"
            "&utm_content=LNNdiF_5VGo\n"
            "YouTube: https://www.youtube.com/@leinguyenpei"))
        # The no-book reel is never a candidate.
        picks = video_post.book_reel_candidates(
            self.video_bank, post.empty_state(), NOW.date())
        self.assertNotIn("ced3Qs5LpNo", [r["id"] for r in picks])
        self.assertEqual(len(picks), 9)



class Round3Tests(CombineTestCase):
    """Registry, caption audit, UTM, book-page alive check,
    atomic splitter, preview suppression, lottery posters."""

    # 1) registry + mutation guards
    def test_registry_valid_and_mutations_fail(self):
        self.assertEqual(post.validate_registry(post._REGISTRY), [])
        self.assertEqual(len(post.BOOKS_BY_ID), 18)
        # Mutation: stored book_url swapped to another book.
        bank = copy.deepcopy(self.video_bank)
        reel = bank["book_reels"][0]  # quietly-rich
        reel["book_url"] = ("https://www.kalannestudio.com/books/"
                            "borrowed-death")
        self.assertTrue(any("wrong book" in p
                            for p in video_post.validate_bank(bank)))
        # Mutation: stored title swapped.
        bank = copy.deepcopy(self.video_bank)
        bank["book_reels"][0]["book_title"] = "Borrowed Death"
        self.assertTrue(any("disagrees with registry title" in p
                            for p in video_post.validate_bank(bank)))
        # Mutation: registry slug reused for another book.
        registry = copy.deepcopy(post._REGISTRY)
        registry["books"][0]["slug"] = registry["books"][1]["slug"]
        self.assertTrue(any("duplicate slug" in p
                            for p in post.validate_registry(registry)))
        # Unknown book_id / unverified mapping / non-bool enabled /
        # disabled without hold_reason all fail.
        for mutate in (
                lambda b: b["songs"][0].update(book_id="no-such-book"),
                lambda b: b["book_reels"][0]["mapping"].update(
                    status="pending"),
                lambda b: b["songs"][0].update(enabled="yes"),
                lambda b: b["songs"][0].update(enabled=False)):
            bank = copy.deepcopy(self.video_bank)
            mutate(bank)
            self.assertTrue(video_post.validate_bank(bank), mutate)
        # Enabled entry pointing at a held book fails.
        bank = copy.deepcopy(self.video_bank)
        bank["book_reels"][6]["book_id"] = "the-winning-illusion"
        self.assertTrue(any("held" in p
                            for p in video_post.validate_bank(bank)))

    def test_provenance_filled(self):
        paired = [s for s in self.video_bank["songs"] if s["book_id"]]
        self.assertEqual(len(paired), 24)
        for song in paired:
            self.assertEqual(song["mapping"]["source"],
                             "SONG_EBOOK_MAP.md")
            self.assertEqual(song["mapping"]["verified_at"],
                             "2026-12-02")
        flagged = [r["id"] for r in self.video_bank["book_reels"]
                   if r.get("mapping")
                   and r["mapping"].get("needs_context_evidence")]
        self.assertEqual(sorted(flagged),
                         ["MyBSy7XbCG8", "Tfp0_5MrxYk",
                          "ccOf3B-fk9M", "mVrzEKK8Z3U"])

    # 2+3+4+6) audit every enabled song/reel + every active book poster
    def test_audit_all_captions(self):
        count = 0
        for song in self.video_bank["songs"]:
            if song["enabled"] is not True:
                continue
            text = post.compose_music_message(
                song["title"], song["id"], song["lang"],
                song["book_id"])
            self.assertEqual(post.audit_caption_links(
                text, kind="music", book_id=song["book_id"],
                video_id=song["id"], utm_content=song["id"]), [],
                song["id"])
            count += 1
        self.assertEqual(count, 78)  # all but the lottery song
        for reel in self.video_bank["book_reels"]:
            if reel["enabled"] is not True:
                continue
            text = post.compose_book_reel_message(
                reel["title"], reel["id"], reel["book_id"])
            self.assertEqual(post.audit_caption_links(
                text, kind="book_reel", book_id=reel["book_id"],
                video_id=reel["id"], utm_content=reel["id"]), [],
                reel["id"])
        for item in book_items():
            text = post.compose_book_message(item)
            book = post.book_for_title(item["book_title"])
            self.assertEqual(post.audit_caption_links(
                text, kind="book", book_id=book["book_id"],
                utm_content=item["id"]), [], item["id"])
        # A poster for every ACTIVE registry book audits clean,
        # even with conflicting URLs planted in the body.
        for book in post.BOOKS_BY_ID.values():
            if book["status"] != "active":
                continue
            item = {"id": "kX", "book_title": book["title"],
                    "text": "Lesson. https://www.kalannestudio.com/ "
                            "https://www.kalannestudio.com/books/"
                            "borrowed-death https://t.me/kalannestudio"}
            text = post.compose_book_message(item)
            urls = post.caption_urls(text)
            self.assertEqual(len(urls), 2, book["book_id"])
            self.assertIn(f"/books/{book['slug']}?", urls[0])
            self.assertEqual(urls[1], post.YOUTUBE_CHANNEL_URL)

    def test_audit_catches_bad_captions(self):
        good = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en", "think-like-a-stoic")
        cases = [
            good.replace("think-like-a-stoic", "borrowed-death"),
            good + "\nhttps://www.kalannestudio.com/books/quietly-rich",
            good.replace("utm_source=dt", "utm_source=x"),
            good.replace("https://youtube.com/shorts/5DUbayOJBYI\n\n",
                         "") + "\nhttps://youtube.com/shorts/5DUbayOJBYI",
        ]
        for text in cases:
            self.assertTrue(post.audit_caption_links(
                text, kind="music", book_id="think-like-a-stoic",
                video_id="5DUbayOJBYI", utm_content="5DUbayOJBYI"),
                text)

    # 5) book page alive check (mocked fetcher)
    def _checker(self, responses):
        calls = []

        def fetcher(url):
            calls.append(url)
            result = responses[url]
            if isinstance(result, Exception):
                raise result
            return result
        return post.BookPageChecker(fetcher=fetcher), calls

    def test_book_page_checker_verdicts_and_cache(self):
        base = "https://www.kalannestudio.com/books/quietly-rich"
        checker, calls = self._checker(
            {base: (200, base, "Quietly Rich — Kalanne")})
        self.assertEqual(checker("quietly-rich"), "alive")
        self.assertEqual(checker("quietly-rich"), "alive")
        self.assertEqual(len(calls), 1)  # cached
        for response, want in (
                ((404, base, ""), "dead"),
                ((200, "https://www.kalannestudio.com/", "Kalanne"),
                 "dead"),  # SPA fallback to homepage
                ((200, base, "Borrowed Death — Kalanne"), "dead"),
                ((503, base, ""), "unverifiable"),
                ((429, base, ""), "unverifiable"),
                (TimeoutError("slow"), "unverifiable")):
            checker, _ = self._checker({base: response})
            self.assertEqual(checker("quietly-rich"), want, response)
        # Library index.
        checker, _ = self._checker(
            {"https://www.kalannestudio.com/books":
             (200, "https://www.kalannestudio.com/books",
              "All Ebooks — The Kalanne Library")})
        self.assertEqual(checker(None), "alive")
        # Held/unknown book never alive.
        self.assertEqual(checker("the-winning-illusion"), "dead")

    def test_dead_book_page_skips_video_candidate(self):
        senders = fake_senders()
        # First EN candidate's book dead -> next candidate posts,
        # caption still specific (never generic degradation).
        first = video_post.music_candidates(
            self.video_bank, post.empty_state(), "en", NOW.date())[0]
        code = video_post.main(
            ["--kind", "music", "--lang", "en", "--slot", "3",
             "--bank", os.path.join(ROOT, "video_bank.json"),
             "--content-bank", self.bank_path,
             "--state", self.state_path],
            senders=senders, environ=ENV, now=NOW,
            oembed_fetcher=lambda vid: ALIVE,
            rss_fetcher=lambda: "<feed xmlns='http://www.w3.org/2005/Atom'></feed>",
            sleeper=lambda s: None,
            book_checker=lambda bid: "dead" if bid == first["book_id"]
            and first["book_id"] else "alive")
        if first["book_id"]:
            self.assertEqual(code, 0)
            delivery = self.read_state()["deliveries"][0]
            self.assertNotEqual(delivery["item_id"], first["id"])

    def test_dead_book_page_skips_poster_candidate(self):
        senders = fake_senders()
        code = post.main(
            ["--slot", "2", "--bank", self.bank_path,
             "--state", self.state_path, "--image", self.image],
            senders=senders, environ=ENV, now=NOW,
            sleeper=lambda s: None,
            book_checker=lambda bid: "unverifiable"
            if bid == "metabolic-sabotage" else "alive")
        self.assertEqual(code, 0)
        delivery = self.read_state()["deliveries"][0]
        self.assertNotEqual(delivery["item_id"], "k001")
        self.assertIn("/books/", delivery["text"])
        self.assertNotIn("kalannestudio.com/?", delivery["text"])

    # 7) atomic splitter + preview suppression
    def test_splitter_never_cuts_url_or_footer(self):
        text = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en", "think-like-a-stoic")
        long_text = ("word " * 600).strip() + "\n\n" + text
        for limit in (2000, 4096):
            chunks = post.split_text(long_text, limit)
            self.assertTrue(all(len(c) <= limit for c in chunks))
            joined = "\n".join(chunks)
            for url in post.caption_urls(text):
                self.assertIn(url, joined)
                self.assertTrue(any(url in c for c in chunks))
            footer = [c for c in chunks if "Books: Think" in c]
            self.assertEqual(len(footer), 1)
            self.assertIn("YouTube: https://www.youtube.com/"
                          "@leinguyenpei", footer[0])

    def test_preview_suppression_flags(self):
        calls = []
        original = post._http_post

        def fake(url, body, ctype, timeout=60):
            calls.append(body)
            return True, ""
        post._http_post = fake
        self.addCleanup(setattr, post, "_http_post", original)
        text = ("word " * 600).strip()  # >2000 Discord, >1024 TG
        send = post.make_discord_sender(
            "https://discord.com/api/webhooks/1/fake")
        ok, _ = send(text, self.image, {"sent": []}, None)
        self.assertTrue(ok)
        payloads = [c for c in calls if b'"content"' in c]
        self.assertTrue(all(b'"flags": 4' in c for c in payloads))
        calls.clear()
        ok, _ = send(text, None, {"sent": []}, None)
        self.assertTrue(ok)
        # flags 4 on EVERY chunk (round 5): attachment is visual.
        self.assertTrue(all(b'"flags": 4' in c for c in calls))
        calls.clear()
        tg = post.make_telegram_sender("tok", "@chan")
        ok, _ = tg(text, None, {"sent": []}, None)
        self.assertTrue(ok)
        self.assertIn(b"link_preview_options", calls[0])
        calls.clear()
        ok, _ = tg(text, self.image, {"sent": []}, None)
        self.assertTrue(ok)
        # photo first, then text chunk(s) with preview disabled
        self.assertIn(b'"is_disabled": true', calls[-1])

    # 8) lottery/gambling posters excluded
    def test_lottery_posters_excluded_from_rotation(self):
        items = book_items() + [
            {"id": "k960", "slot": 1, "type": "quote",
             "text": "Lottery lesson.", "book_title":
             "The Winning Illusion", "poster_text": "x"},
            {"id": "k961", "slot": 1, "type": "quote",
             "text": "Baccarat lesson.", "book_title":
             "Cracking the Baccarat Code", "poster_text": "x"}]
        picks = post.select_book_candidates(
            items, post.empty_state(), 1, NOW.date())
        self.assertNotIn("k960", [i["id"] for i in picks])
        self.assertNotIn("k961", [i["id"] for i in picks])
        for item in items[3:]:
            with self.assertRaises(ValueError):
                post.compose_book_message(item)
        self.assertEqual(
            post.BOOKS_BY_ID["the-winning-illusion"]["hold_reason"],
            "lottery_theme")
        self.assertEqual(
            post.BOOKS_BY_ID["cracking-the-baccarat-code"]
            ["hold_reason"], "gambling_theme")


if __name__ == "__main__":
    unittest.main()
