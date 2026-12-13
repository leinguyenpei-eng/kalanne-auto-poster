# External 5-agent consultation — 2026-12-13

Question asked identically to ChatGPT, Claude, Grok, Perplexity, Gemini
(Continue with email, leinguyenpei@gmail.com): score the Discord/Telegram
combine design — 5 posts/day identical, Book–EN–Book/Book Reel–VI–Book,
every post links YouTube channel + book website, specific book page links,
specific Short links, verified song→book pairing only, BOOKS/MUSIC labels,
no prices/hashtags/buy-now.

## Gemini — 5.5/10
Already signed in as Alexia Le. Praised clean brand split, deep links,
quiet discipline, library fallback. Main criticism: 5 identical posts/day
on chat platforms causes mute/rate-limit fatigue; forcing both links in
every post dilutes the main CTA; manual mapping can rot; Discord/Telegram
contexts differ. Mandatory changes it proposed: cut direct posting to
1–2/day or digest+highlights; 1 main link + conditional secondary link;
pre-flight validation (slug/short_id, HTTP 200, 24h dedupe); platform-
specific templates (Telegram short, Discord embed/forum).
Note: frequency and both-links rules are Trang's direct decisions; treat
Gemini's pushback as a risk to measure, not an automatic override.

## Perplexity — 7/10
Praised specific links, verified pairing, book/music split, alternating
rhythm, quiet tone. Risks: identical posts on both platforms, 5/day mute
risk with books 3/5 outweighing music, caption-language mismatch, two
links diluting main action, dead links, content repetition, vague library
fallback. Mandatory: pre-post link check; verified pairing table with
date/verifier; caption language follows song/book language; same book/song
not repeated within 14 days; main link first, channel/site last; slight
platform differentiation or staggered times; log every post. Would start
at 3/day. Caption samples match our structure (main link, book, channel).

## ChatGPT — 8.8/10
Sub-scores: brand 9.5, Books/Music split 9.8, link accuracy 9.5,
follower experience 8.0, long-term marketing 7.5. Strongly endorses
specific deep links, verified-only pairing, quiet tone, 5-slot rhythm.
Risks: 5/day fatigue, identical platform text, footer length with 3
links, wrong-context pairing, no QC. Mandatory: one topic per post,
brand label, deep link never homepage, VERIFIED-only pairing table,
pre-publish link check incl. destination title, dedupe + click tracking.
Keep 5/day but vary opening style per slot; same core content, platform
formatting may differ slightly; short fixed footer. Editorial/Quiet
Luxury captions with emotional hook line before links.

## Claude — 7/10 (initial design)
Praised deep links, no prices, no hashtags, BOOKS/MUSIC split, 3:2 rhythm,
verified-only pairing. Risks: dead links unnoticed, identical text renders
differently (Discord embed per link, Telegram first-link preview),
repetition 35/week, pairing source scattered, GitHub cron delay/skip +
60-day public-repo schedule disable, slot-3 fallback undefined + video size
limits, no neutral verb CTA. Mandatory: pre-post link check, single
pairings file verified:true, platform display split (Telegram
link_preview_options.url = main link; Discord wrap secondary links in <…>
to suppress embeds; main → secondary → channel last), 10–14 day no-repeat
per book/song, slot key YYYY-MM-DD-slotN + state commit, slot-3 fallback
rule, caption ≤ ~600 chars. Optional per-platform UTM. Caption samples
with emotional hook line + neutral verbs (Listen/Read the opening).
Note: most mandatory items already implemented in v3/v4; preview-suppression
formatting and caption length cap to fold into v4.

## Claude heavy review — 8.2/10 (revised design)
Silent failure is the killer. Serious: link matrix as single validator
contract (note: Claude's matrix omitted the Reel Short link — keep Short
first for Reels per Trang specificity); define "identical" as reader-visible
text identical, platform renderers separate (Telegram HTML escape, Discord
markdown escape); Discord flags:4 suppress embeds + attachment carries
visual, Telegram link_preview_options main link; validator PASS/DEAD/
UNKNOWN (403/429/5xx = UNKNOWN retry+alert, never DEAD) + 23:00 heartbeat
alert if <5 posts; soft-404 guard final slug + og:title/H1 normalized,
oEmbed author + video_id. High: song registry too; */15 cron computing
Chicago slots via zoneinfo (DST-safe), recovery same-day only, 23:00 cutoff,
no posts incl. recovery 00:00–06:00; per-(date,slot,platform) state +
message_id, Discord ?wait=true, commit state after each send; dynamic
no-repeat window by pool size + LRU, never relax registry; hook bank with
source/approver/date, no runtime generation; measurement: reduction is a
proposal to Trang not automatic, primary metric UTM sessions/post, decide
only with ≥30 UTM sessions, predefine slot cut order; UTM standard params
only on kalannestudio links, verify analytics reads query, canonical link
without query, dedupe URLs ignoring query.

## Claude Stripe attribution — self-score 8.6/10
client_reference_id is the path (UTM alone does not reach Checkout
Session). Encoding v1_<source>_<medium>_<content>_<ts36>, sanitized parts,
regex-validated client-side because Stripe silently drops bad values.
Last-touch UTM wins, 7-day localStorage, no UTM = link byte-identical,
TAG_DIRECT optional off. Document-level click delegation rewrites every
buy.stripe.com anchor, idempotent via searchParams.set, restores href
after 2s/pageshow. Revenue reconciliation via webhook + Stripe API.
Not 9.5 until code runs on real site + one real purchase proves path.
Full verbatim answer saved in agent output file referenced in handoff.

## Grok — 7.5/10 (2026-12-13, after Google phone approval)
Chat: https://grok.com/c/d27a78fb-a0c9-4af4-ba36-37ff60ac9a39?rid=9b9c15a8-1562-446a-95fd-08a42be0dc36
Praised specific links, BOOKS/MUSIC labels, no prices/hashtags/sales pressure, five-slot rhythm. Risks: five identical posts/day mute/leave risk after 7–10 days, always two links feels marketing/long, forced pairing, repetition without caption rotation. Mandatory: 3–4 caption variants, Book Reel exact book never library fallback when known, unmapped music Short+library only, reduce frequency or light days, short mobile captions. Said fixing identical-auto + two-links could reach 8.5–9. Frequency/both-links are Trang decisions; handled via pilot measurement, caption variants and exact links already in round 10.
