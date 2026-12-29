# Telegram series — Jan 2, 2027 launch checklist
Owner: Juno · Sign-off: Scout · Decision cutoff: **Jan 2, 18:00 CST**
All checks recorded here (repo copy) + reported to Scout before enabling.
Any check FAIL by cutoff → workflow stays disabled, window shifts to **Jan 10–Feb 22, 2027**
(same 44 posts, same order, one/day due from 08:00 CST), checks repeat before deferred launch.
Re-check fail again → stay disabled, report to Scout, no launch until Scout decides.

## Gates (all must pass)
- [ ] Slot-3 fix merged and verified live: at least one full day of main-bot runs with
      per-candidate failure reasons in alert/state; poster fallback fires only after
      2 UNKNOWN rounds before any send; no possibly-sent entries unresolved.
- [ ] Dry-run clean: `series_post.py --dry-run` via workflow_dispatch posts NOTHING,
      shows exactly the expected due post for Jan 3 (pinned-index) and 0 already sent.
- [ ] 7 art-card PNGs usable at send time: repo copies are base64 TEXT
      (verified Dec 29); series_post.py decodes them to a temp file, so no
      binary re-upload is required. Verify decoded image renders on the
      first art-card post; optional cleanup: re-upload binary via GitHub
      web UI later.
- [ ] Schedule conflict checked: series 14:00 UTC (+15:30 UTC retry) vs main bot slot
      times in post-daily.yml — no same-minute collision; both workflows share
      concurrency group `kalanne-auto-poster` (same as post-daily.yml).
- [ ] 44 posts mapped to 44 dates (the Dec 28 mapping (44 posts, Jan 3-Feb 15)): Jan 3–Feb 15, one/day,
      due from 08:00 CST; series.json in repo matches mapping exactly.
- [ ] Sent-log guard tested: dry-run/test shows `series:<post_id>` check blocks a
      repeat send; shared sent-log readable by both posters.
- [ ] Stop rule armed: pause on any duplicate series post ID or 2 consecutive missed
      days (missed = no series delivery by 23:59 CST; late run after 08:00 counts).
- [ ] Scout sign-off received on this checklist.

## Enable step (only after all gates pass, by Jan 2 18:00 CST)
1. Separate commit uncommenting the schedule block in post-series.yml.
2. Report enable commit hash to Scout before the first post.
3. Jan 3: verify pinned-index actually appears on @kalannestudio after 08:00 CST
   (eyeball channel + series_state.json gains the ID). Do not assume scheduled = posted.
4. First art card post: eyeball image renders on channel.

## Pause/resume
- Pause: automatic via stop rule, or manually by disabling workflow / setting series_paused.
- Resume: only after Scout/Juno identify cause; missed posts are NOT backfilled in a
  burst — resume sends at most one post per run, schedule extends day-for-day.
