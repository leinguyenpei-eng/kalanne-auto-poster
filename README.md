# Kalanne by Le — Daily Auto-Poster

Five fresh posts a day, like a newsletter, to the Telegram channel and the
Facebook Page (plus the Page-run Messenger group when it is configured).
Short lessons, quotes and branded poster images drawn from the books, so
readers keep coming back, build inner strength, visit the site and buy books.

**Nothing here posts anything on its own.** The code only runs after NHAT
creates the repo, adds the secrets, and enables Actions (steps below).
`--dry-run` prints exactly what would be posted, and posts nothing.

## What it posts, and where

| Destination | What goes there | How |
|---|---|---|
| Telegram CHANNEL [@kalannestudio](https://t.me/kalannestudio) | Same 5 posts/day: text + poster image | Telegram Bot API |
| Facebook Page [Kalanne by Le](https://www.facebook.com/Sheaessencedayspa203) | Same 5 posts/day: text + poster image | Graph API `/photos` |
| Messenger group run by the Page | Same 5 posts/day: text + poster image | Messenger Send API (see below) |

The three destinations always receive **identical** content — same items,
same order, same day. Readers join via Telegram **or** via Messenger,
whichever they prefer.

**Never posted to:** personal profiles, the Telegram Agent Hub group
(NHAT's private 17-agent work room — never promote it to readers),
LinkedIn.

## The 3+1 contact hub

NHAT's contact hub is three daily contact points, plus one for messaging:

1. **Website** — [kalannestudio.com](https://www.kalannestudio.com)
   (18 ebooks, 7 free tools, 10 Journal articles, newsletter)
2. **YouTube** — [@leinguyenpei](https://www.youtube.com/@leinguyenpei)
   (Shorts, music, book clips)
3. **Telegram** — [@kalannestudio](https://t.me/kalannestudio)
   (the CHANNEL — daily lessons, quotes, first chapters free)
4. **+ Facebook Messenger** — the Page-run group chat, a mirror of Telegram
   for readers who prefer Messenger.

Every post carries the three contact points in its footer
(`kalannestudio.com · youtube.com/@leinguyenpei · t.me/kalannestudio`),
and one post a day carries the full Telegram join invitation
("Join our Telegram @kalannestudio — https://t.me/kalannestudio — daily
lessons, quotes and first chapters free").

Every Page should also introduce/link to the Telegram channel wherever
the platform allows it — bio, About section, or a pinned post:

- LinkedIn Company Page, Facebook Page, X, Threads, Bluesky, Instagram,
  Pinterest: add `https://t.me/kalannestudio` to the bio/About, or pin a
  post with the join link.
- The Telegram destination is the **CHANNEL @kalannestudio**
  (https://t.me/kalannestudio), **not** the Agent Hub group.

## What we copied from the model channels

Two channels NHAT sent as models (studied 2026-11-28, read-only):

**Mindset Reading** — Messenger channel "Mindset Growth 📚" (1.4K members;
Page "Mindset Reading", 183K followers). What we copied:

- **Visuals:** off-white/cream paper-texture posters, centered black serif
  text, key words underlined red, small
  handle watermark. Implemented as `poster.py --style mindset`
  (samples 6–7); the Kalanne gold/cream style stays the default.
  (The yellow highlight Mindset Reading uses was removed in v2.3,
  2026-11-29, per NHAT — bold text on cream is enough.)
- **Captions:** one very short sentence (3–7 words) OR a long
  story/biography caption (150–400 words) ending in a lesson + "Share
  this with a friend." Implemented as two caption shapes per item:
  `caption_shape: "short"` (default) or `"story"` (26 hand-written story
  captions, each ending in the item's mantra quote + "Share this with a
  friend."). The caption always relates to the book, so readers want to
  buy it and visit the website.
- **Cadence:** 1–2 posts/day, mostly very early morning; they repeat
  content — repetition is normal for a motivation channel, not a flaw.

**Weekend Build** — Telegram @weekendbuild (5,962 subscribers, "AI
Productivity & Online Business", Đức Lộc). It is **not** a quote
channel — almost every post is a tutorial link-card (16:9 thumbnail,
benefit headline, short caption, link to the full article on
weekendbuild.io), 1–2/week, plus polls, weekly digests ("Tóm tắt tuần")
and giveaways. What we copied is the **funnel**:

- Telegram teaser → free full content on the website → paid group.
  For Kalanne: Telegram/Facebook teaser → **free first chapters**,
  Journal article or free tool on kalannestudio.com → the $9.99 book.
  The free first chapters are the giveaway/lead magnet (like Weekend
  Build's free Claude skill).
- **Numbered lessons, weekly digest, polls:** implemented as 4 weekly
  digest items (type `digest`, one per week, summarising the week's
  books/tools) and 3 poll templates (type `poll`, e.g. "Which book
  should we quote next week?" — options are real book titles; post as a
  Telegram poll via `sendPoll`, not as a photo post).
- **Consistency warning:** Weekend Build has gone quiet — last post
  Nov 14, 0 posts in 14 days, only 2 in the last 30 days. A motivation
  channel lives or dies on showing up every day; bursts followed by
  silence lose members faster than a modest daily rhythm. That is why
  this poster runs 5 small posts a day, every day, instead of batches.

## Content bank — 275 items, grounded only

`content_bank.json` holds 275 items. Each has an id, day-slot (1–5), type
(lesson / quote / tool / journal / element / bundle / newsletter /
community / proverb / verified-quote / digest / poll), text, link, poster
text, `attribution`, `book_title`, `caption_shape` ("short" or "story"),
and source. Every item's text carries a **"What you get:" benefit line**
grounded in the book/tool's real subtitle or description — e.g. The No
You Keep = "a 14-day workbook to stop people-pleasing and keep your no";
Quietly Rich = "simple, unglamorous money decisions that actually
compound"; Sleep Cycle Calculator = "your best wake-up time, worked out
from ~90-minute sleep cycles"; Burnout Check = "nine statements that show
where you stand — steady, strained, or running on empty. Not a
diagnosis." Never an invented promise.

- Items k001–k062 are the 62 verified posts from
  `social-posts-drafts.md` (47) and `social-posts-missing.md` (14) plus
  the Batch 1 intro.
- Items k063–k152 are extra lessons derived **only** from verified site
  facts: book subtitles, page/chapter counts, Journal article points,
  tool descriptions.
- Items k153–k161 are **real quotes** from public-domain thinkers
  (Marcus Aurelius, Epictetus, Seneca, Lao Tzu), each verified verbatim
  against a named translation — see the `source` field of each item for
  the exact citation. Original aphorisms carry **no** personal
  attribution: their poster line is the book title in parentheses.
  Never put words in a real person's mouth.
- **175 items are Vietnamese proverbs/sayings** (tục ngữ, ca dao, popular
  sayings) translated into clear English and adapted to the matching
  book's theme — same idea, same key points, made our own. 68 came from
  revision 2; **107 more (k162–k268) were EXTRACTED verbatim from public
  sources in revision 3** — see `proverbs-sources.md` for the sources and
  the method. Each records the Vietnamese original + the English
  translation in its `source` field (traceable, e.g. `VI: "Lửa thử vàng,
  gian nan thử sức" — EN: "Fire tests gold. Hardship tests strength."`),
  and is attributed **"Vietnamese proverb"**. A named Vietnamese figure's
  saying may carry their name only if verified verbatim from a reliable
  source — none is used here, so no named Vietnamese figure appears.
- **4 weekly digest items (k269–k272)** and **3 poll templates
  (k273–k275)** — see "What we copied from the model channels" above.

Format (NHAT, 2026-11-28) — poster and text post are different:

- **Poster image:** quote (large serif, hero) → famous person's name
  (verified quotes only; "Vietnamese proverb" for proverbs; nothing for
  original aphorisms) → book title in parentheses → `kalannestudio.com`
  → Kalanne logo. **No "Kalanne by Le" text anywhere on the poster** —
  the logo alone carries the brand.
- **Text post:** quote [+ a short context sentence] [+ disclaimer if
  required] (Book Title) "First chapters free" + the exact book link.
  The "First chapters free" hook stays in text posts — it is the buy
  hook and does **not** go on the poster image. Per-type hooks: tools
  use "Free tool — no sign-up." instead; Journal items use "Read the
  article — then the first chapters free."; newsletter items use "Read
  the letter free."; Telegram items use "Join free." Proverb items
  append the Vietnamese original as a final line
  (`Vietnamese proverb: "…"`) so the source is visible to readers.
- Confusing clever lines were rewritten into plain, memorable quotes
  anyone understands at once (e.g. "Saying no is the easy part. Keeping
  it is the book." → "A clear no today saves a hundred resentful yeses
  tomorrow."; "Tired in your body? Start with Earth." → "Rest is not a
  reward. It is where strength begins.").

Style: every item leads with a short quote — one or two sentences,
punchy and memorable, in Alexia Le's calm, honest, literary voice —
like a saying worth remembering. `poster_text` is the quote alone.

Word sharpening (2026-11-29): 16 weak lines were tightened into
memorable lines without changing any fact, claim, or attribution
(k020, k047, k065, k067, k068, k082, k093, k117, k123, k125, k127,
k131, k132, k142, k149, k150 — see the bank's git history for the
old wording). Verified quotes and the 175 verbatim Vietnamese
proverbs were left untouched.

Grounding rules (enforced when the bank was built, keep them for any new
item you add):

- No testimonials, reviews, ratings, sales numbers, "bestseller",
  guaranteed outcomes, medical/financial promises, or invented excerpt
  quotes. Nothing is presented as a quote from a book unless it is
  printed in a verified Journal article.
- Burnout items always carry "not a diagnosis" / "a companion, not
  medical advice".
- Baccarat + Winning Illusion always carry "no guaranteed winnings".
- Hired by Friday always carries "a starting plan — it does not mean
  being paid by Friday".
- Newsletter link is always `https://www.kalannestudio.com/#newsletter`
  — **never** `/newsletter` (it 404s).
- The learning-plateau article slug is
  `learning-plateau-how-to-break-through` — never guess slugs.

Rotation: `post.py` picks 5 items a day with **no repeat within 30
days** (tracked in `state.json`), one per day-slot where possible, and
the 3rd item of the day carries the Telegram join invitation. With 275
items and 5 posts a day, the bank lasts ~55 days before anything repeats.
Items with `caption_shape: "story"` post their story caption instead of
the short text; the poster is the same either way.

## Setup

### 1. Create the GitHub repo (NHAT does this)

Create a **new empty repository on GitHub yourself** (for example
`kalanne-auto-poster`), then upload the contents of this folder
(`content_bank.json`, `poster.py`, `post.py`, `requirements.txt`,
`state.json`, `.github/workflows/post-daily.yml`, this README) to the
**repo root**.

> Why by hand: the Muse GitHub App **cannot create repositories**
> (it gets a 403). Do not attempt it from here — create the empty repo
> on github.com first, then push these files into it.

### 2. Telegram bot (for the channel)

1. In Telegram, open **@BotFather**, send `/newbot`, follow the prompts.
   Copy the **bot token** it gives you.
2. Open the channel **@kalannestudio**, go to channel settings →
   Administrators → Add admin → add your new bot. The bot must be an
   admin or it cannot post to the channel.
3. The channel is a **channel** (`https://t.me/kalannestudio`), not a
   group — do not confuse it with the Agent Hub group, which stays
   private and is never used here.

### 3. Facebook Page token (for the Page + Messenger)

1. Go to Meta's **Graph API Explorer** (developers.facebook.com/tools/explorer),
   pick the app connected to the Kalanne by Le Page (asset id
   `123903207797093`), and generate a **Page access token** with
   `pages_manage_posts` and `pages_read_engagement` permissions.
   (Or generate it in Business Settings → Users → System Users, with the
   same permissions on the Page.)
2. Exchange it for a **long-lived token** (valid ~60 days) and set a
   reminder to refresh it — the poster stops posting when it expires.
3. The **Page ID** is `123903207797093` (facebook.com/Sheaessencedayspa203).

### 4. Add the secrets to the repo

Repo → Settings → Secrets and variables → Actions → New repository secret:

| Secret | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHANNEL` | `@kalannestudio` |
| `FACEBOOK_PAGE_ID` | `123903207797093` |
| `FACEBOOK_PAGE_ACCESS_TOKEN` | Long-lived Page token |
| `MESSENGER_GROUP_THREAD_ID` | Thread id of the Messenger group (optional — see below) |

### 5. Enable Actions

Repo → Actions → enable workflows. The schedule
(`.github/workflows/post-daily.yml`) runs 5 times a day, Chicago
daytime, posting **one item per run** (5 items a day total). You can also
trigger it manually (Actions → "Kalanne daily posts" → Run workflow).

### 6. Dry-run locally first

```bash
python3 -m pip install -r requirements.txt
python3 post.py --dry-run --count 5
```

This prints the 5 items that would post (id, slot, type, link, poster
text, full message, destinations) and posts **nothing**. Check the texts
and links, then run once for real:

```bash
python3 post.py --count 1   # needs the env vars set, see below
```

## Messenger group (mirror of Telegram)

The Messenger destination mirrors Telegram exactly: the same 5 items a
day, same text, same poster image — so readers can join the community
via Telegram **or** via Messenger.

### (a) Create the group first (NHAT / Page admin, in the app)

The code **cannot create the group** — a bot cannot create Messenger
group chats. NHAT (or the Page admin) creates it in the **Messenger
app**:

1. In Messenger, start a new group chat and add the **Page** as a
   participant/admin (the group is "run by the Page").
2. If a bot is used for posting, add the Page's bot/app to the group as
   well.
3. Name the group something readers recognise, e.g.
   "Kalanne by Le — Daily Lessons".

### (b) Find the thread id

The thread id is the group's identifier in Meta's systems. You can find
it in the Page inbox URL when the group thread is open in Meta Business
Suite / the Page inbox, or in the payload of a Send API webhook event
for that thread. Copy the numeric thread id and save it as the repo
secret `MESSENGER_GROUP_THREAD_ID`.

### (c) Daily posting

Once the secret is set, `post.py` sends each day's items to the group
with the same text and poster as Telegram and the Facebook Page. The
group receives the identical 5 posts a day, in the same order.

### (d) If a Messenger group cannot be created — fallback

**Fallback (explicit, not silent):** if the Messenger group cannot be
created or the Send API will not deliver to it, the fallback is a
**Facebook Group linked to the Page** carrying the same content. The
poster does **not** switch to it on its own — the fallback is a manual
decision: create the Facebook Group, link it to the Page, and post the
same daily items there (the same `post.py` output can be reused; the
Facebook Page photo endpoint can target a Group with a Group token).
Do not treat a failed Messenger send as "posted" — the run log marks it
FAILED and the report says so.

**Honest technical note:** Meta documents the Messenger Send API for
1:1 Page conversations. Sending to group threads is often rejected by
the API even with a valid token. `post.py` attempts the documented flow
(attachment upload, then send to the thread id) and reports the exact
API error if it is refused — it never pretends a rejected send worked.
If your group thread is rejected, use the Facebook Group fallback above.

## Files

| File | What it is |
|---|---|
| `content_bank.json` | 275 grounded post items (see above) |
| `proverbs-sources.md` | Where the 175 proverbs were extracted from, and how to grow the bank |
| `assets/logo.png` | Kalanne logo, transparent background (used by the posters; made from logo.jpg) |
| `assets/logo.jpg` | Kalanne logo, original white-background copy (fallback) |
| `poster.py` | PIL poster generator (1200×1200; kalanne gold/cream + mindset paper styles) |
| `post.py` | Daily poster: picks items, renders posters, posts to all 3 destinations |
| `requirements.txt` | `Pillow`, `requests` (only free/open libraries) |
| `state.json` | Posted ids + dates (30-day no-repeat memory; committed back by Actions) |
| `.github/workflows/post-daily.yml` | GitHub Actions, 5 runs/day, Chicago daytime |
| `assets/covers/` | Real book covers (`<slug>.webp`, from kalannestudio.com/covers/) for the poster thumbnails |
| `posters/` | Sample posters (`sample-1..11.jpg`) + generated posters at runtime |

## Posters

`poster.py` renders 1200×1200 JPEGs. **v2 design (2026-11-29):** the
whole content block is one vertically centred group — quote (hero,
bold serif, scaled up for short quotes) → attribution line (real
author, or "Vietnamese proverb", or nothing) → book title in small
caps with letter-spacing → `kalannestudio.com` → Kalanne logo (bigger,
never cropped). A thin **element spine** runs down the left edge,
coloured by the item's book element: Earth warm brown, Water deep
teal-blue, Fire terracotta, Air slate grey, gold for library /
community items. Book items also get a **real cover thumbnail** on
top (from `assets/covers/<slug>.webp`); the cover is adaptive — full
size (200 px) for short quotes, smaller (160/120 px) for longer ones,
and dropped entirely when the quote is long, so the quote never
shrinks below 56 pt and the logo never clips. **No "Kalanne by Le"
text on the poster** — the logo alone is the brand. The logo ships in
the repo at `assets/logo.png` (transparent background; made from
`assets/logo.jpg`, which stays as the fallback); if both are missing,
`poster.py` falls back to `../redesign/logo.jpg` (the workspace layout)
and renders without a logo rather than printing brand text. Pass
`--logo <path>` to point elsewhere.
`post.py` passes the element and cover automatically
(`element_for` / `cover_for`); `poster.py` also accepts
`--element earth|water|fire|air` and `--cover <path|slug>` directly.

**v2.1 (2026-11-29, NHAT's wish):** the cover is now ALWAYS on the
poster — the v2 rule that dropped it for long quotes is reversed. A
white footer card at the bottom holds the real book cover on the left,
`kalannestudio.com` centred, and the Kalanne logo on the right (swap
with `--strip cover-right`); the quote block sits above the card and
never shrinks below 56 pt. The logo's white background blends into the
white card, so the white-box artifact is gone (the logo file is
untouched). Non-book items (tools, newsletter, library, digest, poll,
element) get the same card with logo + website and no cover.

**v2.2 (2026-11-29, NHAT: no white card — one background only):** the
white footer card is REMOVED entirely. The strip (cover left,
`kalannestudio.com` centred, logo right) sits directly on the cream
background `#f7f1e6` — a single background, no second colour anywhere;
the cover keeps a thin gold outline (tested with and without — the
outline wins, it is what separates the cover from the cream). The
white box is fixed properly: `assets/logo.png` is a
transparent-background logo (min-channel alpha + un-multiply + 1 px
alpha erosion; both logo sources were byte-identical), pasted with its
alpha mask on both styles; `logo.jpg` stays untouched as the fallback.
Same 4 quotes as v2.1, for direct comparison.

Two styles:

- **kalanne** (default) — cream background `#f7f1e6`, gold borders,
  brown serif quote.
- **mindset** — Mindset Reading look: cream paper background with a
  faint fibre texture, black bold serif quote, red underline under key
  words (`--underline "word1,word2"`), small `kalannestudio.com`
  watermark at the very bottom centre. (The yellow highlight behind
  the key phrase was removed in v2.3, 2026-11-29, per NHAT; the
  `--highlight` option is accepted but ignored.) Pick it with
  `poster.py --style mindset ...` or `post.py --style mindset`
  (or the `POSTER_STYLE` env var); an item can also set
  `poster_style` in the bank to override per item.

```bash
python3 poster.py --samples                       # 7 sample posters (v1)
python3 poster.py --v2-samples                    # 4 v2 samples (8–11)
python3 poster.py --v21-samples                   # 4 v2.1 samples (12–15)
python3 poster.py --v22-samples                   # 4 v2.2 samples (16–19)
python3 poster.py --v23-samples                   # 4 v2.3 samples (20–23)
python3 poster.py --text "Some books find you." --out posters/x.jpg
python3 poster.py --text "Fire tests gold. Hardship tests strength." \
    --attribution "Vietnamese proverb" \
    --book-title "The Resilience Equation" --out posters/x.jpg
python3 poster.py --style mindset --text "Fire tests gold. Hardship tests strength." \
    --attribution "Vietnamese proverb" \
    --book-title "The Resilience Equation" \
    --underline "gold" \
    --out posters/x.jpg
```

The 7 samples: 1 "Some books find you." (The Kalanne Library); 2
Vietnamese proverb "Fire tests gold. Hardship tests strength."
(The Resilience Equation); 3 verified Marcus Aurelius quote
(Think Like a Stoic, Live Like One); 4 "A clear no today saves a
hundred resentful yeses tomorrow." (The No You Keep); 5 Vietnamese
proverb "When the mind is at peace, all things are at peace."
(The Four Elements — Air); 6 mindset style, sample 2's quote with
red underline (yellow highlight removed in v2.3); 7 mindset style, sample 5's quote
with red underline (yellow highlight removed in v2.3).

The 4 v2 samples (`--v2-samples`): 8 kalanne v2, short quote, Fire
spine (The No You Keep); 9 kalanne v2, long verified Epictetus quote
(k158, 102 chars), Air spine, spine-only; 10 mindset v2, Vietnamese
proverb, Fire spine, red underline (yellow highlight removed in v2.3); 11 same
quote as 8 with the real The No You Keep cover on top (Fire spine).

The 4 v2.1 samples (`--v21-samples`): 12 kalanne v2.1, NHAT's
favourite No You Keep quote, cover + logo strip (Fire spine); 13
kalanne v2.1, long verified Epictetus quote (k158, 102 chars), Air
spine, cover + logo strip; 14 mindset v2.1, Vietnamese proverb, Fire
spine, cover + logo strip; 15 kalanne v2.1, short Quietly Rich
proverb, Earth spine, cover + logo strip.

The 4 v2.2 samples (`--v22-samples`): same 4 quotes as v2.1, no white
card — 16 No You Keep, Fire spine; 17 Epictetus k158, Air spine; 18
mindset proverb, Fire spine; 19 Quietly Rich, Earth spine.

The 4 v2.3 samples (`--v23-samples`): same 4 quotes, yellow highlight
removed — 20 No You Keep, Fire spine; 21 Epictetus k158, Air spine; 22
mindset proverb, Fire spine, bold text on cream, red underline only; 23
Quietly Rich, Earth spine.

## Troubleshooting

- **"No destination is configured"** — set the env vars / repo secrets.
  Dry-run works without any tokens.
- **Telegram 403 "bot is not a member"** — add the bot as channel admin.
- **Facebook token expired** — regenerate the long-lived Page token and
  update the secret (they last ~60 days).
- **Messenger send FAILED** — read the exact API error in the log; most
  likely Meta refusing group-thread sends (see the fallback above).
- **Same item posted twice** — check `state.json` was committed back by
  the workflow; if a run failed before the commit step, the next run
  may re-pick an item. The 30-day window is enforced from the committed
  state only.
- **Posts look wrong** — run `--dry-run --count 5` and read the printed
  messages before any live run.

## License / notes

Content is Kalanne by Le's own material (site facts + approved drafts).
Do not add invented claims to the bank — see the grounding rules above.
The code uses only free/open libraries (Pillow, requests) and the
official Telegram Bot API + Meta Graph API.

## Discord

The same poster and caption (without the "join our Telegram" line) can go to
the Kalanne Discord server.

1. In Discord, open the server, then **Server Settings > Integrations >
   Webhooks > New Webhook**.
2. Name it `Kalanne auto-poster`, set its channel to **#new-books**, and click
   **Copy Webhook URL**.
3. In GitHub: **Settings > Secrets and variables > Actions > New repository
   secret**, name `DISCORD_WEBHOOK_URL`, paste the URL.

From the next scheduled run, every post also lands in that channel. Remove
the secret to stop. Treat the webhook URL like a password: anyone who has it
can post in the channel.

## Daily video slot

The 19:00 UTC run (1 pm Chicago in winter) shares a YouTube Short instead
of a poster: `video_post.py` reads the channel's public RSS feed
(@leinguyenpei, no API key), picks the newest video not shared in the last
30 days — book promo videos whose description links to kalannestudio.com
first — and posts its title, the buy link and the Shorts link to Telegram and
Discord. Both apps show a playable preview. Facebook is skipped because the
Page already gets these videos as Reels through Metricool. If there is no
video to share, that run posts a normal poster item.
