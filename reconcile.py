#!/usr/bin/env python3
"""Due-slot reconciler for the combined auto-poster (round 7).

Cron runs at minutes 7,22,37,52; this script computes due
slots in America/Chicago (zoneinfo, DST-safe) from the slot
wall times (1 VI 06:37, 2 Book 09:37, 3 EN 12:07, 4 Book/Reel
14:37, 5 Book 17:07) and posts every due-but-missing eligible
slot of TODAY in order. Only slots at/after the go-live
activation timestamp exist: a midday deploy does not owe the
morning slots, an after-23:00 deploy starts with the next
full day. Recovery is same-day only, starts strictly before
23:00 Chicago, and slot 1 is lost + alerted past 11:00 CST
instead of being revived. Every past day from go-live (or the
last audit) through yesterday is audited: missing slots are
marked lost and each day's heartbeat is judged, alerting once
per slot/day. No post starts 00:00-06:00 Chicago.

One total job budget (workflow deadline epoch stamped at job
start, capped here at 35 minutes inside the 40-minute timeout)
is shared by audit, existing-drive, slot work, sleeps, network
and state commits; work that no longer fits defers to the
next cron. 'Now' is recomputed before each slot/send.

Exit codes are preserved: any failed slot / newly lost slot /
heartbeat alert / UNKNOWN backoff makes the run non-zero after
the slot work, so a silent failure cannot hide.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post as post_mod  # noqa: E402
import video_post as video_mod  # noqa: E402
from post import (  # noqa: E402
    BANK_FILE, CHICAGO, MAX_NEW_DELIVERIES_PER_DAY, STATE_FILE,
    JobBudget, actual_sends_on, commit_state, complete_slots_on,
    day_deadline, delivery_complete, due_slots, eligible_slots,
    empty_state, enforce_vi_cutoff, ensure_state,
    find_slot_delivery, go_live_at, heartbeat_check, job_budget,
    live_preflight, load_bank, load_json, make_image_resolver,
    mark_lost_slot, new_deliveries_today, now_chicago, preflight,
    print_annotation, real_senders, refresh_now, retry_partials,
    save_json, slot_scheduled_instant, vi_cutoff_passed,
    load_state, StateError, abandon_delivery, dead_hour_deferral,
)

JOB_BUDGET_SECONDS = 35 * 60  # inside the 40-min workflow timeout


def slot_kind(day: date, slot: int) -> tuple[str, str]:
    if slot == 1:
        return "music", "vi"
    if slot == 3:
        return "music", "en"
    if slot in (2, 5):
        return "book", "en"
    # Slot 4: Book Reel Mon/Wed/Fri (scheduled Chicago date),
    # poster otherwise; no qualified reel -> poster fallback.
    return ("book_reel", "en") if day.isoweekday() in (1, 3, 5) \
        else ("book", "en")


def audit_past_days(state: dict, today: date,
                    now: datetime) -> dict:
    """Audit EVERY day from go-live / last_audit_date+1 through
    yesterday (round 7): incomplete eligible slots are marked
    lost + alerted once, each day's heartbeat is judged once,
    and last_audit_date advances. A multi-day outage therefore
    alerts for each missed day, not only yesterday."""
    result = {"lost": [], "heartbeat_days": [],
              "audited_through": state.get("last_audit_date")}
    activation = go_live_at(state)
    if activation is None:
        return result
    start = activation.date()
    last = state.get("last_audit_date")
    if last:
        try:
            start = max(start, date.fromisoformat(str(last))
                        + timedelta(days=1))
        except ValueError:
            pass
    yesterday = today - timedelta(days=1)
    if start > yesterday:
        return result
    day = start
    while day <= yesterday:
        for slot in eligible_slots(state, day):
            delivery = find_slot_delivery(state, day, slot)
            if delivery is not None \
                    and delivery_complete(delivery):
                continue
            if mark_lost_slot(
                    state, day, slot, now,
                    "incomplete/missing at day audit; "
                    "not recovered next day"):
                result["lost"].append(
                    f"{day.isoformat()}:slot{slot}")
        if heartbeat_check(state, day, now):
            result["heartbeat_days"].append(day.isoformat())
        day += timedelta(days=1)
    state["last_audit_date"] = yesterday.isoformat()
    result["audited_through"] = yesterday.isoformat()
    return result


def audit_yesterday(state: dict, today: date,
                    now: datetime) -> list[int]:
    """Compatibility wrapper: newly lost slots of yesterday."""
    yesterday = (today - timedelta(days=1)).isoformat()
    audit = audit_past_days(state, today, now)
    return [int(key.rsplit("slot", 1)[1]) for key in audit["lost"]
            if key.startswith(yesterday + ":")]


def _resume_at(delivery: dict, now: datetime) -> datetime:
    raw = delivery.get("resume_at")
    try:
        resume = datetime.fromisoformat(raw) if raw else now
    except ValueError:
        resume = now
    return now_chicago(resume)


def _sched_day(delivery: dict, now: datetime) -> date:
    try:
        return date.fromisoformat(delivery["date"])
    except (KeyError, ValueError):
        return now.date()


def _existing_due(state: dict, now: datetime) -> list[dict]:
    """Due existing work: partials, deferred whose resume has
    arrived, and deferred whose resume is at/past 23:00
    (abandon + alert work, due immediately, round 8)."""
    due = []
    for delivery in state.get("deliveries", []):
        if delivery.get("test"):
            continue
        if delivery.get("status") == "partial":
            due.append(delivery)
        elif delivery.get("status") == "deferred":
            resume = _resume_at(delivery, now)
            if resume <= now or resume >= day_deadline(
                    _sched_day(delivery, now)):
                due.append(delivery)
    return due


def sweep_deferred_past_deadline(state: dict,
                                 now: datetime) -> list[str]:
    """Abandon + alert deferred deliveries whose resume is
    at/past 23:00, immediately, even in dead hours or before
    credential preflight (it sends nothing)."""
    abandoned = []
    for delivery in state.get("deliveries", []):
        if delivery.get("test") or delivery.get("status") != "deferred":
            continue
        if _resume_at(delivery, now) >= day_deadline(
                _sched_day(delivery, now)):
            abandon_delivery(
                state, delivery, now,
                f"deferred resume {delivery.get('resume_at')} "
                f"at/past 23:00 deadline "
                f"({delivery.get('defer_reason')})")
            abandoned.append(delivery["key"])
    return abandoned


def _existing_actionable(state: dict, now: datetime) -> bool:
    """check-due gate: work that can actually run now. A
    partial inside dead hours is NOT due work (round 8);
    abandon/alert work (past deadline, VI cutoff,
    resume>=23:00) is."""
    for delivery in _existing_due(state, now):
        sched_day = _sched_day(delivery, now)
        if delivery.get("status") == "deferred" and _resume_at(
                delivery, now) >= day_deadline(sched_day):
            return True
        if now >= day_deadline(sched_day):
            return True
        if delivery.get("slot") == 1 and vi_cutoff_passed(
                sched_day, now):
            return True
        if dead_hour_deferral(delivery.get("kind") or "book",
                              delivery.get("lang") or "en", now):
            continue
        return True
    return False


def _heartbeat_alerted(state: dict, day: date) -> bool:
    return any(a.get("kind") == "heartbeat"
               and a.get("detail", "").startswith(
                   f"heartbeat {day}")
               for a in state.get("alerts", []))


def check_due(state: dict, day: date, now: datetime) -> bool:
    """Lightweight gate for pip/validate/save-state steps.

    Idle runs (nothing due) return False and must not commit
    state. Before activation, the FIRST schedule run is the
    activation run whenever it actually lands (late cron,
    dead hour, after 23:00, round 8): go_live stamps at the
    real run time and only slots from then are owed."""
    now = now_chicago(now)
    state = ensure_state(state, today=day)
    activation = go_live_at(state)
    if activation is None:
        return True
    if due_slots(state, day, now) or _existing_actionable(state, now):
        return True
    # Vietnamese cutoff still to mark?
    if 1 in eligible_slots(state, day) \
            and vi_cutoff_passed(day, now):
        delivery = find_slot_delivery(state, day, 1)
        recorded = {e.get("key") for e in state.get("lost_slots", [])
                    if isinstance(e, dict)}
        if (delivery is None
                or not delivery_complete(delivery)) and \
                f"{day.isoformat()}:slot1" not in recorded:
            return True
    # Unaudited past days?
    yesterday = day - timedelta(days=1)
    if activation.date() <= yesterday:
        last = state.get("last_audit_date")
        try:
            audited = date.fromisoformat(str(last)) if last \
                else None
        except ValueError:
            audited = None
        if audited is None or audited < yesterday:
            return True
    # Today's heartbeat due?
    if now >= day_deadline(day):
        expected = eligible_slots(state, day)
        complete = len(complete_slots_on(state, day)
                       & set(expected))
        if expected and complete < len(expected) \
                and not _heartbeat_alerted(state, day):
            return True
    return False


def drive_existing(state_path: str, now: datetime, *,
                   exclude_slot: int = 0, senders=None,
                   environ=None, sleeper=time.sleep,
                   budget_seconds: float | None = None,
                   budget: JobBudget | None = None,
                   now_provider=None,
                   credential_checker=None,
                   thumbnail_fetcher=None) -> dict:
    """Drive due deferred/partial deliveries every run, under
    actual-day cap, dead-hour, VI cutoff, 23:00 deadline,
    60-minute gap and the shared total job budget."""
    result = {"completed": [], "still_partial": [],
              "abandoned": [], "skipped_cap": [],
              "deferred_budget": [], "commit_failed": False,
              "preflight_failed": False}
    budget = job_budget(budget, budget_seconds, environ)
    now = refresh_now(now, now_provider)
    state = ensure_state(load_state(state_path),
                         today=now.date())
    swept = sweep_deferred_past_deadline(state, now)
    if swept:
        result["abandoned"].extend(swept)
        save_json(state_path, state)
        if not commit_state(state_path, environ, budget=budget):
            result["commit_failed"] = True
    due = _existing_due(state, now)
    if exclude_slot:
        due = [d for d in due
               if not (d.get("date") == now.date().isoformat()
                       and d.get("slot") == exclude_slot)]
    if not due:
        return result
    if budget.expired():
        print_annotation(
            "warning", "auto-poster job budget",
            "job budget exhausted before driving existing "
            "deliveries; deferring to the next run")
        result["deferred_budget"] = [d["key"] for d in due]
        return result
    environ = os.environ if environ is None else environ
    senders_injected = senders is not None
    config, error = preflight(environ)
    if error:
        print_annotation("error", "auto-poster preflight", error)
        result["preflight_failed"] = True
        return result
    if credential_checker is not None:
        error = credential_checker(config)
    elif not senders_injected:
        error = live_preflight(config, budget=budget)
    if error:
        print_annotation("error", "auto-poster preflight",
                         str(error))
        result["preflight_failed"] = True
        return result
    if not senders_injected:
        senders = real_senders(config, budget=budget)
    try:
        book_items = load_bank(BANK_FILE)
    except SystemExit:
        book_items = []
    resolver = video_mod.make_video_image_resolver(
        make_image_resolver(
            book_items,
            os.path.join(post_mod.ROOT, "posters", "generated")),
        thumbnail_fetcher=thumbnail_fetcher, budget=budget)
    exclude_key = None
    if exclude_slot:
        existing = find_slot_delivery(state, now.date(),
                                      exclude_slot)
        exclude_key = existing["key"] if existing else None

    def persist():
        moment = refresh_now(now, now_provider)
        state["last_run"] = moment.isoformat(timespec="seconds")
        save_json(state_path, state)
        if not commit_state(state_path, environ, budget=budget):
            result["commit_failed"] = True

    driven = retry_partials(
        state, senders, refresh_now(now, now_provider),
        image_resolver=resolver, on_update=persist,
        exclude_key=exclude_key, sleeper=sleeper,
        budget=budget, now_provider=now_provider)
    result.update(driven)
    persist()
    return result


def reconcile(day: date, now: datetime, *, exclude_slot: int = 0,
              state_path: str = STATE_FILE, environ: dict | None = None,
              senders: dict | None = None, runner=None,
              sleeper=time.sleep, book_checker=None,
              oembed_fetcher=None, rss_fetcher=None,
              credential_checker=None, thumbnail_fetcher=None,
              job_budget_seconds: float = JOB_BUDGET_SECONDS,
              clock=time.monotonic, now_provider=None,
              budget: JobBudget | None = None) -> dict:
    """Audit past days, drive due deferred/partial, then post
    due-but-missing eligible slots of `day` in order, inside
    one total job budget. `runner(slot, kind, lang) -> code`
    injectable (slot work only)."""
    started = clock()
    base_now = now_chicago(now)
    if now_provider is None:
        # Simulated clock: ledger time advances with elapsed
        # job time (sleep/network/commit), never frozen at the
        # job-start instant.
        def now_provider():
            return base_now + timedelta(
                seconds=max(clock() - started, 0.0))
    now = refresh_now(base_now, now_provider)
    budget = job_budget(budget, job_budget_seconds, environ,
                        clock=clock)
    result = {"recovered": [], "skipped_cap": [], "failed": [],
              "unknown": [], "lost_yesterday": [],
              "lost_slots": [], "heartbeat": None,
              "heartbeat_yesterday": None, "heartbeat_days": [],
              "driven": None, "deferred_budget": [],
              "commit_failed": False, "vi_cutoff": False}
    environ = os.environ if environ is None else environ
    # A real reconcile run activates the schedule (round 7).
    raw_state = load_state(state_path)
    newly_activated = go_live_at(ensure_state(
        dict(raw_state), today=day)) is None
    state = ensure_state(raw_state, today=day, now=now,
                         activate=True)

    def persist(state_to_save):
        moment = refresh_now(now, now_provider)
        state_to_save["last_run"] = moment.isoformat(
            timespec="seconds")
        save_json(state_path, state_to_save)
        if not commit_state(state_path, environ, budget=budget):
            result["commit_failed"] = True

    if day == now.date():
        audit = audit_past_days(state, day, now)
        result["lost_slots"] = audit["lost"]
        result["heartbeat_days"] = audit["heartbeat_days"]
        yesterday = (day - timedelta(days=1)).isoformat()
        result["lost_yesterday"] = [
            int(key.rsplit("slot", 1)[1]) for key in audit["lost"]
            if key.startswith(yesterday + ":")]
        if yesterday in audit["heartbeat_days"]:
            result["heartbeat_yesterday"] = \
                f"heartbeat {yesterday}"
        if newly_activated or audit["lost"] \
                or audit["heartbeat_days"] \
                or audit["audited_through"]:
            persist(state)
    if newly_activated and day != now.date():
        persist(state)
    now = refresh_now(now, now_provider)
    if day == now.date() and enforce_vi_cutoff(state, day, now):
        result["vi_cutoff"] = True
        if f"{day.isoformat()}:slot1" not in result["lost_slots"]:
            result["lost_slots"].append(
                f"{day.isoformat()}:slot1")
        persist(state)
    swept = sweep_deferred_past_deadline(
        state, refresh_now(now, now_provider))
    if swept:
        result["lost_slots"].extend(
            f"abandoned:{key}" for key in swept)
        persist(state)
    if now >= day_deadline(day):
        state = ensure_state(load_state(state_path),
                             today=day)
        result["heartbeat"] = heartbeat_check(state, day, now)
        if result["heartbeat"]:
            persist(state)
        return result
    if now.hour < 6:
        print("reconcile: dead hour 00:00-06:00 Chicago; "
              "nothing starts now.")
        return result
    if runner is None:
        result["driven"] = drive_existing(
            state_path, refresh_now(now, now_provider),
            exclude_slot=exclude_slot, senders=senders,
            environ=environ, sleeper=sleeper, budget=budget,
            now_provider=now_provider,
            credential_checker=credential_checker,
            thumbnail_fetcher=thumbnail_fetcher)
        if result["driven"].get("commit_failed"):
            result["commit_failed"] = True
    state = ensure_state(load_state(state_path),
                         today=day)
    for slot in due_slots(state, day, refresh_now(now, now_provider)):
        if slot == exclude_slot:
            continue
        now = refresh_now(now, now_provider)
        if budget.expired():
            print_annotation(
                "warning", "auto-poster job budget",
                f"job budget exhausted; slot {slot} of {day} "
                f"deferred to the next run")
            result["deferred_budget"].append(slot)
            continue
        if now >= day_deadline(day):
            break
        if slot == 1 and enforce_vi_cutoff(state, day, now):
            result["vi_cutoff"] = True
            persist(state)
            continue
        state = ensure_state(load_state(state_path),
                             today=day)
        if new_deliveries_today(state, day) >= \
                MAX_NEW_DELIVERIES_PER_DAY or \
                actual_sends_on(state, now.date()) >= \
                MAX_NEW_DELIVERIES_PER_DAY:
            print_annotation(
                "warning", "auto-poster cap",
                f"cap reached (scheduled or actual-day); slot "
                f"{slot} of {day} stays lost")
            result["skipped_cap"].append(slot)
            continue
        kind, lang = slot_kind(day, slot)
        scheduled = slot_scheduled_instant(day, slot).isoformat()
        print(f"reconcile: slot {slot} ({kind}/{lang}) of {day} "
              f"is due and missing; recovering.")
        if runner is not None:
            code = runner(slot, kind, lang)
        elif kind == "book":
            code = post_mod.main(
                ["--slot", str(slot), "--scheduled-for", scheduled,
                 "--state", state_path, "--lost-slot-recovered",
                 "--no-retry-partials"],
                senders=senders, environ=environ, now=now,
                credential_checker=credential_checker,
                sleeper=sleeper, book_checker=book_checker,
                now_provider=now_provider, budget=budget,
                clock=clock)
        else:
            code = video_mod.main(
                ["--kind", kind, "--lang", lang, "--slot", str(slot),
                 "--scheduled-for", scheduled, "--state", state_path,
                 "--lost-slot-recovered", "--no-retry-partials"],
                senders=senders, environ=environ, now=now,
                oembed_fetcher=oembed_fetcher, rss_fetcher=rss_fetcher,
                credential_checker=credential_checker,
                sleeper=sleeper, book_checker=book_checker,
                thumbnail_fetcher=thumbnail_fetcher,
                now_provider=now_provider, budget=budget,
                clock=clock)
            if code == video_mod.UNKNOWN_RETRY:
                result["unknown"].append(slot)
                continue
            if code in (video_mod.NO_VIDEO,
                        video_mod.NO_VIDEO_WITH_FAILURES):
                now = refresh_now(now, now_provider)
                state = ensure_state(
                    load_state(state_path), today=day)
                if slot == 1 and enforce_vi_cutoff(state, day, now):
                    result["vi_cutoff"] = True
                    persist(state)
                    result["failed"].append(slot)
                    continue
                if now >= day_deadline(day):
                    result["failed"].append(slot)
                    continue
                print("reconcile: no verified video; poster "
                      "fallback for the recovered slot.")
                fallback = post_mod.main(
                    ["--slot", str(slot), "--fallback-for", "video",
                     "--no-retry-partials",
                     "--scheduled-for", scheduled,
                     "--state", state_path, "--lost-slot-recovered"],
                    senders=senders, environ=environ, now=now,
                    credential_checker=credential_checker,
                    sleeper=sleeper, book_checker=book_checker,
                    now_provider=now_provider, budget=budget,
                    clock=clock)
                code = fallback if code == video_mod.NO_VIDEO else 1
        now = refresh_now(now, now_provider)
        if code == 0:
            result["recovered"].append(slot)
        else:
            result["failed"].append(slot)
    state = ensure_state(load_state(state_path),
                         today=day)
    now = refresh_now(now, now_provider)
    result["heartbeat"] = heartbeat_check(state, day, now)
    if result["heartbeat"]:
        persist(state)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recover due slots")
    parser.add_argument("--date", default=None,
                        help="Scheduled Chicago date YYYY-MM-DD")
    parser.add_argument("--exclude-slot", type=int, default=0,
                        help="Slot the workflow is about to post")
    parser.add_argument("--state", default=STATE_FILE)
    parser.add_argument("--now", default=None)
    parser.add_argument("--auto", action="store_true",
                        help="7,22,37,52 cron mode: today, Chicago")
    parser.add_argument("--check-due", action="store_true",
                        help="print due=true/false (workflow gate "
                             "for pip/validate/save-state steps)")
    args = parser.parse_args(argv)
    if args.now:
        now = now_chicago(datetime.fromisoformat(args.now))
        now_provider = None
    else:
        now_provider = lambda: datetime.now(CHICAGO)  # noqa: E731
        now = now_provider()
    day = date.fromisoformat(args.date) if args.date else now.date()
    if args.check_due:
        try:
            state = ensure_state(load_state(args.state),
                                 today=day)
        except StateError as exc:
            print_annotation("error", "auto-poster state",
                             str(exc))
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        due = check_due(state, day, now)
        print(f"due={'true' if due else 'false'}")
        output = os.environ.get("GITHUB_OUTPUT")
        if output:
            with open(output, "a", encoding="utf-8") as fh:
                fh.write(f"due={'true' if due else 'false'}\n")
        return 0
    try:
        result = reconcile(day, now,
                           exclude_slot=args.exclude_slot,
                           state_path=args.state,
                           now_provider=now_provider)
    except StateError as exc:
        print_annotation("error", "auto-poster state", str(exc))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"reconcile {day}: {result}")
    driven = result.get("driven") or {}
    if result["failed"] or result["unknown"] \
            or result["heartbeat"] \
            or result["heartbeat_days"] \
            or result["lost_slots"] \
            or result["commit_failed"] \
            or driven.get("abandoned") \
            or driven.get("still_partial") \
            or driven.get("commit_failed") \
            or driven.get("preflight_failed"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
