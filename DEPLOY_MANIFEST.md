# Deploy manifest — combined Discord + Telegram + YouTube auto-poster

Local build only. Nothing in this manifest authorizes a push, a pull
request, a merge, or a live post. Deployment still requires the
five-agent re-score at Trang's minimum 9.5/10, Trang's GitHub approval
at the moment of the write, and the operational gates in
`README_COMBINE.md`.

Target repository: `leinguyenpei-eng/kalanne-auto-poster`.

## Copy from this build into the target repository

### Runtime and workflow

- `post.py`
- `video_post.py`
- `reconcile.py`
- `weekly_report.py`
- `.github/workflows/post-daily.yml`

### Data and registries

- `video_bank.json`
- `books_registry.json`
- `poster_assets.json`

### Evidence required by validators

- `BOOK_REEL_MAPPING.md`
- `SONG_EBOOK_MAP.md`
- `BOOK_PAGE_LIVE_CHECK_2026-12-13.md`
- `UTM_CHECKOUT_CHECK_2026-12-13.md`
- `HOOK_QA.md`
- `POSTER_QA.md`
- `EXTERNAL_AGENTS_2026-12-13.md`
- `evidence/lyrics/*.txt` — all 78 lyric evidence files currently in
  the build. Copy the whole directory; do not cherry-pick, because
  `video_bank.json` hook provenance points into it.

### Documentation and tests

- `README_COMBINE.md`
- `DEPLOY_MANIFEST.md`
- `tests/test_combine.py`
- `tests/test_round4.py`
- `tests/test_round5.py`
- `tests/test_weekly_report.py`
- `tests/test_round6.py`
- `tests/test_round7.py`
- `tests/test_round8.py`
- `tests/test_round9.py`
- `tests/test_round10.py`

Do not copy `__pycache__/`, `tests/__pycache__/`, local dry-run state,
or any real secret. This build contains no real
`content_bank.json` and no real `state.json`.

## Keep from the target repository

Do not overwrite or delete these target-repository files during deploy:

- `content_bank.json` — the live poster content bank.
- `state.json` — the live delivery ledger and legacy posting memory.
- `poster.py` — existing poster renderer used by `post.py`.
- `requirements.txt`
- `assets/` and `posters/` if present in the target repository.
- `.auto-poster-heartbeat` if it already exists; the workflow updates
  it. If it does not exist, the save-state step creates it.
- Existing GitHub secrets. The combined flow uses only
  `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL`, and
  `DISCORD_WEBHOOK_URL`; no new secret is introduced. Secret values
  must never be copied into this build, the manifest, state, or logs.

Facebook and Messenger are not part of this flow. Do not add their
secrets or destinations to the combined workflow.

## Clean-copy validation simulation

The clean-copy test `DeployManifestTests.test_clean_copy_validates`
simulates the minimum clean target file set in a temporary directory:

1. Copy `post.py`, `video_post.py`, `reconcile.py`,
   `weekly_report.py`, `video_bank.json`, `books_registry.json`,
   `poster_assets.json`, `BOOK_REEL_MAPPING.md`,
   `SONG_EBOOK_MAP.md`, and the complete `evidence/` directory.
2. Add a minimal repo-owned `content_bank.json` and an empty
   `state.json`, representing files kept from the target repository.
3. Run:

   ```bash
   python video_post.py --validate-bank
   python post.py --slot 2 --validate-content-bank
   python post.py --validate-poster-assets
   ```

All three commands must exit 0. The workflow runs the same
poster-assets validation on every due run. The full local suite is:

```bash
python3 -m unittest discover -s tests
```

Before any real deploy, also run the real-bank validation and dry-runs
described in `README_COMBINE.md`, then the pre-enable gates. A clean
copy validating is necessary, not sufficient, for going live.

## Deploy order

1. Confirm the five-agent re-score and Trang's approval for the exact
   GitHub write.
2. Copy the files listed above into a branch or the approved target
   state, preserving every “keep from target” file. Stamp
   `go_live_at` (and `go_live_date`) in the kept `state.json` at the
   deploy/enable moment — only slots at/after that timestamp exist;
   a midday deploy owes only later slots and an after-23:00 deploy
   starts with the next full day.
3. Run the full test suite and both validators in the target checkout.
4. Run workflow dry-runs first. A real manual dispatch is allowed only
   from `main`.
5. Send the four `--test-post` caption types and verify visible text,
   links, previews, and attachments on Telegram and Discord.
6. Enable the schedule only after baseline, secret preflight, one real
   manual slot, state-commit verification, and first-week monitoring
   are in place.

## Rollback list

Rollback is a code/workflow rollback, not a state rollback.

Restore from the pre-deploy commit in the target repository:

- `post.py`
- `video_post.py`
- `.github/workflows/post-daily.yml`

Delete files added by this build if they did not exist before deploy:

- `reconcile.py`
- `weekly_report.py`
- `video_bank.json`
- `books_registry.json`
- `poster_assets.json`
- `BOOK_REEL_MAPPING.md`
- `SONG_EBOOK_MAP.md`
- `BOOK_PAGE_LIVE_CHECK_2026-12-13.md`
- `UTM_CHECKOUT_CHECK_2026-12-13.md`
- `HOOK_QA.md`
- `POSTER_QA.md`
- `EXTERNAL_AGENTS_2026-12-13.md`
- `evidence/lyrics/*.txt` and the `evidence/` directory if empty
- `README_COMBINE.md`
- `DEPLOY_MANIFEST.md`
- `tests/test_combine.py`
- `tests/test_round4.py`
- `tests/test_round5.py`
- `tests/test_weekly_report.py`
- `tests/test_round6.py`
- `tests/test_round7.py`
- `tests/test_round8.py`
- `tests/test_round9.py`
- `tests/test_round10.py`
- `tests/` if it did not exist before deploy and is empty afterward
- `.auto-poster-heartbeat` only if this build created it and the old
  workflow does not use it

Keep during rollback:

- `content_bank.json`
- `state.json`
- `poster.py`
- `requirements.txt`
- `assets/` and `posters/`
- GitHub secrets

`state.json` needs no rollback: the combined build keeps legacy
`posted` / `videos_posted` updated on completed deliveries, and the old
code ignores the new ledger keys. Do not delete delivery history to
roll back; it is the audit trail and no-repeat memory.

Warning: restoring the old code may restore its old destination and
caption behavior, including Facebook/Messenger behavior if those old
secrets are configured in the target repository. Check that before
re-enabling any old schedule.
