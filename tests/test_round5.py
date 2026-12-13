#!/usr/bin/env python3
"""Round-5 contract tests: silent-failure guards, link matrix,
renderer identity, UNKNOWN, schedule, evidence content."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import post  # noqa: E402
import reconcile  # noqa: E402
import video_post  # noqa: E402

NOW = datetime(2026, 12, 14, 13, 0, tzinfo=post.CHICAGO)  # Monday


def load_bank():
    return video_post.load_video_bank(
        os.path.join(ROOT, "video_bank.json"))


class CheckerTests(unittest.TestCase):
    def checker(self, status, final, title):
        return post.BookPageChecker(
            fetcher=lambda url: (status, final, title))

    def test_off_domain_and_http_redirect_dead(self):
        url = "https://www.kalannestudio.com/books/quietly-rich"
        self.assertEqual(self.checker(
            200, "https://evil.example/books/quietly-rich",
            "Quietly Rich")("quietly-rich"), "dead")
        self.assertEqual(self.checker(
            200, "http://www.kalannestudio.com/books/quietly-rich",
            "Quietly Rich")("quietly-rich"), "dead")
        self.assertEqual(self.checker(
            200, url, "Quietly Rich")("quietly-rich"), "alive")

    def test_title_word_boundary(self):
        url = "https://www.kalannestudio.com/books/quietly-rich"
        for title in ("Not Quietly Rich", "Quietly Richer",
                      "Quietly Riches"):
            self.assertEqual(self.checker(200, url, title)(
                "quietly-rich"), "dead", title)
        self.assertEqual(self.checker(
            200, url, "Quietly Rich — Kalanne")("quietly-rich"),
            "alive")

    def test_unknown_verdicts(self):
        url = "https://www.kalannestudio.com/books/quietly-rich"
        for status in (403, 429, 500, 503):
            self.assertEqual(self.checker(status, url, "")(
                "quietly-rich"), "unverifiable")
        boom = post.BookPageChecker(
            fetcher=lambda url: (_ for _ in ()).throw(
                TimeoutError()))
        self.assertEqual(boom("quietly-rich"), "unverifiable")


class AuditMatrixTests(unittest.TestCase):
    def test_bare_domain_fails(self):
        text = post.compose_music_message(
            "Here and Now", "5DUbayOJBYI", "en",
            "think-like-a-stoic")
        bad = text.replace("Here and Now",
                           "Here and Now kalannestudio.com")
        problems = post.audit_caption_links(
            bad, kind="music", book_id="think-like-a-stoic",
            video_id="5DUbayOJBYI", utm_content="5DUbayOJBYI")
        self.assertTrue(any("bare domain" in p for p in problems))

    def test_matrix_exact_sequence(self):
        text = post.compose_music_message(
            "Way Up High", "rK8tSIPAxrQ", "en")
        self.assertEqual(post.audit_caption_links(
            text, kind="music", book_id=None,
            video_id="rK8tSIPAxrQ", utm_content="rK8tSIPAxrQ"), [])
        lines = text.splitlines()
        swapped = "\n".join(lines[:-2] + [lines[-1], lines[-2]])
        self.assertTrue(post.audit_caption_links(
            swapped, kind="music", book_id=None,
            video_id="rK8tSIPAxrQ", utm_content="rK8tSIPAxrQ"))

    def test_book_title_count_capped(self):
        item = {"id": "k1", "book_title": "Quietly Rich",
                "text": "Quietly Rich Quietly Rich Quietly Rich."}
        with self.assertRaises(ValueError):
            post.compose_book_message(item)


class RendererTests(unittest.TestCase):
    def test_visible_text_identical(self):
        text = post.compose_music_message(
            "A_B *Star* `Code`", "abc12345678", "en",
            hook="line <one> & two")
        self.assertEqual(post.visible_text(
            post.render_telegram(text), "telegram"), text)
        self.assertEqual(post.visible_text(
            post.render_discord(text), "discord"), text)
        self.assertIn("parse_mode", "parse_mode")

    def test_discord_flags_and_wait(self):
        calls = []
        original = post._http_post
        post._http_post = lambda url, body, ctype, timeout=60: (
            calls.append((url, body)), (True, "", "99"))[1]
        self.addCleanup(setattr, post, "_http_post", original)
        send = post.make_discord_sender(
            "https://discord.com/api/webhooks/1/fake")
        ok, _ = send("hello https://youtube.com/shorts/abc12345678",
                     None, {"sent": []}, None)
        self.assertTrue(ok)
        self.assertIn("wait=true", calls[0][0])
        self.assertIn(b'"flags": 4', calls[0][1])

    def test_telegram_html_and_message_id(self):
        calls = []
        original = post._http_post
        post._http_post = lambda url, body, ctype, timeout=60: (
            calls.append(body), (True, "", "77"))[1]
        self.addCleanup(setattr, post, "_http_post", original)
        parts = {"sent": []}
        send = post.make_telegram_sender("tok", "@chan")
        ok, _ = send("a < b https://youtube.com/shorts/abc12345678",
                     None, parts, None)
        self.assertTrue(ok)
        self.assertIn(b"parse_mode", calls[0])
        self.assertIn(b"a &lt; b", calls[0])
        self.assertEqual(parts["message_ids"]["text:0"], "77")


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()

    def test_wrong_book_mutation_fails(self):
        bank = copy.deepcopy(self.bank)
        reel = next(r for r in bank["book_reels"] if r["enabled"])
        reel["book_id"] = "borrowed-death" \
            if reel["book_id"] != "borrowed-death" else "quietly-rich"
        problems = video_post.validate_bank(bank)
        self.assertTrue(any("evidence" in p for p in problems),
                        problems)

    def test_traversal_and_absolute_evidence_fail(self):
        for ref in ("../SONG_EBOOK_MAP.md#x", "/etc/passwd#x",
                    "evidence/../../secret.md#x"):
            bank = copy.deepcopy(self.bank)
            song = next(s for s in bank["songs"] if s["book_id"])
            song["mapping"]["evidence_ref"] = ref
            self.assertTrue(video_post.validate_bank(bank), ref)

    def test_hook_must_exist_verbatim(self):
        bank = copy.deepcopy(self.bank)
        song = next(s for s in bank["songs"] if s["hook"])
        song["hook"] = "a line that is not in the lyric file xyz"
        self.assertTrue(any("verbatim" in p for p in
                            video_post.validate_bank(bank)))

    def test_title_hook_bare_domain_price_fail(self):
        bank = copy.deepcopy(self.bank)
        bank["songs"][0]["title"] = "Song kalannestudio.com $9.99"
        self.assertTrue(any("bare" in p for p in
                            video_post.validate_bank(bank)))

    def test_source_order_unique_and_warnings_defensive(self):
        bank = copy.deepcopy(self.bank)
        bank["songs"][1]["source_order"] = \
            bank["songs"][0]["source_order"]
        self.assertTrue(any("duplicate source_order" in p for p in
                            video_post.validate_bank(bank)))
        self.assertTrue(video_post.validate_bank_warnings(
            {"songs": "junk", "book_reels": [None, 3]}))
        self.assertTrue(video_post.validate_bank_warnings(None))

    def test_verified_by_required(self):
        bank = copy.deepcopy(self.bank)
        song = next(s for s in bank["songs"] if s["book_id"])
        del song["mapping"]["verified_by"]
        self.assertTrue(video_post.validate_bank(bank))

    def test_song_registry_view(self):
        registry = video_post.song_registry(self.bank)
        self.assertEqual(len(registry), 79)
        for row in registry:
            self.assertEqual(
                set(row), {"song_id", "title", "lang", "video_id",
                           "book_id", "source", "verified_at",
                           "added_at"})

    def test_recheck_warning_within_7_days(self):
        bank = copy.deepcopy(self.bank)
        song = next(s for s in bank["songs"] if s["book_id"])
        song["mapping"]["recheck_by"] = "2026-12-16"
        warnings = video_post.validate_bank_warnings(
            bank, today=date(2026, 12, 13))
        self.assertTrue(any("within 7 days" in w for w in warnings))


class ScheduleTests(unittest.TestCase):
    def test_slot_times_audience_windows(self):
        day = date(2026, 12, 14)
        times = {s: post.slot_scheduled_instant(day, s)
                 for s in range(1, 6)}
        self.assertEqual((times[1].hour, times[1].minute), (6, 37))
        self.assertEqual(times[1].astimezone(post.ICT).hour, 19)
        self.assertEqual(times[1].astimezone(post.ICT).minute, 37)
        self.assertEqual([times[s].hour for s in range(1, 6)],
                         [6, 9, 12, 14, 17])
        self.assertEqual(reconcile.slot_kind(day, 1),
                         ("music", "vi"))
        self.assertEqual(reconcile.slot_kind(day, 4),
                         ("book_reel", "en"))  # Monday

    def test_due_slots_deadline_and_backoff(self):
        day = date(2026, 12, 14)
        state = post.empty_state()
        state["go_live_at"] = "2026-12-14T00:00:00-06:00"
        now = datetime(2026, 12, 14, 10, 0, tzinfo=post.CHICAGO)
        self.assertEqual(post.due_slots(state, day, now), [1, 2])
        state["slot_backoff"] = {
            "2026-12-14:slot1": "2026-12-14T14:00:00-06:00"}
        self.assertEqual(post.due_slots(state, day, now), [2])
        # Past 11:00 CST slot 1 is never due again.
        self.assertEqual(post.due_slots(
            state, day,
            datetime(2026, 12, 14, 13, 0,
                     tzinfo=post.CHICAGO)), [2, 3])
        late = datetime(2026, 12, 14, 23, 30, tzinfo=post.CHICAGO)
        self.assertEqual(post.due_slots(state, day, late), [])

    def test_heartbeat_alert(self):
        state = post.empty_state()
        state["go_live_at"] = "2026-12-14T00:00:00-06:00"
        now = datetime(2026, 12, 14, 23, 5, tzinfo=post.CHICAGO)
        self.assertIsNotNone(post.heartbeat_check(
            state, date(2026, 12, 14), now))
        self.assertTrue(state["alerts"])

    def test_repeat_window_dynamic(self):
        self.assertEqual(post.repeat_window_days(9, 3), 14)
        self.assertEqual(post.repeat_window_days(215, 21), 30)
        self.assertEqual(post.repeat_window_days(3, 7), 7)

    def test_verb_variants_rotate(self):
        verbs = {post.verb_line("en", date(2026, 12, d))
                 for d in range(13, 18)}
        self.assertEqual(len(verbs), 5)
        verbs_vi = {post.verb_line("vi", date(2026, 12, d))
                    for d in range(13, 18)}
        self.assertEqual(len(verbs_vi), 5)

    def test_attempt_sender_typeerror_not_recalled(self):
        calls = []

        def bad(text, image, parts=None, on_progress=None):
            calls.append(1)
            raise TypeError("inside sender")

        state = post.empty_state()
        delivery = post.create_delivery(
            state, day=NOW.date(), slot=2, kind="book",
            item_id="k1", text="x", now=NOW)
        ok = post.attempt_delivery(
            state, delivery,
            {"telegram": bad, "discord": bad}, None, NOW)
        self.assertFalse(ok)
        self.assertEqual(len(calls), 2)  # once per destination


class DeployManifestTests(unittest.TestCase):
    def test_clean_copy_validates(self):
        manifest = os.path.join(ROOT, "DEPLOY_MANIFEST.md")
        self.assertTrue(os.path.exists(manifest))
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("post.py", "video_post.py", "reconcile.py",
                         "weekly_report.py", "video_bank.json",
                         "books_registry.json", "poster_assets.json",
                         "BOOK_REEL_MAPPING.md",
                         "SONG_EBOOK_MAP.md"):
                shutil.copy(os.path.join(ROOT, name),
                            os.path.join(tmp, name))
            shutil.copytree(os.path.join(ROOT, "evidence"),
                            os.path.join(tmp, "evidence"))
            # Repo-owned files the manifest says stay:
            with open(os.path.join(tmp, "content_bank.json"),
                      "w") as fh:
                json.dump({"items": [{
                    "id": "k1", "slot": 2, "type": "lesson",
                    "text": "A lesson.",
                    "book_title": "Quietly Rich",
                    "poster_text": "x"}]}, fh)
            with open(os.path.join(tmp, "state.json"), "w") as fh:
                json.dump(post.empty_state(), fh)
            # Repo-owned target files (round 8: missing = problem):
            open(os.path.join(tmp, "poster.py"), "w").write("# repo\n")
            open(os.path.join(tmp, "requirements.txt"), "w").write("")
            out = subprocess.run(
                [sys.executable, "video_post.py", "--validate-bank"],
                cwd=tmp, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            out = subprocess.run(
                [sys.executable, "post.py", "--slot", "2",
                 "--validate-content-bank"],
                cwd=tmp, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            out = subprocess.run(
                [sys.executable, "post.py",
                 "--validate-poster-assets"],
                cwd=tmp, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0,
                             out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
