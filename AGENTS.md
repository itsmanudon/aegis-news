# Repository instructions

## Start here (cold start)

- Workspace rules: `stockviz-platform/CLAUDE.md` and `docs/pipeline-board.md` (Aegis rows N*).
- The December 2026 audit: `stockviz-platform/docs/audit/2026-12-audit.md` (branch
  `audit/2026-12-full-audit` until merged) and its Aegis detail `docs/audit/raw/aegis.md`.
  Tracking issue #34; issues are labelled `P0`–`P3`, `audit-2026-12` and a type.
- **State on 21 Dec 2026.** `dev` (1161026) has the India work N1–N3g. Production deploys `main`,
  which is the 16 Nov build, 39 commits behind (#30). The India jobs are not running in production
  (#8). Promoting `dev` to `main` and changing Railway are the owner's steps.
- Gates: `make check` gave ruff, mypy, pytest 624 passed and 77 skipped on 21 Dec. The MinIO and
  Temporal integration suites and E2E were not run (#27).

## Using Aegis as a research input (read before any study)

Aegis is not yet a point-in-time research source. Until these issues close, do not treat its
output as a backtestable signal:

- **Coverage.** The India job keeps 50 items per feed per day, about 5% of NSE filings (#9).
- **Timing.** There is no market-session or "actionable from" time (#10). `published_at` can be
  months older than first sight (#11). Within a daily batch, novelty order is arbitrary (#15).
- **History.** Reanalysis overwrites bundles (#13). Instrument mappings are timeless and
  survivor-only (#14).
- **Accuracy.** Linking, event types and tone are unscored on Indian data (#16; gold set N4 waits on
  the owner). The v1 lexicon sentiment must never be used as a feature (#17).
- **Content.** Filings carry no direction or size. Fetching exchange XBRL needs the owner's decision
  (#12); until then the rule in "Sources" below stands.

## Git workflow

```
main <- dev <- feat/* | fix/* | chore/*
```

- Start every branch from `dev`. Work in batches: one or two features per branch
  when the changes are big, four or five together when they are small.
- When the work is complete, merge the branch into `dev` with a merge commit
  (`git merge --no-ff`). Do not squash, rebase or fast-forward, and do not
  rewrite published history. Do not substitute cherry-picks for branch merges
  unless the user explicitly requests them.
- `dev` is the branch for local testing. `main` is production and receives only
  merges from `dev`, made by the owner. Agents never commit, merge or push to
  `main`. If a `stage` branch is introduced later, the path becomes
  `dev` -> `stage` -> `main`.
- CI runs only for pull requests into `main` and for manual dispatch. Nothing
  runs on `dev` or on feature branches, so run `make check` locally, plus the
  integration suites the change touches, before merging into `dev`.
- Preserve user changes and unique commits during cleanup. Remove obsolete linked
  worktrees only after checking they are clean and their history is retained.
- Keep dependency stores, caches, build outputs and temporary test reports out of Git.
- Never move or recreate existing release tags.

## Sources

- Never scrape linked publisher pages or download media (`aegis/providers/adapters.py`).
  Feed collectors (`aegis/providers/feeds.py`, docs/india-sources.md) request only the URLs
  in `data/feeds/india.json` and their hosts' robots.txt, once per run. Add a feed there,
  with its robots and terms outcome in `note`, never in code.
- If an exchange or publisher refuses plain requests (403, 429, a browser-only session),
  leave the feed off and report it. Do not work around it.
- Tests use recorded fixtures (`tests/fixtures/feeds/`); real network calls happen only in
  an explicit local run.
- Kite data never goes into Aegis. The Indian company list comes from exchange files
  (`scripts/india_instruments.py`, docs/instruments.md).
- A publisher whose terms the owner has not confirmed stays local: list it in
  `aegis/intelligence/hold.py` so the feed leaves it out (docs/feed.md). Only the owner
  takes one off that list.

## graphify

- **graphify** (`~/.Codex/skills/graphify/SKILL.md`) converts input into a knowledge graph.
  Trigger: `/graphify`. When the user types `/graphify`, invoke the skill before
  taking any other action.
