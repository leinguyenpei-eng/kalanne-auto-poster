# Kalanne auto-poster — combined Discord + Telegram + YouTube build

Local build only. **Nothing here has been pushed to GitHub, no pull
request has been opened, and nothing has been posted.** This is the
round-10 revision for Trang's minimum 9.5/10 agent bar. It keeps her
decisions: five posts a day, reader-visible text identical on Discord
and Telegram, every post links the YouTube channel and the book
website, a specific `/books/<slug>` page whenever the book is known,
and the honest `/books` library link only when a song has no verified
book pairing.

Deploy file list, clean-copy simulation, and rollback list:
[`DEPLOY_MANIFEST.md`](DEPLOY_MANIFEST.md).

## Daily schedule — five slots, numbered by Chicago time

| Slot | America/Chicago | Content |
|---|---:|---|
| 1 | 06:37 | MUSIC Short, Vietnamese — 19:37 ICT in CST, 18:37 ICT in CDT |
| 2 | 09:37 | BOOKS poster |
| 3 | 12:07 | MUSIC Short, English |
| 4 | 14:37 | BOOKS poster, or Book Reel Mon/Wed/Fri |
| 5 | 17:07 | BOOKS poster |

The workflow cron is `7,22,37,52 * * * *`. `reconcile.py` computes due
slots from `America/Chicago` wall-clock times with `zoneinfo`, so the
slot times are DST-safe: slot 1 is anchored to 06:37 Chicago, which is
19:37 ICT during CST and 18:37 ICT during CDT. Recovery is **same
scheduled day only** and starts are **strictly before 23:00 Chicago**
(22:59:59 may start; 23:00:00 and 23:00:01 may not). Slot 1 past
**11:00 CST** (fixed UTC-6, 00:00 ICT; 12:00 on a CDT clock) is marked
lost + alerted once and never revived — no late Vietnamese post and no
poster fallback for it.

Go-live is an activation timestamp (`go_live_at`). The **first
schedule run activates it at its actual run time** whenever it lands —
late cron, dead hour, or after 23:00 (round 8; `check-due` is always
true before activation, so a delayed first cron can never leave the
schedule unactivated). Only slots at/after activation are owed: a
10:07 first run owes slots 3–5, not slot 2; an after-23:00 first run
starts with the next full day. Every past day from go-live (or
`last_audit_date + 1`) through yesterday is audited — missing eligible
slots marked lost, each day's heartbeat judged, alert once per
slot/day — so a multi-day outage alerts for every missed day.

No post of any kind — new, retry, fallback, deferred, or recovered —
starts 00:00–06:00 Chicago. Vietnamese music is also checked against
ICT dead hours. The cap is five new deliveries per scheduled Chicago
day **and** five actual first sends landing on the real Chicago day.
A 60-minute gap per destination is preserved; if the required wait
exceeds the sleep budget, the delivery is deferred with `resume_at`
instead of sleeping through the workflow timeout. One total job
deadline is stamped in the workflow's first step (20 minutes inside
the 25-minute timeout); checkout, setup, validation, sleep, network
calls and state commits all draw from the same budget, and work that
no longer fits defers to the next cron. HTTP timeouts are capped by
the remaining budget minus a 30-second reserve, git state commits get
a timeout equal to the remaining budget, and the workflow's 25-minute
timeout keeps the save-state step as the final reserve (round 8).
`now` is recomputed before each slot and each destination send, and
the 23:00 deadline, VI cutoff, and dead-hour guards are re-judged
before **each destination** — a slow first send cannot let the second
start late. A deferred delivery whose `resume_at` is at/past 23:00 is
abandoned + alerted immediately, not when the resume time arrives.
`check-due` does not burn pip/validate/save-state on a partial that
cannot start inside dead hours. A corrupt or non-object `state.json`
fails cleanly with an `::error` annotation, never a traceback.

Dry-runs and idle schedule runs never commit state. The save-state
step runs in exactly two committing cases — a real schedule run with
due work, or a real manual dispatch from `main` — and is skipped for
dry-runs, idle runs and non-main manual dispatches.

Manual dispatch inputs are `kind` (`auto`/`book`/`music`/`book_reel`),
`lang` (`en`/`vi`), `slot` (`auto`/1–5), `dry_run`, and `test_post`.
Slot/kind/language mismatches are rejected in the workflow and in the
scripts. A real manual dispatch is allowed only from `main`; dry-runs
may run on another branch. The Book Reel branch passes `$TEST` exactly
like the other branches. If reconcile fails before a manual slot, its
exit code is preserved and the run still ends non-zero after the main
slot work.

Only Telegram and Discord take part. Facebook and Messenger code and
secrets are not in this flow.

## Link matrix — the single caption contract

`audit_caption_links()` enforces the exact URL sequence. Wrong count
or wrong order blocks the post.

| Caption type | Exact link sequence |
|---|---|
| Music with verified pairing | Short → specific book page → YouTube channel |
| Music without verified pairing | Short → `/books` library → YouTube channel |
| Book Reel | Short → specific book page → YouTube channel |
| Book poster | Specific book page → YouTube channel |

Every post therefore links both the YouTube channel and the book
website. Book links are specific whenever the book is known. An
unmapped song links the library and says so in words
(`Kalanne library` / `Thư viện Kalanne`); it never pretends a pairing
exists and never links the homepage as a substitute.

Book links carry standard UTM only:
`utm_source=dt&utm_medium=auto&utm_content=<item-or-video-id>`.
UTM appears only on `kalannestudio.com` links. The Short and channel
links stay clean. For dedupe and reporting, compare book URLs ignoring
the query string; the canonical book URL is the no-query
`/books/<slug>` URL. Whether the live site emits a canonical tag
without the query could not be verified from the rendered view on
2026-12-13, so that remains a website gate below.

The audit also rejects duplicate URLs, bare domains outside an
`https://` URL (`kalannestudio.com`, `youtube.com`, `youtu.be`,
`t.me`), non-https URLs, look-alike hosts, userinfo, ports, fragments,
unexpected query keys, a second book link, a missing book title in
words, a book title repeated more than twice, hashtags, and captions
over 600 characters.

## Caption shape and content QA

Books and music do not mix as main content. The shared footer is quiet
navigation, not a second topic.

Book poster: `BOOKS — Kalanne`, the book title as heading, a body from
the existing content bank, then `Read: <specific book page>` and the
channel link. Because the heading already names the book, the footer
does not repeat the title. The three book slots prefer different
existing bank shapes — slot 2 lesson/question, slot 4 story when
present, slot 5 proverb/quote — without inventing text.

Book Reel: `BOOKS — Kalanne`, the verified book title as heading, the
reel title, `Book Reel — watch on YouTube`, the Short, then
`Read: <specific book page>` and the channel link.

Music: `MUSIC — Alexia Le`, the exact song title, a verified lyric hook
in curly quotes when the bank carries one (a dangling "..."/"…"/"," at
the cut end of the lyric line is dropped for display only, and so is a
terminal full stop — round 10, one punctuation style inside the quotes
for both languages, while "?" / "!" stay as the lyric's own emphasis;
the stored lyric is unchanged), one of five genuinely different quiet
opening lines per language rotating by scheduled date (round 9,
neutralized round 10 — e.g. EN "Listen when the room is quiet." /
"A song to sit with a while.", VI "Nghe khi lòng muốn chậm lại." /
"Một câu hát để ở lại lâu."; no opening promises unverified content
such as the Short starting with the chorus or every song being sung
slowly; never salesy), the Short, then the
specific paired book or labelled library link, then the channel.
Vietnamese captions and footers are Vietnamese; a paired English book
is marked `(sách tiếng Anh)`.

Hook QA is recorded in `HOOK_QA.md`. Eighteen hooks were replaced with
verbatim chorus/strongest lines from the lyric evidence and three
missing hooks were added from real lyric files found in the workspace:
Peaceful Harbor, The Quiet Master, and I Stopped Explaining Myself.
The bank now has 78 hooked songs. **Calgary — Hẹn Ngày Gặp Lại**
decision (round 8, recorded in `video_bank.json` as `hook_decision`):
it stays **enabled with a bare, title-only caption** because no
verified lyric or timed-lyric source was found; no hook is invented.
The validator requires every enabled hook-less song to carry such a
recorded decision. That is the current hook ceiling until Trang
supplies lyrics or a verified timed file exists. A hook that merely
repeats the song title is dropped from the caption — and since round
10 the validator rejects such a bank entry outright, so no enabled
song can sit silently bare: the five title-repeat hooks (Hai Đời
Lệch Nhau, Yêu Em Trước Đã, Ocean on Hold, Still The Same Pull,
Im lặng, rồi thôi) now carry the next verbatim chorus line from the
same lyric evidence file. Calgary is the only bare caption, by
recorded decision.

Poster QA is recorded in `POSTER_QA.md`. The real bank check finds 215
eligible posters and zero audit failures (round 8: k175's lesson verb
"one cloth covers the mirror" is content, not a cover label). At compose time the build
cuts existing sales-tail sentences from bank bodies — `What you get:`,
`Read the article…`, and `Share this with a friend.` — plus price,
discount, “First chapters free”, URL, bare-domain, and hashtag text.
It cuts sentences; it does not rewrite or invent replacement copy.
Round 6 also dedupes adjacent repeated sentence blocks (k054), cuts
toolkit/worksheets feature clauses from story text, adds the proverb
line's closing period, strips a trailing `| <Book Title>` from Reel
titles, and ranks thick poster bodies (≥120 chars) ahead of thin
ones. The final-caption audit blocks catalogue `$X.XX` prices,
"buy now", hashtags, standalone "cover", and fixed book counts,
while lesson amounts ($1,577.50, $450.5 million) stay allowed.
Round 7 blocks spelled-out counts ("eighteen ebooks") and "buy-now";
the book-count scan runs only above the footer within one line so a
body ending in a number cannot bridge into the footer's "Books:" line.
Round 8 narrows the cover audit to **label/album-cover wording only**
(album cover, cover song, `C O V E R`, `C.O.V.E.R`, trailing Cover
label, zero-width-hidden forms) — the verb "covers" in a lesson stays.
Catalogue prices `$9`, `$9.99`, `9.99 USD`, `USD 9.99`, `9 dollars`,
and `nine dollars` are blocked in validator and final-caption audit,
while lesson amounts (save $9 a week, $1,577.50 in 30 years) stay. The
Vietnamese opening rotation (round 9) never says "nghe trọn bài" for
a Short.

## Identical means reader-visible text identical

There is one canonical caption and one `text_hash` in the ledger.
Platform renderers may differ only in markup and preview behavior:

- Telegram: HTML-escaped text, URLs rendered as anchors whose visible
  text is the URL itself, `parse_mode=HTML`, and
  `link_preview_options` pinning the main link where a text preview is
  used.
- Discord: markdown-escaped non-URL text, bare URLs, and `flags: 4`
  (`SUPPRESS_EMBEDS`) on **every** chunk.

Tests extract the reader-visible text from both renderers and require
character-for-character equality with the canonical caption.

The visual comes from an attachment: poster image for book posters
(asset contract in `poster_assets.json`, verified by
`validate_poster_assets()` — one cover entry per active registry book,
present covers must be image bytes), Reel video or thumbnail for Book
Reels, and for music/Reels the oEmbed `thumbnail_url` downloaded at
post time (https `i.ytimg.com` only, image magic bytes required).
`attachment: "none_local"` is recorded only when oEmbed carried no
usable thumbnail and no local media exists. Long text is split without cutting URLs or the footer, and
per-part progress is recorded so retries do not resend received parts.

## Registries, evidence, and validators

`books_registry.json` is the single source of truth for
`book_id → title → slug → status`, with provenance and `recheck_by`.
It currently contains 18 books: 16 active and 2 held
(*The Winning Illusion* for lottery theme and
*Cracking the Baccarat Code* for gambling theme). Held books are
excluded from poster rotation and enabled mappings. A slug is never
reused for another book.

`video_bank.json` contains 79 song Shorts (43 EN, 36 VI; 78 enabled)
and 14 Book Reels (9 enabled). Entries store `book_id` plus mapping
provenance, never a free-standing book title/URL pair that can drift.
Twenty-four songs have a verified pairing from `SONG_EBOOK_MAP.md`;
23 of those are enabled because the lottery song remains disabled.
Thirteen Book Reels have a description mapping in
`BOOK_REEL_MAPPING.md`; four remain disabled pending context evidence
because their descriptions named the book but linked only the homepage,
and one remains disabled because it names no book.

The song registry view derived from the bank exposes
`song_id/title/lang/video_id/book_id|null/source/verified_at/added_at`
for every song. A pairing to an unknown or held `book_id` fails
validation, just as an unknown book fails the books registry.

Validation is deliberately content-aware, not shape-only:

- `evidence_ref` and `hook_source` must be relative paths inside the
  build; absolute paths and traversal fail, and containment is judged
  on the real path, so a symlink inside the build pointing outside it
  is rejected.
- The evidence anchor must exist.
- Book Reel evidence must name the correct `video_id` and the correct
  book title or slug. Mutating `book_id` to the wrong book fails.
- Song evidence must contain the `<Song> -> <Book>` mapping for the
  entry's actual song and registry book.
- A hook must exist verbatim in its in-build lyric evidence file.
- Hook reviewer and review date are required; future dates fail.
- Mapping `verified_by` is required and provenance fields are
  type-checked.
- Clearing `title_unconfirmed` requires a valid, non-future
  `title_confirmed_at`. The seven historical holdouts carry
  `title_confirmation_required: true`, so the requirement survives
  even if the unconfirmed flag is flipped first.
- Bare domains, URLs, prices, and hashtags in titles/hooks fail.
- `source_order` must be unique within songs and within Book Reels.
- `validate_bank_warnings()` is defensive: corrupted shapes produce
  warnings instead of crashing.
- Registry and mapping rechecks warn seven days before expiry, so a
  stale mapping does not switch off without a yellow warning first.
  Overdue recheck remains a hard validation failure.

New Shorts are never auto-posted from RSS. RSS only logs unknown IDs
into `pending_classification`; a human/agent must classify the video,
add evidence and provenance, and enable it deliberately.

## PASS / DEAD / UNKNOWN — no silent failure

Book-page and video checks use three verdicts:

- **PASS / alive**: proceed.
- **DEAD**: 404/410, wrong author, wrong final page, off-domain or
  `http://` redirect, final host not exactly
  `www.kalannestudio.com`, final path not exactly `/books/<slug>`
  (or `/books` for the library), or page title/H1 not matching the
  registry title on word boundaries. “Not Quietly Rich” and
  “Quietly Richer” do not pass for *Quietly Rich*.
- **UNKNOWN / unverifiable**: 403, 429, 5xx, timeout, DNS/connection
  failure, or name-only oEmbed author evidence. UNKNOWN is never
  treated as DEAD.

If video candidates are UNKNOWN and none can be verified, the slot is
kept with a 30-minute backoff, an `unknown_check` alert is recorded,
and the process exits 5. It does not silently fall back to a poster.
DEAD/no-candidate exits 3, or 4 when partial deliveries are also
unresolved; only then does the workflow use the poster fallback, and
exit 4 still makes the run non-zero after a successful fallback.

At 23:00 Chicago, the heartbeat checks the scheduled day. Fewer
complete **distinct eligible slots** than expected (duplicate
deliveries for one slot count once; the activation day expects only
slots at/after `go_live_at`) records a `heartbeat` alert and makes
the run non-zero **once per day**. Every past day from go-live /
`last_audit_date + 1` through yesterday is audited the same way.
Alerts print as GitHub `::error` annotations (warnings as
`::warning`) in the run summary, not only in raw logs. **Alert owner
during the pilot: Strider** reads every red run and annotation daily
(after the 23:00 heartbeat and again the next morning), fixes or
escalates with the specific slot/day, and reports to Trang in plain
language; Trang is not the alert reader. Every reconcile run first
drives due deferred/partial deliveries (actual-day cap, dead-hour,
VI cutoff, 23:00 deadline, 60-minute gap) inside the shared total
job budget; over-budget work defers with `resume_at`, and any resume
at/past 23:00 abandons + alerts immediately. Idle cron runs skip
pip/validate and save-state via `reconcile.py --check-due` (pip cache
enabled); manual dispatch always validates, including
`post.py --validate-poster-assets`.

## Selection, cooldown, and repeat windows

Selection is deterministic. It skips disabled entries, unconfirmed
titles, dead videos, Batch-1 frozen songs until after 2026-12-16,
items already delivered/abandoned that scheduled day, and items with a
live partial/deferred delivery. New entries are preferred briefly,
then least-recently completed entries win; ties use `source_order`.

Book exposure is cooled down across poster, Book Reel, and paired
music: the same book does not appear twice in one day or in consecutive
slots, with a three-day gap and at most two exposures per rolling
seven days as ordering tiers. The last two tiers relax only when no
compliant candidate exists, and the exception is logged. Hard
registry/validator rules never relax.

Repeat windows are dynamic by pool size and posting rate, with LRU
ordering. A shrinking pool only narrows the window; it never relaxes
registry, evidence, link, or alive-check rules. Current examples:

- Book posters: 215 eligible at 21 posts/week → 30-day window.
- Book Reels: 9 enabled at 3 Reel slots/week → 14-day window.
- Music windows are computed per language pool and slot rate.

With nine enabled Reels and three Reel slots per week, six Reel posts
are needed per 14-day window, so the pool is large enough for a
**0% structural poster-fallback rate** when checks pass and cooldowns
have a compliant candidate. Fallback should therefore be read as a
failure signal — DEAD/no verified Reel, exhausted compliant pool, or
cooldown pressure — not as expected routine behavior. The weekly
report prints actual versus this expected 0% rate every week;
any fallback is a failure signal to investigate, not an accepted
routine rate.

Round 9 guards: both `post.py` and `video_post.py` mains check the
actual-day cap (`actual_sends_on`, 5 real first-sends per Chicago
date) before creating any new delivery — manual non-test runs
included; `--test-post` is exempt and never counts. A deferred
delivery whose `resume_at` has arrived becomes partial and is sent
through every guard (deadline, dead-hour, actual-day cap,
anti-bunch) even when a manual/main run addresses its slot
directly; excluded work in `drive_existing`/`retry_partials` is
left completely untouched, never converted or sent.

## Delivery ledger and state commits

State is keyed by scheduled Chicago date, slot, kind, and item. Each
delivery records canonical text, hash, scheduled instant, delay,
status, fallback/deferred/lost-recovered flags, attachment status, and
per-destination status, attempts, timestamps, sanitized errors, sent
parts, and message IDs. Discord webhooks are called with `?wait=true`
so the Discord message ID can be recorded; Telegram message IDs are
recorded from API responses.

Preflight requires all three existing secrets and checks them live
before sending anywhere: Telegram `getMe`/`getChat` and Discord webhook
GET. A dead credential fails before partial retries burn attempts. No
secret is printed or stored in state; sender errors are sanitized.

A run first retries missing destinations/parts of partial deliveries.
`attempt_delivery()` inspects each sender signature once and caches it;
there is no TypeError re-call fallback that could double-send. An
internal sender `TypeError` is recorded as a failure for that
destination.

State is saved atomically after attempts. On real runs,
`AUTO_POSTER_COMMIT_STATE=1` makes persist commit state after each
successful send (dry-run/idle/non-main runs get `0` and the
save-state step is skipped); a push reject rebases and retries once,
local commits ahead of upstream are pushed even on a clean tree, and
any commit still unpushed at job end fails the run with an `::error`
annotation. Commit time draws from the total job budget. Legacy `posted` /
`videos_posted` are still appended on completed deliveries for rollback
memory.

## Measurement, pilot, and frequency decisions

Phase 1 is a **seven-day pilot**. There is no leftover 14-day gate.
At pilot day 7, the weekly report decides whether GitHub scheduling is
good enough or the external scheduler is required. Move earlier if a
trigger fires: median delay over two hours, at least one lost slot in
the week, at least two bunching incidents under 45 minutes, dead-hour
share over 20%, completion under 95%, or the Vietnamese slot repeatedly
landing in ICT dead hours.

Phase 2 keeps the same five audience-window Chicago times; only the
trigger changes. Owner, tool, and deadline are decided (round 10),
not left open: **owner Strider; tool a Cloudflare Workers Cron
Trigger** (same Cloudflare account that hosts kalannestudio.com)
firing the workflow on the same Chicago slot times; **built and
dry-run-verified by pilot day 5**, two days before the day-7 verdict,
so a fired trigger never waits on construction. The phase-2 build
must route the external dispatch through the same reconcile/due-slot
logic as the schedule path (not manual-slot semantics) and is not
claimed ready until that wiring is tested; the only Trang touch it
may need is entering a token/secret herself if Cloudflare/GitHub
requires one — no secret ever goes through chat or this build. If no
trigger fires in the pilot week, the day-7 verdict explicitly accepts
continued GitHub `7,22,37,52` scheduling with its observed delay
risk, and the Cloudflare trigger stays built-but-off as the standing
fallback.

`weekly_report.py` reads only the ledger and prints a markdown report:

```bash
python weekly_report.py --state state.json \
  --week-start 2026-12-14 --days 7 \
  --utm-csv utm.csv \
  --utm-source "Cloudflare Web Analytics" \
  --utm-export-owner Strider \
  --telegram-followers-start N --telegram-followers-end N \
  --telegram-views-per-post-start N --telegram-views-per-post-end N \
  --discord-followers-start N --discord-followers-end N \
  --discord-views-per-post-start N --discord-views-per-post-end N \
  --youtube-views-start N --youtube-views-end N \
  --youtube-subs-start N --youtube-subs-end N \
  --youtube-source "YouTube Studio Analytics"
```

`--utm-csv` takes an analytics export with `utm_content,sessions`
columns and reports sessions/post by slot and by book (unmatched
content listed). The analytics tool is decided (round 10):
**Cloudflare Web Analytics** on kalannestudio.com is the source of
record, and **Strider exports the CSV every Monday** for the pilot
week just finished, always passing
`--utm-source "Cloudflare Web Analytics" --utm-export-owner Strider`.
**UTM provenance is required** (round 8): UTM numbers without
provenance do not drive a frequency verdict. Before the pilot starts,
the baseline gate below must include one real test export proving the
tool can split sessions by `utm_content`; if it cannot, that is a
blocker to resolve before day 1, never a silent gap in the 30-session
gate. **The pilot measures sessions to book pages only** until the
Stripe gate below closes — no revenue claim before then. YouTube
channel views/subscribers are recorded weekly as manual start→end
snapshots with `--youtube-source` provenance (round 10), because
pulling audience to the channel is half the goal and UTM alone cannot
see it. Followers/views are **split per
platform** (Telegram followers, Discord members, views per platform —
never merged); fatigue needs follower/member loss plus views/post
down over 40% on the same platform to propose a Trang-approved
reduction; one bad signal means watch another period; below 30 UTM
sessions measurement extends regardless.

It reports per-slot completion, fallback, lost-recovered, delay
median/p90, actual send-time range/median in CST and ICT, minimum gaps,
bunching, dead-hour share, Reel fallback rate, expected-versus-recorded
slots, and threshold verdicts. Test deliveries are excluded and
counted as excluded. Two verdict definitions were corrected in round
10: the lost-slot trigger counts **truly lost slots from
`state.lost_slots`** in the window (≥1/week is the red flag;
lost-recovered is reported separately and never fires it), and
bunching counts **events** — consecutive deliveries whose first sends
land under 45 minutes apart — so one bunched pair arriving on both
platforms is one incident, not two; per-platform bunching counts stay
as reference only.

The primary measurement is **UTM sessions per post**. Frequency
reduction is a proposal for Trang to approve, never automatic. Do not
decide frequency from UTM data until there are at least **30 UTM
sessions**; below that, extend measurement. The prewritten cut order
is:

1. **5 → 4**: drop slot 5, the last book slot at 17:07.
2. **4 → 2**: one book/Reel post and one music post, alternating
   EN/VI music.

Any approved reduction keeps the both-links and specific-link rules.

### Money-measurement gate — revenue is not measurable yet

Evidence: `UTM_CHECKOUT_CHECK_2026-12-13.md`, checked 2026-12-13.
The book page retains UTM parameters, but the buy button into Stripe
checkout loses all UTM parameters and carries no
`client_reference_id`. Revenue attribution is therefore currently
broken.

Before anyone claims revenue is measurable, the website must pass
`utm_content` into Stripe `client_reference_id` (for payment links,
via `?client_reference_id=`) and the resulting checkout/payment record
must be verified to retain it. Until then, pilot measurement is only
to book-page visits/sessions, not purchases or revenue. Canonical URL
behavior also remains unverified from the rendered view and must be
checked on the website before canonical-based reporting is trusted.

## Dry-runs and tests

Local validation and dry-runs:

```bash
cd ~/workspace/kalanne-auto-poster-combine
python3 video_post.py --validate-bank
python3 post.py --slot 2 --validate-content-bank \
  --bank /tmp/content_bank_real.json
python3 post.py --slot 2 --bank /tmp/content_bank_real.json --dry-run
python3 video_post.py --kind music --lang en --slot 3 \
  --dry-run --offline
python3 video_post.py --kind music --lang vi --slot 1 \
  --dry-run --offline
python3 video_post.py --kind book_reel --slot 4 \
  --dry-run --offline
python3 -m unittest discover -s tests
```

Dry-runs print the pick, exact canonical text, and hash. They do not
write state, send messages, or sleep. `--offline` is only for dry-runs;
real posts must pass alive checks and credential preflight.

The test suite uses fake senders and mocked oEmbed/RSS/HTTP. It covers
the link matrix, renderer visible-text equality, evidence-content
mutations, bare-domain/price mutations, checker redirects and title
boundaries, UNKNOWN backoff/alerts, heartbeat, DST-safe due slots,
dead-hour/deadline behavior, dynamic repeat windows, message IDs,
workflow contract, clean-copy deploy validation, and the weekly report
with a sample ledger.

## Pre-enable gates

All are required before the schedule goes live:

1. Five-agent re-score of the built work at Trang's minimum 9.5/10.
2. Trang's GitHub approval for the exact write, requested when she can
   act on it before it expires. Stamp `go_live_at` in `state.json` at
   the deploy/enable moment: midday deploy owes only later slots,
   after-23:00 deploy starts with the next full day.
3. Baseline recorded: Telegram/Discord followers or members, median
   views/reactions per post where visible, actual posting hours and
   delay distribution, book-page UTM sessions, YouTube channel
   views/subscribers (with source), and one real Cloudflare Web
   Analytics test export proving sessions split by `utm_content`
   (Strider exports weekly thereafter, every Monday).
4. Clean-copy validation and full tests pass in the target checkout.
5. Workflow dry-runs for book, EN music, VI music, and Book Reel read
   correctly, with specific links and identical visible text.
6. Four `--test-post` caption types verified on both platforms:
   poster, Book Reel, paired music, unmapped music. Check visible
   text, link order, preview behavior, and attachment/`none_local`.
7. Three existing secrets confirmed live by preflight. No new secret.
8. One real manual slot from `main`; verify both platform posts,
   message IDs, and committed `state.json`.
9. First-week monitoring assigned to Strider (alert owner): read red
   runs, `::error`/`::warning` annotations, alerts,
   `dead_videos`, partial/deferred/abandoned deliveries, delay,
   fallback rate, and heartbeat daily.
10. Website money gate understood: pilot measures book-page sessions
    only until Stripe `client_reference_id` carries `utm_content`.
    External-scheduler decision recorded: Strider builds the
    Cloudflare Workers Cron Trigger dispatch by pilot day 5 (before
    the day-7 verdict), or the day-7 verdict explicitly accepts
    continued GitHub scheduling.

## Remaining risks

- GitHub `7,22,37,52` scheduling can still be delayed or queued. The
  reconciler, same-day deadline, dead-hour guard, VI cutoff, caps,
  and heartbeat make delay visible and bounded, but they cannot create
  a post at/after 23:00 or recover yesterday's slot.
- State commits from inside a run plus the save-state step can still
  conflict if a human pushes `state.json` mid-run. Concurrency prevents
  run-versus-run overlap, not human-versus-run overlap.
- oEmbed author matching assumes `@leinguyenpei` / the known channel
  ID. A handle change can make videos UNKNOWN/DEAD until the bank and
  checker are updated.
- New songs, Reels, books, and pairings require manual evidence-backed
  bank/registry updates. RSS discovery alone never enables a post.
- Four Book Reels remain disabled pending context evidence, and one
  names no book. Enabling them without evidence would violate the
  specific-link rule.
- Calgary has no verified hook source yet; round-8 decision recorded
  in the bank: enabled, bare title-only caption, no invented hook.
- Poster rendering depends on the target repo's `poster.py`,
  requirements, assets, and cover availability. `poster.py` /
  `requirements.txt` missing **at the target** is a validation
  problem, not a warning (round 8). Cover downloads accept only
  active-registry slugs and a final URL still on
  `www.kalannestudio.com/covers/<slug>.webp`. Render failure still
  degrades to text-only and records that fact; it does not block.
- Forty-eight real content-bank items are not registry-book posters and
  twelve are held lottery/gambling-book items, so they do not enter
  book rotation. Giving them a future slot requires a specific
  destination rule first.
- Five posts a day and both links in every post remain Trang's
  decisions against external-agent fatigue concerns. The seven-day
  pilot, UTM-session threshold, and Trang-approved cut order are the
  measurement settlement; the build does not reduce frequency itself.
