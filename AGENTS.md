# Repository instructions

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
