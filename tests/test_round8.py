"""Round 8: covers audit narrow, hook=title, Calgary decision,
catalogue prices, C O V E R/zero-width, sanitize token, state
non-object, cover slug allowlist+host, poster target problems,
first-schedule activation, per-destination guards, deferred
resume>=23 abandon, budget HTTP/git, check_due dead-hour,
weekly UTM provenance + per-platform audience."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post  # noqa: E402
import reconcile  # noqa: E402
import video_post  # noqa: E402
import weekly_report  # noqa: E402
from test_combine import ENV, book_items  # noqa: E402

DAY = date(2026, 12, 14)  # Monday


def at(day=DAY, hour=10, minute=0, second=0):
    return datetime(day.year, day.month, day.day, hour, minute,
                    second, tzinfo=post.CHICAGO)


def live_state(hour=0):
    state = post.empty_state()
    activation = at(DAY, hour)
    state["go_live_at"] = activation.isoformat()
    state["go_live_date"] = DAY.isoformat()
    return state


def audit_music(text):
    return post.audit_caption_links(
        text, kind="music", book_id=None,
        video_id="rK8tSIPAxrQ", utm_content="rK8tSIPAxrQ")


class CoversPriceLabelTests(unittest.TestCase):
    def base(self):
        return post.compose_music_message(
            "Way Up High", "rK8tSIPAxrQ", "en")

    def test_k175_covers_verb_allowed(self):
        item = {"id": "k175", "book_title": "The Geyser Effect",
                "text": "One cloth covers the mirror. One people "
                        "must care for one another."}
        text = post.compose_book_message(item)
        self.assertIn("covers the mirror", text)

    def test_cover_label_forms_blocked(self):
        for bad in ("album cover", "album covers", "cover song",
                    "C O V E R", "C.O.V.E.R", "c-o-v-e-r",
                    "ORIGINAL / COVER", "c\u200bover song",
                    "Cover"):
            problems = audit_music(self.base().replace(
                "Way Up High", f"Way Up High {bad}"))
            self.assertTrue(problems, bad)

    def test_catalogue_prices_blocked_lesson_spared(self):
        for bad in ("Only $9", "$9.99", "9.99 USD", "USD 9.99",
                    "9 dollars", "nine dollars", "$\u200b9.99"):
            problems = audit_music(self.base().replace(
                "Way Up High", f"Way Up High {bad}"))
            self.assertTrue(problems, bad)
            self.assertTrue(post._has_catalogue_price(bad), bad)
        for good in ("Save $9 a week and watch it grow",
                     "$1,577.50 in 30 years", "$450.5 million",
                     "Invest 9 dollars a month, compound interest"):
            self.assertFalse(post._has_catalogue_price(good), good)

    def test_validator_title_hook_price_cover(self):
        bank = json.load(open(os.path.join(ROOT, "video_bank.json")))
        for mutate in (
                lambda b: b["songs"][0].update(title="Song $9"),
                lambda b: b["songs"][0].update(
                    title="Song 9.99 USD"),
                lambda b: b["songs"][0].update(
                    title="Song C O V E R"),
                lambda b: b["songs"][0].update(
                    hook="nine dollars tonight"),
                lambda b: b["songs"][0].update(
                    hook="c\u200bover tonight")):
            import copy
            mutated = copy.deepcopy(bank)
            mutate(mutated)
            self.assertTrue(video_post.validate_bank(mutated),
                            mutate)


class HookCalgaryTests(unittest.TestCase):
    def test_hook_repeating_title_dropped(self):
        text = post.compose_music_message(
            "Ocean on Hold", "rK8tSIPAxrQ", "en",
            hook="Ocean on hold")
        self.assertNotIn("“Ocean on hold”", text)
        text = post.compose_music_message(
            "Ocean on Hold", "rK8tSIPAxrQ", "en",
            hook="A different lyric line")
        self.assertIn("“A different lyric line”", text)

    def test_calgary_decision_in_bank_and_validator(self):
        bank = json.load(open(os.path.join(ROOT, "video_bank.json")))
        calgary = [s for s in bank["songs"]
                   if "Calgary" in s["title"]][0]
        self.assertIn("bare_caption", calgary["hook_decision"])
        self.assertEqual(video_post.validate_bank(bank), [])
        calgary["hook_decision"] = None
        self.assertTrue(any("hook_decision" in p for p in
                            video_post.validate_bank(bank)))


class SanitizeStateTests(unittest.TestCase):
    def test_bot_token_forms_sanitized(self):
        secret = "123456789:AAEsecret-token-value-here"
        for raw in (f"bot{secret} failed",
                    f"token={secret}",
                    f"Authorization: Bearer {secret}",
                    f"api_key: {secret}"):
            cleaned = post.sanitize_error(raw)
            self.assertNotIn("AAEsecret", cleaned, raw)
            self.assertNotIn("123456789", cleaned, raw)

    def test_state_non_object_clean_annotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            for payload in ("[]", '"x"', '{"deliveries": {}}',
                            "not json"):
                with open(path, "w") as fh:
                    fh.write(payload)
                with self.assertRaises(post.StateError):
                    post.load_state(path)
            with open(path, "w") as fh:
                fh.write("[]")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = reconcile.main(
                    ["--check-due", "--state", path,
                     "--now", at().isoformat()])
            self.assertEqual(code, 2)
            self.assertIn("::error title=auto-poster state::",
                          err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())


class CoverPosterTargetTests(unittest.TestCase):
    def test_cover_slug_allowlist_and_final_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Unknown slug from link: never fetched.
            self.assertIsNone(post.cover_for(
                {"book_title": "Nope",
                 "link": "https://www.kalannestudio.com/books/"
                         "../../etc"},
                fetcher=lambda url, timeout=15: (
                    200, url, "image/webp",
                    b"RIFF\x00\x00\x00\x00WEBP"), root=tmp))
            item = {"book_title": "Quietly Rich"}
            # Redirect off-host rejected.
            self.assertIsNone(post.cover_for(
                item, fetcher=lambda url, timeout=15: (
                    200, "https://evil.example/covers/"
                    "quietly-rich.webp", "image/webp",
                    b"RIFF\x00\x00\x00\x00WEBP"), root=tmp))
            # Exact final host/path accepted.
            path = post.cover_for(
                item, fetcher=lambda url, timeout=15: (
                    200, url, "image/webp",
                    b"RIFF\x00\x00\x00\x00WEBP"), root=tmp)
            self.assertTrue(path and os.path.exists(path))

    def test_poster_required_missing_is_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            shutil.copy(os.path.join(ROOT, "poster_assets.json"),
                        os.path.join(tmp, "poster_assets.json"))
            report = post.validate_poster_assets(root=tmp)
            self.assertTrue(any("poster.py" in p
                                for p in report["problems"]))
            self.assertTrue(any("requirements.txt" in p
                                for p in report["problems"]))


class ActivationTests(unittest.TestCase):
    def test_first_schedule_late_cron_activates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            calls = []
            # Cron lands 10:07 (slot 2 at 09:37 already past):
            # activation at real run time, slot 2 not owed.
            result = reconcile.reconcile(
                DAY, at(DAY, 10, 7), state_path=path,
                runner=lambda s, k, l: (calls.append(s), 0)[1])
            saved = json.load(open(path))
            self.assertTrue(saved["go_live_at"].startswith(
                "2026-12-14T10:07"))
            self.assertEqual(calls, [])
            self.assertEqual(result["lost_slots"], [])
            state = post.ensure_state(saved, today=DAY)
            self.assertEqual(post.eligible_slots(state, DAY),
                             [3, 4, 5])

    def test_first_schedule_after_23_activates_next_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            self.assertTrue(reconcile.check_due(
                post.empty_state(), DAY, at(DAY, 23, 30)))
            result = reconcile.reconcile(
                DAY, at(DAY, 23, 30), state_path=path,
                runner=lambda *a: 0)
            saved = json.load(open(path))
            self.assertTrue(saved["go_live_at"].startswith(
                "2026-12-14T23:30"))
            self.assertIsNone(result["heartbeat"])
            state = post.ensure_state(saved, today=DAY)
            tomorrow = DAY + timedelta(days=1)
            self.assertEqual(post.eligible_slots(state, tomorrow),
                             [1, 2, 3, 4, 5])


class PerDestinationGuardTests(unittest.TestCase):
    def _delivery(self, state, slot=5, kind="book", lang="en"):
        return post.create_delivery(
            state, day=DAY, slot=slot, kind=kind, item_id="k1",
            text="x", now=at(DAY, 17), lang=lang)

    def test_second_destination_blocked_at_2300(self):
        state = live_state()
        delivery = self._delivery(state)
        moments = iter([at(DAY, 22, 59), at(DAY, 23, 1),
                        at(DAY, 23, 1)])
        sent = []
        def sender(text, image, parts=None, on_progress=None):
            sent.append(1)
            return True, ""
        post.attempt_delivery(
            state, delivery,
            {"telegram": sender, "discord": sender}, None,
            at(DAY, 22, 59),
            now_provider=lambda: next(moments))
        self.assertEqual(len(sent), 1)  # discord never started
        self.assertEqual(delivery["status"], "abandoned")
        self.assertTrue(any(a["kind"] == "deadline_missed"
                            for a in state["alerts"]))

    def test_second_destination_blocked_vi_cutoff(self):
        state = live_state()
        delivery = self._delivery(state, slot=1, kind="music",
                                  lang="vi")
        moments = iter([at(DAY, 10, 59), at(DAY, 11, 1),
                        at(DAY, 11, 1)])
        sent = []
        def sender(text, image, parts=None, on_progress=None):
            sent.append(1)
            return True, ""
        post.attempt_delivery(
            state, delivery,
            {"telegram": sender, "discord": sender}, None,
            at(DAY, 10, 59),
            now_provider=lambda: next(moments))
        self.assertEqual(len(sent), 1)
        self.assertEqual(delivery["status"], "abandoned")

    def test_second_destination_deferred_dead_hour(self):
        state = live_state()
        delivery = self._delivery(state)
        moments = iter([at(DAY, 23, 59) - timedelta(hours=1),
                        at(DAY, 0, 30), at(DAY, 0, 30)])
        # First send 22:59 previous evening is deadline-safe;
        # use same-day 05:59 -> 06:00 boundary instead:
        moments = iter([at(DAY, 5, 59), at(DAY, 6, 0),
                        at(DAY, 6, 0)])
        sent = []
        def sender(text, image, parts=None, on_progress=None):
            sent.append(1)
            return True, ""
        # 05:59 is itself dead hour: nothing starts.
        post.attempt_delivery(
            state, delivery,
            {"telegram": sender, "discord": sender}, None,
            at(DAY, 5, 59), now_provider=lambda: next(moments))
        self.assertEqual(sent, [])
        self.assertEqual(delivery["status"], "deferred")


class DeferredPastDeadlineTests(unittest.TestCase):
    def _deferred(self, state, resume):
        delivery = post.create_delivery(
            state, day=DAY, slot=5, kind="book", item_id="k1",
            text="x", now=at(DAY, 17), resume_at=resume,
            defer_reason="anti_bunch_budget")
        return delivery

    def test_resume_at_2300_abandoned_immediately(self):
        state = live_state()
        delivery = self._deferred(state, at(DAY, 23, 0))
        result = post.retry_partials(
            state, {}, at(DAY, 18), sleeper=lambda s: None)
        self.assertEqual(delivery["status"], "abandoned")
        self.assertIn(delivery["key"], result["abandoned"])
        self.assertTrue(state["alerts"])
        # check_due sees abandon work even before resume.
        state2 = live_state()
        self._deferred(state2, at(DAY, 23, 30))
        self.assertTrue(reconcile.check_due(state2, DAY,
                                            at(DAY, 18)))

    def test_sweep_in_dead_hour(self):
        state = live_state()
        delivery = self._deferred(state, at(DAY, 23, 0))
        swept = reconcile.sweep_deferred_past_deadline(
            state, at(DAY, 2))
        self.assertEqual(swept, [delivery["key"]])
        self.assertEqual(delivery["status"], "abandoned")


class BudgetHttpGitTests(unittest.TestCase):
    def test_http_timeout_from_remaining_budget(self):
        elapsed = [0.0]
        budget = post.JobBudget(100, clock=lambda: elapsed[0])
        elapsed[0] = 80.0  # 20s left, reserve 30 -> no start
        self.assertEqual(budget.timeout_for(60), 0.0)
        elapsed[0] = 50.0
        self.assertEqual(budget.timeout_for(60), 20.0)
        seen = {}
        original = post._http_post
        post._http_post = lambda url, body, ctype, timeout=60: (
            seen.update(timeout=timeout), (True, "", "1"))[1]
        try:
            ok, _err, _mid = post._sender_http(
                budget, "https://example.invalid", b"", "text/plain")
        finally:
            post._http_post = original
        self.assertTrue(ok)
        self.assertEqual(seen["timeout"], 20.0)

    def test_slow_git_gets_remaining_timeout(self):
        elapsed = [0.0]
        budget = post.JobBudget(30, clock=lambda: elapsed[0])
        timeouts = []
        def runner(args, check=False, capture_output=True,
                   text=True, timeout=None):
            timeouts.append(timeout)
            elapsed[0] += 10  # slow git
            if timeout is not None and elapsed[0] > 30:
                raise subprocess.TimeoutExpired(args, timeout)
            rc = 1 if args[:2] == ["git", "diff"] else 0
            return subprocess.CompletedProcess(args, rc, "", "")
        ok = post.commit_state(
            "state.json", {"AUTO_POSTER_COMMIT_STATE": "1"},
            runner=runner, budget=budget)
        self.assertFalse(ok)  # unpushed: save-state step retries
        # Git gets a 90s floor from the reserve between the
        # budget deadline and the workflow timeout, so state
        # recording is never starved by the soft deadline.
        self.assertTrue(all(t is not None and t <= 90
                            for t in timeouts))
        self.assertEqual(timeouts[0], 90.0)


class CheckDueDeadHourTests(unittest.TestCase):
    def test_partial_dead_hour_not_due(self):
        state = live_state()
        post.create_delivery(
            state, day=DAY, slot=5, kind="book", item_id="k1",
            text="x", now=at(DAY, 17))
        # Next morning 02:00: partial exists but dead hour and
        # past its deadline -> abandon work IS due. Same-day
        # 02:00 before slot: partial from... use yesterday
        # delivery judged at 02:00 today is past deadline.
        self.assertTrue(reconcile.check_due(
            state, DAY + timedelta(days=1),
            at(DAY + timedelta(days=1), 2)))
        # Partial scheduled today, checked 02:00 today (before
        # any slot, deadline not passed): not actionable.
        state2 = live_state()
        post.create_delivery(
            state2, day=DAY, slot=5, kind="book", item_id="k1",
            text="x", now=at(DAY, 2))
        self.assertFalse(reconcile.check_due(state2, DAY,
                                             at(DAY, 2)))
        self.assertTrue(reconcile.check_due(state2, DAY,
                                            at(DAY, 10)))


class WeeklyRound8Tests(unittest.TestCase):
    def _state(self):
        rows = [{
            "date": "2026-12-14", "slot": 2, "kind": "book",
            "item_id": "k006", "book_id": "quietly-rich",
            "status": "complete", "delay_minutes": 5,
            "destinations": {
                name: {"status": "sent",
                       "at": "2026-12-14T10:00:00-06:00"}
                for name in ("telegram", "discord")}}]
        return {"deliveries": rows}

    def test_utm_provenance_and_platform_split(self):
        out = weekly_report.report(
            self._state(), DAY, days=1, utm_sessions=40,
            utm_source="Cloudflare Web Analytics",
            utm_export_owner="Strider",
            platform_audience={
                "telegram": {"followers_start": 1000,
                             "followers_end": 990,
                             "views_per_post_start": 100,
                             "views_per_post_end": 50},
                "discord": {"followers_start": 200,
                            "followers_end": 220,
                            "views_per_post_start": 80,
                            "views_per_post_end": 90}})
        self.assertIn("Nguồn UTM: Cloudflare Web Analytics", out)
        self.assertIn("chủ xuất: Strider", out)
        self.assertIn("Telegram followers", out)
        self.assertIn("Discord members", out)
        self.assertIn("mệt ở telegram", out)
        self.assertNotIn("mệt ở telegram, discord", out)

    def test_utm_without_provenance_not_judged(self):
        out = weekly_report.report(
            self._state(), DAY, days=1, utm_sessions=40)
        self.assertIn("thiếu provenance", out)


if __name__ == "__main__":
    unittest.main()
