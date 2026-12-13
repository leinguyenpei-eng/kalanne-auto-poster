#!/usr/bin/env python3
"""Round-6 contract tests: reconcile drives existing, gap on
existing, resume>deadline abandon, job budget, heartbeat/lost
once, commit push-reject, caption content audit, title
confirmation history, weekly UTM CSV/fatigue, oEmbed thumbnail,
caption polish. Fake senders/mocks only, no network/secrets."""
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
import weekly_report  # noqa: E402

ENV = {"TELEGRAM_BOT_TOKEN": "fake", "TELEGRAM_CHANNEL": "@x",
       "DISCORD_WEBHOOK_URL":
       "https://discord.com/api/webhooks/1/fake"}
DAY = date(2026, 12, 14)  # Monday


class FakeSender:
    def __init__(self, ok=True):
        self.calls = []
        self.ok = ok

    def __call__(self, text, image, parts=None, on_progress=None):
        self.calls.append((text, image))
        return self.ok, "" if self.ok else "boom"


def senders(ok=True):
    return {"telegram": FakeSender(ok), "discord": FakeSender(ok)}


def delivery(state, slot=5, day=DAY, status="deferred",
             resume=None, kind="book", item="k006"):
    d = post.create_delivery(
        state, day=day, slot=slot, kind=kind, item_id=item,
        text="x", now=datetime(day.year, day.month, day.day, 17, 7,
                               tzinfo=post.CHICAGO),
        resume_at=resume, defer_reason="test" if resume else None)
    d["status"] = status
    return d


class ReconcileDriveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_path = os.path.join(self.tmp.name, "state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, state):
        post.save_json(self.state_path, state)

    def read(self):
        return json.load(open(self.state_path))

    def test_slot5_deferred_driven_end_of_day(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        state["go_live_date"] = DAY.isoformat()
        for slot in (1, 2, 3, 4):
            done = delivery(state, slot=slot, status="complete",
                            item=f"k{slot}")
            for name in post.DESTINATIONS:
                done["destinations"][name].update(
                    status="sent", attempts=1,
                    at=f"2026-12-14T{6 + slot * 3:02d}:00:00-06:00")
        resume = datetime(2026, 12, 14, 21, 30,
                          tzinfo=post.CHICAGO)
        delivery(state, resume=resume)
        self.write(state)
        fake = senders()
        now = datetime(2026, 12, 14, 21, 45, tzinfo=post.CHICAGO)
        result = reconcile.reconcile(
            DAY, now, state_path=self.state_path, senders=fake,
            environ=ENV, sleeper=lambda s: None,
            credential_checker=lambda c: None,
            oembed_fetcher=lambda vid: (404, None),
            rss_fetcher=lambda: "<feed/>",
            book_checker=lambda book_id: "alive")
        self.assertEqual(result["driven"]["completed"],
                         ["2026-12-14:slot5:book:k006"])
        self.assertEqual(len(fake["telegram"].calls), 1)
        self.assertEqual(self.read()["deliveries"][0]["status"],
                         "complete")

    def test_partial_driven_and_gap_respected(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        state["go_live_date"] = DAY.isoformat()
        # Slot 4 sent 21:00 both places; slot5 partial missing
        # discord, telegram sent 21:05. Driving at 21:30 must
        # wait for the 60-min gap on discord (until 22:00).
        d4 = delivery(state, slot=4, status="complete", item="k1")
        for name in post.DESTINATIONS:
            d4["destinations"][name].update(
                status="sent", attempts=1,
                at="2026-12-14T21:00:00-06:00")
        d5 = delivery(state, status="partial")
        d5["destinations"]["telegram"].update(
            status="sent", attempts=1,
            at="2026-12-14T21:05:00-06:00")
        self.write(state)
        fake = senders()
        slept = []
        now = datetime(2026, 12, 14, 21, 30, tzinfo=post.CHICAGO)
        result = reconcile.drive_existing(
            self.state_path, now, senders=fake, environ=ENV,
            sleeper=slept.append,
            credential_checker=lambda c: None)
        # Wait 30m exceeds the 10m sleep budget: deferred to
        # the exact gap instant 22:00, nothing sent early.
        self.assertEqual(result["deferred_budget"],
                         ["2026-12-14:slot5:book:k006"])
        self.assertEqual(slept, [])
        self.assertEqual(fake["discord"].calls, [])
        saved = self.read()["deliveries"][1]
        self.assertTrue(saved["resume_at"].startswith(
            "2026-12-14T22:00"))
        later = reconcile.drive_existing(
            self.state_path,
            datetime(2026, 12, 14, 22, 0, tzinfo=post.CHICAGO),
            senders=fake, environ=ENV, sleeper=slept.append,
            credential_checker=lambda c: None)
        self.assertTrue(later["completed"])
        self.assertEqual(fake["telegram"].calls, [])
        self.assertEqual(len(fake["discord"].calls), 1)

    def test_existing_gap_defers_past_budget(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        d4 = delivery(state, slot=4, status="complete", item="k1")
        for name in post.DESTINATIONS:
            d4["destinations"][name].update(
                status="sent", attempts=1,
                at="2026-12-14T20:00:00-06:00")
        d5 = delivery(state, status="partial")
        now = datetime(2026, 12, 14, 20, 5, tzinfo=post.CHICAGO)
        outcome = post.attempt_existing_delivery(
            state, d5, senders(), None, now,
            sleeper=lambda s: None)
        self.assertEqual(outcome, "deferred")  # wait 55m > budget
        self.assertEqual(d5["defer_reason"], "anti_bunch_budget")

    def test_resume_past_deadline_abandons_immediately(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        resume = datetime(2026, 12, 15, 6, 37,
                          tzinfo=post.CHICAGO)
        d = delivery(state, resume=resume, kind="music",
                     item="abc12345678")
        d["lang"] = "vi"
        now = datetime(2026, 12, 14, 22, 0, tzinfo=post.CHICAGO)
        outcome = post.attempt_existing_delivery(
            state, d, senders(), None, now,
            sleeper=lambda s: None)
        self.assertEqual(outcome, "abandoned")
        self.assertTrue(state["alerts"])

    def test_job_budget_defers_remaining_slots(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        state["go_live_date"] = DAY.isoformat()
        self.write(state)
        calls = []
        elapsed = [0.0]

        def runner(slot, kind, lang):
            calls.append(slot)
            elapsed[0] = 9999.0  # slot work eats the budget
            return 0

        now = datetime(2026, 12, 14, 10, 0, tzinfo=post.CHICAGO)
        result = reconcile.reconcile(
            DAY, now, state_path=self.state_path,
            runner=runner, job_budget_seconds=60,
            clock=lambda: elapsed[0])
        self.assertEqual(calls, [1])
        self.assertEqual(result["deferred_budget"], [2])

    def test_check_due_gate(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        state["go_live_date"] = DAY.isoformat()
        early = datetime(2026, 12, 14, 5, 0, tzinfo=post.CHICAGO)
        self.assertFalse(reconcile.check_due(state, DAY, early))
        due = datetime(2026, 12, 14, 7, 0, tzinfo=post.CHICAGO)
        self.assertTrue(reconcile.check_due(state, DAY, due))


class HeartbeatLostOnceTests(unittest.TestCase):
    def test_heartbeat_nonzero_once_per_day(self):
        state = post.empty_state()
        state["go_live_at"] = "2026-12-14T00:00:00-06:00"
        now = datetime(2026, 12, 14, 23, 5, tzinfo=post.CHICAGO)
        self.assertIsNotNone(post.heartbeat_check(state, DAY, now))
        self.assertIsNone(post.heartbeat_check(
            state, DAY, now + timedelta(minutes=15)))

    def test_audit_yesterday_go_live_and_incomplete(self):
        state = post.ensure_state(post.empty_state(), today=DAY)
        state["go_live_date"] = "2026-12-14"
        now = datetime(2026, 12, 14, 0, 30, tzinfo=post.CHICAGO)
        # Yesterday before go-live: no audit.
        self.assertEqual(reconcile.audit_yesterday(state, DAY, now),
                         [])
        # Go-live yesterday, one incomplete slot: all 5 lost,
        # newly only once.
        state["go_live_date"] = "2026-12-13"
        delivery(state, slot=3, day=date(2026, 12, 13),
                 status="partial")
        self.assertEqual(
            reconcile.audit_yesterday(state, DAY, now),
            [1, 2, 3, 4, 5])
        self.assertEqual(reconcile.audit_yesterday(state, DAY, now),
                         [])

    def test_heartbeat_yesterday_before_dead_hour(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            state = post.ensure_state(post.empty_state(), today=DAY)
            state["go_live_date"] = "2026-12-13"
            post.save_json(path, state)
            now = datetime(2026, 12, 14, 0, 30,
                           tzinfo=post.CHICAGO)
            result = reconcile.reconcile(
                DAY, now, state_path=path, runner=lambda *a: 0)
            self.assertIsNotNone(result["heartbeat_yesterday"])
            self.assertEqual(result["lost_yesterday"],
                             [1, 2, 3, 4, 5])
            again = reconcile.reconcile(
                DAY, now + timedelta(minutes=15), state_path=path,
                runner=lambda *a: 0)
            self.assertIsNone(again["heartbeat_yesterday"])
            self.assertEqual(again["lost_yesterday"], [])


class CommitStateTests(unittest.TestCase):
    def fake_runner(self, script):
        calls = []

        def runner(args, check=False, capture_output=True,
                   text=True):
            calls.append(args)
            key = " ".join(args[1:3])
            rc, out = script.get(key, (0, ""))
            if isinstance(rc, list):
                rc, out = rc.pop(0), out
            return subprocess.CompletedProcess(args, rc, out, "")
        return runner, calls

    def test_push_reject_rebase_retry(self):
        runner, calls = self.fake_runner({
            "diff --cached": (1, ""), "push ": ([1, 0], "")})
        # push key is just ["git","push"]
        def run(args, check=False, capture_output=True, text=True):
            return runner(args, check, capture_output, text)
        script_calls = []

        def scripted(args, check=False, capture_output=True,
                     text=True):
            script_calls.append(args)
            if args[:2] == ["git", "diff"]:
                return subprocess.CompletedProcess(args, 1, "", "")
            if args == ["git", "push"]:
                rc = 1 if script_calls.count(["git", "push"]) == 1 \
                    else 0
                return subprocess.CompletedProcess(args, rc, "", "")
            return subprocess.CompletedProcess(args, 0, "", "")

        ok = post.commit_state(
            "state.json", {"AUTO_POSTER_COMMIT_STATE": "1"},
            runner=scripted)
        self.assertTrue(ok)
        self.assertIn(["git", "pull", "--rebase"], script_calls)

    def test_unpushed_commit_fails(self):
        def scripted(args, check=False, capture_output=True,
                     text=True):
            if args[:2] == ["git", "diff"]:
                return subprocess.CompletedProcess(args, 1, "", "")
            if args == ["git", "push"]:
                return subprocess.CompletedProcess(args, 1, "", "")
            return subprocess.CompletedProcess(args, 0, "", "")

        self.assertFalse(post.commit_state(
            "state.json", {"AUTO_POSTER_COMMIT_STATE": "1"},
            runner=scripted))

    def test_clean_tree_ahead_pushes(self):
        calls = []

        def scripted(args, check=False, capture_output=True,
                     text=True):
            calls.append(args)
            if args[:2] == ["git", "rev-list"]:
                return subprocess.CompletedProcess(args, 0, "2\n", "")
            return subprocess.CompletedProcess(args, 0, "", "")

        self.assertTrue(post.commit_state(
            "state.json", {"AUTO_POSTER_COMMIT_STATE": "1"},
            runner=scripted))
        self.assertIn(["git", "push"], calls)


class CaptionAuditTests(unittest.TestCase):
    def audit(self, text):
        return post.audit_caption_links(
            text, kind="music", book_id=None,
            video_id="rK8tSIPAxrQ", utm_content="rK8tSIPAxrQ")

    def base(self):
        return post.compose_music_message(
            "Way Up High", "rK8tSIPAxrQ", "en")

    def test_price_buy_hashtag_cover_count_blocked(self):
        for bad in ("Only $9.99 today", "Buy now please",
                    "#music", "a cover song",
                    "18 calm, honest ebooks"):
            problems = self.audit(self.base().replace(
                "Way Up High", f"Way Up High {bad}"))
            self.assertTrue(problems, bad)

    def test_lesson_amounts_allowed(self):
        for good in ("$1,577.50 in 30 years",
                     "$450.5 million lesson"):
            text = self.base().replace(
                "Way Up High", f"Way Up High {good}")
            self.assertEqual(self.audit(text), [], good)

    def test_reel_title_suffix_cut(self):
        text = post.compose_book_reel_message(
            "Stop playing it cool | The Woman He Cannot Possess",
            "LNNdiF_5VGo", "the-woman-he-cannot-possess")
        self.assertEqual(text.count(
            "The Woman He Cannot Possess"), 1)
        self.assertIn("Stop playing it cool\n", text)

    def test_k054_dedupe_and_toolkit_and_proverb(self):
        item = {"id": "k054", "book_title":
                "Think Like a Stoic, Live Like One",
                "text": "Some things are in your control. Most "
                        "are not. Some things are in your "
                        "control. Most are not. That one "
                        "distinction still works."}
        text = post.compose_book_message(item)
        self.assertEqual(text.count(
            "Some things are in your control."), 1)
        story = {"id": "k016", "book_title":
                 "Burned Out and Still Standing",
                 "text": "x", "story":
                 "She still looked fine. This book is the guide "
                 "for the ones who still look fine — with a "
                 "toolkit, not just sympathy. Rest has an order."}
        text = post.compose_book_message(story, slot=4)
        self.assertNotIn("toolkit", text)
        prov = {"id": "k006", "book_title": "Quietly Rich",
                "text": "Knowing enough is being rich.\n\n"
                        "Vietnamese proverb: “Biết đủ là giàu”"}
        text = post.compose_book_message(prov)
        self.assertIn("“Biết đủ là giàu”.", text)

    def test_thick_poster_priority(self):
        thin = {"id": "k1", "book_title": "Quietly Rich",
                "text": "Short."}
        thick = {"id": "k2", "book_title": "Borrowed Death",
                 "text": " ".join(
                     f"Lesson sentence number {i} with enough "
                     f"words to be a fuller body."
                     for i in range(6))}
        state = post.ensure_state(post.empty_state(), today=DAY)
        picked = post.select_book_candidates(
            [thin, thick], state, 2, DAY)
        self.assertEqual(picked[0]["id"], "k2")


class TitleConfirmationTests(unittest.TestCase):
    def test_clearing_requires_confirmed_at(self):
        bank = video_post.load_video_bank(
            os.path.join(ROOT, "video_bank.json"))
        held = [s for s in bank["songs"]
                if s.get("title_confirmation_required")]
        self.assertEqual(len(held), 7)
        mutated = copy.deepcopy(bank)
        for song in mutated["songs"]:
            if song.get("title_confirmation_required"):
                song["title_unconfirmed"] = False
                break
        problems = video_post.validate_bank(
            mutated, today=date(2026, 12, 13))
        self.assertTrue(any("title_confirmation_required" in p
                            for p in problems))
        for song in mutated["songs"]:
            if song.get("title_confirmation_required"):
                song["title_confirmed_at"] = "2026-12-13"
                break
        problems = video_post.validate_bank(
            mutated, today=date(2026, 12, 13))
        self.assertFalse(any("title_confirmation_required" in p
                             for p in problems))


class ThumbnailTests(unittest.TestCase):
    def test_oembed_thumbnail_downloaded_not_none_local(self):
        payload = {"author_url":
                   "https://www.youtube.com/@leinguyenpei",
                   "title": "Way Up High",
                   "thumbnail_url":
                   "https://i.ytimg.com/vi/rK8tSIPAxrQ/hq.jpg"}
        state = post.empty_state()
        entry, _ = video_post.pick_verified_detailed(
            [{"id": "rK8tSIPAxrQ", "title": "Way Up High"}],
            state, datetime(2026, 12, 14, 12, 7,
                            tzinfo=post.CHICAGO),
            fetcher=lambda vid: (200, payload),
            book_checker=lambda book_id: "alive")
        self.assertEqual(entry["thumbnail_url"],
                         payload["thumbnail_url"])
        with tempfile.TemporaryDirectory() as tmp:
            path = post.download_thumbnail(
                "rK8tSIPAxrQ", entry["thumbnail_url"], root=tmp,
                fetcher=lambda url: b"\xff\xd8\xff" + b"x" * 50)
            self.assertTrue(path and os.path.exists(path))
        self.assertIsNone(post.download_thumbnail(
            "rK8tSIPAxrQ", "https://evil.example/x.jpg",
            fetcher=lambda url: b"\xff\xd8\xff"))

    def test_poster_asset_manifest(self):
        # Local build lacks repo-owned poster.py/requirements:
        # at the target that is a problem (round 8).
        report = post.validate_poster_assets()
        self.assertTrue(any("poster.py" in x
                            for x in report["problems"]))
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(ROOT, "poster_assets.json"),
                        os.path.join(tmp, "poster_assets.json"))
            open(os.path.join(tmp, "poster.py"), "w").write("# repo\n")
            open(os.path.join(tmp, "requirements.txt"), "w").write("")
            self.assertEqual(
                post.validate_poster_assets(root=tmp)["problems"], [])
        manifest = json.load(open(os.path.join(
            ROOT, "poster_assets.json")))
        self.assertEqual(len(manifest["covers"]), 16)


class WeeklyUtmTests(unittest.TestCase):
    def state(self):
        rows = []
        for slot, item, book in ((2, "k006", "quietly-rich"),
                                 (3, "vid12345678", None)):
            rows.append({
                "date": "2026-12-14", "slot": slot,
                "kind": "book" if slot == 2 else "music",
                "item_id": item, "book_id": book,
                "status": "complete", "delay_minutes": 5,
                "destinations": {
                    name: {"status": "sent",
                           "at": "2026-12-14T10:00:00-06:00"}
                    for name in ("telegram", "discord")}})
        return {"deliveries": rows}

    def test_csv_and_sessions_by_slot_book_fatigue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "utm.csv")
            with open(path, "w") as fh:
                fh.write("utm_content,sessions\nk006,25\n"
                         "vid12345678,15\nunknown1,3\n")
            utm = weekly_report.load_utm_csv(path)
        self.assertEqual(utm["k006"], 25)
        out = weekly_report.report(
            self.state(), DAY, days=1, utm_by_content=utm,
            utm_source="Cloudflare Web Analytics",
            utm_export_owner="Strider",
            platform_audience={
                "telegram": {"followers_start": 1000,
                             "followers_end": 990,
                             "views_per_post_start": 100,
                             "views_per_post_end": 50},
                "discord": {"followers_start": 200,
                            "followers_end": 210,
                            "views_per_post_start": 80,
                            "views_per_post_end": 82}})
        self.assertIn("UTM sessions/bài theo slot", out)
        self.assertIn("quietly-rich", out)
        self.assertIn("25.00", out)
        self.assertIn("unknown1=3", out)
        self.assertIn("có dấu hiệu mệt", out)


class WorkflowContractTests(unittest.TestCase):
    def test_round6_workflow(self):
        with open(os.path.join(
                ROOT, ".github/workflows/post-daily.yml"),
                encoding="utf-8") as fh:
            yml = fh.read()
        for needle in ("cache: pip", "--check-due",
                       "steps.due.outputs.due",
                       "still unpushed", "@{upstream}..HEAD"):
            self.assertIn(needle, yml)


if __name__ == "__main__":
    unittest.main()


class ExistingMainGapTests(unittest.TestCase):
    def test_video_main_existing_partial_gap_defers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            state = post.ensure_state(post.empty_state(), today=DAY)
            state["go_live_date"] = DAY.isoformat()
            d2 = delivery(state, slot=2, status="complete",
                          item="k1")
            for name in post.DESTINATIONS:
                d2["destinations"][name].update(
                    status="sent", attempts=1,
                    at="2026-12-14T12:00:00-06:00")
            d3 = delivery(state, slot=3, status="partial",
                          kind="music", item="rK8tSIPAxrQ")
            d3["lang"] = "en"
            post.save_json(path, state)
            fake = senders()
            now = datetime(2026, 12, 14, 12, 10,
                           tzinfo=post.CHICAGO)
            code = video_post.main(
                ["--kind", "music", "--lang", "en", "--slot", "3",
                 "--state", path, "--no-retry-partials"],
                senders=fake, environ=ENV, now=now,
                sleeper=lambda s: None,
                credential_checker=lambda c: None,
                oembed_fetcher=lambda vid: (404, None),
                rss_fetcher=lambda: "<feed/>")
            self.assertEqual(code, 0)
            saved = json.load(open(path))["deliveries"][1]
            self.assertEqual(saved["status"], "deferred")
            self.assertEqual(saved["defer_reason"],
                             "anti_bunch_budget")
            self.assertEqual(fake["telegram"].calls, [])
