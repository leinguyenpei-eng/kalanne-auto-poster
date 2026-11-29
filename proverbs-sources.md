# Proverb sources — where the bank's sayings come from

NHAT's rule (2026-11-28): do **not** write Vietnamese proverbs from
memory. **Extract** them verbatim from public sources — the way a
tear-off paper calendar (lịch xé / lịch bloc) prints one saying per
sheet, with its meaning written out — then translate them into clear
English. That is what makes the supply unlimited: the sayings already
exist by the thousands; we only collect, translate, and match each one
to the book whose theme it fits.

## Sources used (all read verbatim, 2026-11-28)

| Short code | Source | What was taken | URL |
|---|---|---|---|
| DMX | dienmayxanh.com — "100 câu ca dao tục ngữ nói về triết lý cuộc sống hay nhất" | 79 new proverbs (the numbered 1–100 list, minus the 21 already in the bank) | https://www.dienmayxanh.com/kinh-nghiem-hay/100-cau-ca-dao-tuc-ngu-noi-ve-triet-ly-cuoc-song-1603647 |
| RD | rdsic.edu.vn — "Tục ngữ ý chí nghị lực: 20 câu chia 3 nhóm, có giải nghĩa" | 11 willpower proverbs | https://rdsic.edu.vn/blog/blog-2/tuc-ngu-y-chi-nghi-luc-vi-cb.html |
| LIB | lib.vn — "Ca Dao Tục Ngữ Việt Nam" (thuvienso.net collection, PDF preview) | 4 proverbs from the "C" section excerpt | https://lib.vn/upload/library/670516/preview/ca-dao-tuc-ngu-viet-nam-1-670516.pdf |
| LICH | xem.com.vn/lich-xua — "Lịch xưa: tờ lịch bloc âm dương hôm nay" | 1 daily calendar proverb ("Được mùa lúa, úa mùa cau") | https://xem.com.vn/lich-xua/ |
| CK | ckconitsha.com — "Tổng hợp 100 câu ca dao tục ngữ việt nam" | 10 proverbs | https://www.ckconitsha.com/vn/tong-hop-100-cau-ca-dao-tuc-ngu-viet-nam-phan-anh-doi-song-dan-gian/ |
| XD | xaydungso.vn — "Các Câu Tục Ngữ Và Ý Nghĩa Của Chúng" | 2 proverbs | https://xaydungso.vn/blog/gioi-thieu-tat-ca-cac-cau-tuc-ngu-truyen-thong-cua-dan-toc-viet-nam-vi-cb.html |

Total extracted in revision 3: **107 new proverbs (k162–k268)**, on top of
the 68 already in the bank from revision 2 — **175 proverbs in total**.

## How each item is recorded (traceability)

Every proverb item in `content_bank.json` carries:

- `text` — the English translation (the mantra), the benefit line, the
  book title in parentheses, "First chapters free", the exact book link,
  then a final line: `Vietnamese proverb: "…"` (the Vietnamese original).
- `poster_text` — the English translation alone (the quote on the poster).
- `source` — the source short code + the Vietnamese original + the
  English translation, e.g. `VI: "Lửa thử vàng, gian nan thử sức" — EN:
  "Fire tests gold. Hardship tests strength." Adapted to The Resilience
  Equation.`
- `attribution` — always `"Vietnamese proverb"`. A named Vietnamese
  figure's saying may carry their name **only** if verified verbatim
  from a reliable source — none is used, so no named figure appears.

## Rules for adding more

1. **Read it verbatim first.** Copy the saying exactly as the source
   prints it. If you cannot read it verbatim from a source, skip it —
   never reconstruct a proverb from memory.
2. **Translate, don't transliterate.** The English line must read as a
   clear mantra on its own (a direction, a mindset, a strong idea), not
   as a word-for-word gloss. Note where a translation is adapted rather
   than literal (e.g. "Bắt cá hai tay" → "Two hands chasing two fish
   catch neither.").
3. **Match the book.** Pick the book whose theme the saying fits
   (patience → The Resilience Equation, money → Quietly Rich, speech →
   The Geyser Effect / Think Like a Stoic, family/roots → The Mindset
   You Inherited, risk → The Last Thirty-Four Seconds, etc.).
4. **No duplicates.** Check the new Vietnamese original against the
   `VI: "…"` strings already in the bank (the validator in
   `/tmp/validate_bank3.py` fails on duplicates).
5. **Keep the disclaimers.** A proverb assigned to Burned Out and Still
   Standing needs a medical disclaimer ("Not a diagnosis." / "A
   companion, not medical advice."); one assigned to The Winning
   Illusion or Cracking the Baccarat Code needs "No guaranteed
   winnings."
6. **Keep the format.** New ids continue from the last one (k269+ are
   digest/poll items; next proverb id is k276). Slots rotate 1–5.

## Where to find more (next extractions)

- **xem.com.vn/lich-xua** — one new calendar proverb every day; check
  back daily and add the new sheet's saying (the page keeps the same
  layout: big date, lunar date, one ca dao/tục ngữ).
- **lib.vn PDF** — the full "Ca Dao Tục Ngữ Việt Nam" collection runs
  A–Z; the excerpt read so far only covered the "C" section. The direct
  download is Cloudflare-blocked; use the browser fetcher
  (`browser.open` on the PDF URL) to read further sections.
- **superkids.edu.vn** — "100+ câu ca dao tục ngữ nói về triết lý cuộc
  sống" (same 100-item list family as DMX, different selection):
  https://superkids.edu.vn/cau-ca-dao-tuc-ngu-noi-ve-a46552.html
- **EdT365 Vietnamese Proverbs** (app) — a pocket anthology of folk
  verse, proverbs, idioms and poems with English glosses and
  explanations; useful as a cross-check for translations, not as a
  scrape source.
- **Lịch Vạn Niên apps** (App Store) — advertise "10,000+ câu danh
  ngôn, ca dao tục ngữ" per day view; the same tear-off-calendar idea
  in app form.
- Any new source must be added to the table above with its URL and the
  date it was read, and every saying taken from it must cite that
  source code in its `source` field.
