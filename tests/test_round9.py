"""Round 9: distinct quiet verb openings, Reel fallback expected
0% in weekly report, hook dangling-tail display, actual-day cap
in both mains before creation (manual capped, test exempt),
due deferred sends via manual/existing path with all guards,
drive/retry exclude leaves deferred untouched."""
import json
import os
import sys
import unittest
from datetime import date, datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post  # noqa: E402
import reconcile  # noqa: E402
import video_post  # noqa: E402
import weekly_report  # noqa: E402
from test_combine import CombineTestCase, ENV, fake_senders  # noqa: E402

DAY = date(2026, 12, 14)  # Monday


def at(hour=10, minute=0, day=DAY):
    return datetime(day.year, day.month, day.day, hour, minute,
                    tzinfo=post.CHICAGO)


class VerbHookWeeklyTests(unittest.TestCase):
    def test_verb_openings_genuinely_different_quiet(self):
        for lang in ("en", "vi"):
            variants = [post.verb_line(lang, date(2026, 12, d))
                        for d in range(13, 18)]
            self.assertEqual(len(set(variants)), 5)
            # Different openings, not one template reworded.
            firsts = [v.split()[0].lower() for v in variants]
            self.assertGreaterEqual(len(set(firsts)), 4, variants)
            joined = " ".join(variants).lower()
            for salesy in ("buy", "now!", "don't miss", "limited",
                           "mua", "ngay kẻo", "đừng bỏ lỡ",
                           "nghe trọn bài", "youtube"):
                self.assertNotIn(salesy, joined)

    def test_hook_dangling_tail_display_only(self):
        for hook, shown in (
                ("Đợi tâm bình để nhận biết sâu sâu...",
                 "“Đợi tâm bình để nhận biết sâu sâu”"),
                ("giữa dòng người xuôi ngược…",
                 "“giữa dòng người xuôi ngược”"),
                ("silver on the windowpane,",
                 "“silver on the windowpane”")):
            text = post.compose_music_message(
                "T", "rK8tSIPAxrQ", "vi", hook=hook)
            self.assertIn(shown, text)
            self.assertNotIn("...”", text)
            self.assertNotIn(",”", text)

    def test_weekly_reel_fallback_expected_zero(self):
        text = weekly_report.report(
            {"deliveries": []}, DAY)
        self.assertIn("dự kiến 0%", text)
        self.assertIn("9 Reel enabled", text)
        self.assertIn("tín hiệu lỗi", text)


class ActualCapMainTests(CombineTestCase):
    def capped_state(self):
        state = post.empty_state()
        state["go_live_at"] = at(0, day=date(2026, 12, 13)).isoformat()
        state["go_live_date"] = "2026-12-13"
        for i in range(5):  # sent today, scheduled yesterday
            d = post.create_delivery(
                state, day=date(2026, 12, 13), slot=i + 1,
                kind="book", item_id=f"old{i}", text="x",
                now=at(1 + i, day=date(2026, 12, 13)))
            d["status"] = "complete"
            for dest in d["destinations"].values():
                dest["status"] = "sent"
                dest["at"] = at(1 + i).isoformat()
        self.write_state(state)
        return state

    def test_post_main_manual_capped_test_exempt(self):
        self.capped_state()
        senders = fake_senders()
        code = self.run_book(slot=2, senders=senders, now=at(12))
        self.assertEqual(code, 0)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(len(self.read_state()["deliveries"]), 5)
        senders = fake_senders()
        code = self.run_book(slot=2, senders=senders, now=at(12),
                             extra=("--test-post",))
        self.assertEqual(code, 0)
        self.assertEqual(len(senders["telegram"].calls), 1)
        deliveries = self.read_state()["deliveries"]
        self.assertEqual(len(deliveries), 6)
        self.assertTrue(deliveries[-1]["test"])

    def test_video_main_manual_capped_test_exempt(self):
        self.capped_state()
        senders = fake_senders()
        code = self.run_video(senders=senders, now=at(12))
        self.assertEqual(code, 0)
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(len(self.read_state()["deliveries"]), 5)
        senders = fake_senders()
        code = self.run_video(senders=senders, now=at(12),
                              extra=("--test-post",))
        self.assertEqual(code, 0)
        self.assertEqual(len(senders["telegram"].calls), 1)
        self.assertTrue(self.read_state()["deliveries"][-1]["test"])


class DeferredDueTests(CombineTestCase):
    def deferred(self, resume_hour=9):
        state = post.empty_state()
        state["go_live_at"] = at(0).isoformat()
        state["go_live_date"] = DAY.isoformat()
        d = post.create_delivery(
            state, day=DAY, slot=2, kind="book", item_id="k002",
            text="hello", now=at(8),
            resume_at=at(resume_hour), defer_reason="anti_bunch_budget")
        return state, d

    def test_due_deferred_manual_existing_sends(self):
        state, d = self.deferred()
        senders = fake_senders()
        outcome = post.attempt_existing_delivery(
            state, d, senders, None, at(10),
            sleeper=lambda s: None)
        self.assertEqual(outcome, "complete")
        self.assertEqual(len(senders["telegram"].calls), 1)
        self.assertEqual(d["status"], "complete")

    def test_future_deferred_waits(self):
        state, d = self.deferred(resume_hour=11)
        senders = fake_senders()
        outcome = post.attempt_existing_delivery(
            state, d, senders, None, at(10),
            sleeper=lambda s: None)
        self.assertEqual(outcome, "waiting")
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(d["status"], "deferred")

    def test_retry_exclude_leaves_deferred_untouched(self):
        state, d = self.deferred()
        senders = fake_senders()
        result = post.retry_partials(
            state, senders, at(10), exclude_key=d["key"],
            sleeper=lambda s: None)
        self.assertEqual(d["status"], "deferred")
        self.assertEqual(senders["telegram"].calls, [])
        self.assertEqual(result["completed"], [])

    def test_drive_exclude_slot_leaves_deferred_untouched(self):
        state, d = self.deferred()
        self.write_state(state)
        senders = fake_senders()
        reconcile.drive_existing(
            self.state_path, at(10), exclude_slot=2,
            senders=senders, environ=ENV,
            sleeper=lambda s: None)
        saved = self.read_state()["deliveries"][0]
        self.assertEqual(saved["status"], "deferred")
        self.assertEqual(senders["telegram"].calls, [])


if __name__ == "__main__":
    unittest.main()
