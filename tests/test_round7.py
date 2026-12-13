#!/usr/bin/env python3
"""Round-7 contract tests: caption audit edges, save-state
cases, poster-assets gate, alert annotations, evidence
realpath, distinct-slot heartbeat, go-live activation,
multi-day audit, total job budget, 23:00 boundary, VI cutoff,
cron/ICT anchoring, now recomputation. Fakes only."""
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

import post  # noqa: E402
import reconcile  # noqa: E402
import video_post  # noqa: E402

DAY = date(2026, 12, 14)  # Monday, CST


def at(day, h, m=0, s=0):
    return datetime(day.year, day.month, day.day, h, m, s,
                    tzinfo=post.CHICAGO)


def live_state(day=DAY, hour=0, minute=0):
    state = post.empty_state()
    state["go_live_at"] = at(day, hour, minute).isoformat()
    state["go_live_date"] = day.isoformat()
    return state


def complete_delivery(state, day, slot, item="k1"):
    d = post.create_delivery(
        state, day=day, slot=slot, kind="book", item_id=item,
        text="x", now=at(day, 12))
    d["status"] = "complete"
    for name in post.DESTINATIONS:
        d["destinations"][name].update(
            status="sent", attempts=1,
            at=at(day, 12).isoformat())
    return d


class CaptionRound7Tests(unittest.TestCase):
    def audit(self, text):
        return post.audit_caption_links(
            text, kind="music", book_id=None,
            video_id="rK8tSIPAxrQ", utm_content="rK8tSIPAxrQ")

    def base(self):
        return post.compose_music_message(
            "Way Up High", "rK8tSIPAxrQ", "en")

    def test_vi_verb_bam_nghe_short(self):
        # Round 9 replaced near-identical verb lines with
        # genuinely different quiet openings.
        variants = [post.verb_line("vi", date(2026, 12, d))
                    for d in range(13, 18)]
        self.assertEqual(len(set(variants)), 5)
        self.assertFalse(any("nghe trọn bài" in v
                             for v in variants))

    def test_eighteen_buy_now_covers_blocked(self):
        for bad in ("eighteen ebooks", "Eighteen calm ebooks",
                    "buy-now", "Buy-Now please",
                    "album covers", "Covers"):
            problems = self.audit(self.base().replace(
                "Way Up High", f"Way Up High {bad}"))
            self.assertTrue(problems, bad)

    def test_count_regex_does_not_bridge_footer(self):
        # Body/title ends in a number; the footer's "Books:"
        # line must not complete a fake fixed-count phrase.
        text = self.base().replace("Way Up High", "Lesson 18")
        self.assertIn("\nBooks:", text)
        self.assertEqual(self.audit(text), [])
        # Same line count still blocks.
        bad = self.base().replace("Way Up High",
                                  "18 honest ebooks")
        self.assertTrue(self.audit(bad))

    def test_lesson_amount_spared(self):
        for good in ("$450.5 million", "$450.50 million",
                     "$1,577.50 in 30 years"):
            text = self.base().replace(
                "Way Up High", f"Way Up High {good}")
            self.assertEqual(self.audit(text), [], good)


class WorkflowRound7Tests(unittest.TestCase):
    def workflow(self):
        with open(os.path.join(
                ROOT, ".github/workflows/post-daily.yml"),
                encoding="utf-8") as fh:
            return fh.read()

    def test_cron_and_deadline_first(self):
        yml = self.workflow()
        self.assertIn('- cron: "7,22,37,52 * * * *"', yml)
        self.assertNotIn('"*/15 * * * *"', yml)
        self.assertLess(yml.index("Stamp job deadline"),
                        yml.index("Check out"))
        self.assertIn("AUTO_POSTER_JOB_DEADLINE_EPOCH", yml)
        self.assertIn("python post.py --validate-poster-assets",
                      yml)
        self.assertIn("::warning", yml)
        self.assertIn("::error", yml)

    def test_save_state_three_cases(self):
        yml = self.workflow()
        condition = next(
            line.strip() for line in yml.splitlines()
            if line.strip().startswith("if: always()"))
        # Case 1: real schedule with due work commits.
        self.assertIn(
            "github.event_name == 'schedule' && "
            "steps.due.outputs.due == 'true'", condition)
        # Case 2: real manual dispatch from main commits.
        self.assertIn(
            "github.event_name == 'workflow_dispatch' && "
            "inputs.dry_run != true && "
            "github.ref == 'refs/heads/main'", condition)
        # Case 3: dry-run / idle / non-main are excluded by
        # construction (no bare always() save step).
        self.assertNotEqual(condition, "if: always()")
        self.assertIn("dry-run, idle schedule, or non-main",
                      yml)

    def test_poster_assets_cli(self):
        out = subprocess.run(
            [sys.executable, "post.py",
             "--validate-poster-assets"],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        # Local build is not the target: poster.py/requirements
        # missing = problems, exit 1 (round 8).
        self.assertEqual(out.returncode, 1,
                         out.stdout + out.stderr)
        self.assertIn("poster assets:", out.stdout)
        self.assertIn("poster.py", out.stdout + out.stderr)


class AlertAndEvidenceTests(unittest.TestCase):
    def test_record_alert_annotation(self):
        state = live_state()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            post.record_alert(state, at(DAY, 23), "heartbeat",
                              "heartbeat x: 0/5\nnext")
        self.assertIn("::error title=auto-poster heartbeat::",
                      err.getvalue())
        self.assertIn("%0A", err.getvalue())
        self.assertEqual(
            post.github_annotation("warning", "t", "a%b"),
            "::warning title=t::a%25b")

    def test_evidence_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "build")
            os.makedirs(os.path.join(root, "evidence"))
            outside = os.path.join(tmp, "outside.txt")
            with open(outside, "w") as fh:
                fh.write("secret evidence")
            inside = os.path.join(root, "evidence", "real.txt")
            with open(inside, "w") as fh:
                fh.write("real evidence")
            os.symlink(outside,
                       os.path.join(root, "evidence", "link.txt"))
            old = video_post.ROOT
            video_post.ROOT = root
            try:
                self.assertIsNone(video_post._evidence_path(
                    "evidence/link.txt"))
                self.assertIsNotNone(video_post._evidence_path(
                    "evidence/real.txt"))
            finally:
                video_post.ROOT = old


class HeartbeatDistinctTests(unittest.TestCase):
    def test_duplicate_slot_counts_once(self):
        state = live_state()
        complete_delivery(state, DAY, 2, "k1")
        complete_delivery(state, DAY, 2, "k2")  # duplicate slot
        detail = post.heartbeat_check(state, DAY, at(DAY, 23))
        self.assertIn("1/5 distinct eligible slots", detail)

    def test_activation_day_expected_slots_only(self):
        state = live_state(hour=13)  # slots 4,5 eligible
        complete_delivery(state, DAY, 4)
        complete_delivery(state, DAY, 5)
        self.assertIsNone(
            post.heartbeat_check(state, DAY, at(DAY, 23)))
        state2 = live_state(hour=13)
        detail = post.heartbeat_check(state2, DAY, at(DAY, 23))
        self.assertIn("0/2 distinct eligible slots", detail)


class GoLiveTests(unittest.TestCase):
    def test_midday_deploy_only_future_slots(self):
        state = live_state(hour=13)
        self.assertEqual(post.eligible_slots(state, DAY), [4, 5])
        self.assertEqual(post.due_slots(state, DAY, at(DAY, 13)),
                         [])
        self.assertEqual(post.due_slots(state, DAY, at(DAY, 15)),
                         [4])

    def test_after_23_deploy_next_full_day(self):
        state = live_state(hour=23, minute=30)
        self.assertEqual(post.eligible_slots(state, DAY), [])
        tomorrow = DAY + timedelta(days=1)
        self.assertEqual(post.eligible_slots(state, tomorrow),
                         [1, 2, 3, 4, 5])
        self.assertIsNone(
            post.heartbeat_check(state, DAY, at(DAY, 23, 45)))
        self.assertTrue(reconcile.check_due(
            state, tomorrow, at(tomorrow, 6, 37)))

    def test_reconcile_midday_activation_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            calls = []
            result = reconcile.reconcile(
                DAY, at(DAY, 13), state_path=path,
                runner=lambda s, k, l: (calls.append(s), 0)[1])
            self.assertEqual(calls, [])  # morning not owed
            saved = json.load(open(path))
            self.assertTrue(saved["go_live_at"].startswith(
                "2026-12-14T13:00"))
            self.assertEqual(result["lost_slots"], [])

    def test_reconcile_after_23_activation_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            result = reconcile.reconcile(
                DAY, at(DAY, 23, 30), state_path=path,
                runner=lambda *a: 0)
            saved = json.load(open(path))
            self.assertTrue(saved["go_live_at"].startswith(
                "2026-12-14T23:30"))
            self.assertIsNone(result["heartbeat"])
            self.assertEqual(result["lost_slots"], [])

    def test_check_due_before_activation(self):
        # Round 8: first schedule run activates whenever it
        # lands (late cron / after 23:00), not only on a slot
        # instant.
        state = post.empty_state()
        self.assertTrue(reconcile.check_due(
            state, DAY, at(DAY, 10)))
        self.assertTrue(reconcile.check_due(
            state, DAY, at(DAY, 23, 30)))


class MultiDayAuditTests(unittest.TestCase):
    def test_audit_all_days_once(self):
        state = live_state(day=date(2026, 12, 10))
        audit = reconcile.audit_past_days(
            state, DAY, at(DAY, 7))
        self.assertEqual(len(audit["lost"]), 20)  # 4 days x 5
        self.assertEqual(audit["heartbeat_days"],
                         ["2026-12-10", "2026-12-11",
                          "2026-12-12", "2026-12-13"])
        self.assertEqual(state["last_audit_date"], "2026-12-13")
        again = reconcile.audit_past_days(state, DAY, at(DAY, 8))
        self.assertEqual(again["lost"], [])
        self.assertEqual(again["heartbeat_days"], [])

    def test_audit_from_last_audit(self):
        state = live_state(day=date(2026, 12, 10))
        state["last_audit_date"] = "2026-12-11"
        complete_delivery(state, date(2026, 12, 12), 1)
        audit = reconcile.audit_past_days(
            state, DAY, at(DAY, 7))
        self.assertEqual(len(audit["lost"]), 9)  # 4 + 5
        self.assertTrue(all(
            key >= "2026-12-12" for key in audit["lost"]))


class BudgetAndNowTests(unittest.TestCase):
    def test_budget_subtracts_sleep_network_commit(self):
        elapsed = [0.0]
        budget = post.JobBudget(100, clock=lambda: elapsed[0])
        # Sleep consumes.
        state = live_state()
        d = complete_delivery(state, DAY, 2)
        elapsed[0] += 30
        self.assertEqual(budget.remaining(), 70)
        # Network (sender) consumes.
        def sender(text, image, parts=None, on_progress=None):
            elapsed[0] += 25
            return True, ""
        delivery = post.create_delivery(
            state, day=DAY, slot=3, kind="music", item_id="v1",
            text="x", now=at(DAY, 12))
        post.attempt_delivery(
            state, delivery,
            {"telegram": sender, "discord": sender}, None,
            at(DAY, 12), budget=budget)
        self.assertEqual(budget.remaining(), 20)
        # Commit consumes.
        def runner(args, check=False, capture_output=True,
                   text=True):
            elapsed[0] += 5
            rc = 1 if args[:2] == ["git", "diff"] else 0
            return subprocess.CompletedProcess(args, rc, "", "")
        self.assertTrue(post.commit_state(
            "state.json", {"AUTO_POSTER_COMMIT_STATE": "1"},
            runner=runner, budget=budget))
        self.assertLess(budget.remaining(), 20)

    def test_expired_budget_defers_existing(self):
        state = live_state()
        d = post.create_delivery(
            state, day=DAY, slot=2, kind="book", item_id="k1",
            text="x", now=at(DAY, 9, 37))
        calls = []
        def sender(text, image, parts=None, on_progress=None):
            calls.append(1)
            return True, ""
        outcome = post.attempt_existing_delivery(
            state, d, {"telegram": sender, "discord": sender},
            None, at(DAY, 10),
            budget=post.JobBudget(0))
        self.assertEqual(outcome, "deferred")
        self.assertEqual(calls, [])

    def test_now_recomputed_before_each_send(self):
        state = live_state()
        delivery = post.create_delivery(
            state, day=DAY, slot=3, kind="music", item_id="v1",
            text="x", now=at(DAY, 12))
        moments = [at(DAY, 12, 0), at(DAY, 12, 2),
                   at(DAY, 12, 5), at(DAY, 12, 9)]
        seen = []
        def provider():
            return moments[min(len(seen), len(moments) - 1)]
        def sender(text, image, parts=None, on_progress=None):
            seen.append(1)
            return True, ""
        post.attempt_delivery(
            state, delivery,
            {"telegram": sender, "discord": sender}, None,
            at(DAY, 12), now_provider=provider)
        self.assertTrue(delivery["destinations"]["telegram"]
                        ["at"].endswith("12:00:00-06:00"))
        self.assertTrue(delivery["destinations"]["discord"]
                        ["at"].endswith("12:02:00-06:00"))


class BoundaryAndCutoffTests(unittest.TestCase):
    def test_2300_boundary(self):
        state = live_state()
        self.assertEqual(
            post.due_slots(state, DAY, at(DAY, 22, 59, 59)),
            [2, 3, 4, 5])  # slot1 past VI cutoff
        self.assertEqual(
            post.due_slots(state, DAY, at(DAY, 23, 0, 0)), [])
        self.assertEqual(
            post.due_slots(state, DAY, at(DAY, 23, 0, 1)), [])
        self.assertIsNone(post.heartbeat_check(
            live_state(), DAY, at(DAY, 22, 59, 59)))
        self.assertIsNotNone(post.heartbeat_check(
            live_state(), DAY, at(DAY, 23, 0, 0)))

    def test_existing_send_boundary(self):
        for moment, expected in ((at(DAY, 22, 59, 59), "complete"),
                                 (at(DAY, 23, 0, 0), "abandoned"),
                                 (at(DAY, 23, 0, 1), "abandoned")):
            state = live_state()
            d = post.create_delivery(
                state, day=DAY, slot=5, kind="book", item_id="k1",
                text="x", now=at(DAY, 17, 7))
            outcome = post.attempt_existing_delivery(
                state, d,
                {"telegram": lambda *a, **k: (True, ""),
                 "discord": lambda *a, **k: (True, "")},
                None, moment, sleeper=lambda s: None)
            self.assertEqual(outcome, expected, moment)

    def test_vi_cutoff_lost_once_no_revive(self):
        state = live_state()
        self.assertEqual(post.due_slots(state, DAY, at(DAY, 11)),
                         [1, 2])
        self.assertNotIn(1, post.due_slots(
            state, DAY, at(DAY, 11, 0, 1)))
        self.assertTrue(post.enforce_vi_cutoff(
            state, DAY, at(DAY, 11, 7)))
        self.assertFalse(post.enforce_vi_cutoff(
            state, DAY, at(DAY, 12)))
        self.assertEqual(len(state["lost_slots"]), 1)
        self.assertTrue(any(a["kind"] == "lost_slot"
                            for a in state["alerts"]))
        self.assertNotIn(1, post.due_slots(
            state, DAY, at(DAY, 12)))

    def test_vi_cutoff_abandons_partial(self):
        state = live_state()
        d = post.create_delivery(
            state, day=DAY, slot=1, kind="music", item_id="v1",
            text="x", now=at(DAY, 6, 37), lang="vi")
        d["destinations"]["telegram"].update(
            status="sent", attempts=1, at=at(DAY, 6, 40).isoformat())
        self.assertTrue(post.enforce_vi_cutoff(
            state, DAY, at(DAY, 11, 7)))
        self.assertEqual(d["status"], "abandoned")

    def test_chicago_anchor_ict_cst_cdt(self):
        winter = post.slot_scheduled_instant(date(2026, 1, 15), 1)
        summer = post.slot_scheduled_instant(date(2026, 7, 15), 1)
        self.assertEqual(
            winter.astimezone(post.ICT).strftime("%H:%M"), "19:37")
        self.assertEqual(
            summer.astimezone(post.ICT).strftime("%H:%M"), "18:37")
        # 11:00 CST fixed = 11:00 winter clock, 12:00 CDT clock.
        self.assertEqual(post.vi_cutoff(date(2026, 1, 15)).hour, 11)
        self.assertEqual(post.vi_cutoff(date(2026, 7, 15)).hour, 12)


if __name__ == "__main__":
    unittest.main()
