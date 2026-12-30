# CLAUDE.md — changing the kit itself

**READ BY: an assistant about to change `framework/`, a root document, any skill,
or how a data file is used.** Nothing here is needed to run a job search, and nothing outside this
folder depends on it: the kit works with `framework/dev/` deleted.

If `private/dev/CLAUDE.md` exists, read it too: it holds this owner's own habits.

## Who owes what

`kit.role` in `private/profile.yml` says which one this is; absent means `user`.
`CONTRIBUTING.md` defines the roles.

- **user**: owes the public half nothing. To change the kit for everyone, start at
  `CONTRIBUTING.md`.
- **contributor**: works on a branch of their own fork, passes
  `python3 framework/dev/scripts/run_checks.py`, and describes the problem in the
  pull request. No changelog entry and no reviews.
- **admin**: writes the changelog entry in the same commit as the change, runs the
  three reviews below, and merges.

## Before a change

1. `framework/dev/BACKLOG.md`: is it already known, blocked or deferred?
2. `private/.cache/dev_map.md`, built at every `open` for a contributor or an admin:
   the upkeep skills, scripts and review agents, and the ripple map (what else a
   change touches). Without `private/`, read
   `framework/dev/skills/framework-ripple-map.md` itself.
3. `framework/dev/skills/framework-maintenance.md`: the header contract, what a
   changelog entry owes, where things go.

## Rules

- **Nothing personal in the public half.** Run `git status` and read it before any
  `git add`; do not assume `.gitignore` caught a new file or file type. Then run
  `python3 framework/dev/scripts/leak_scan.py`. It cannot know every name, and it
  skips `CHANGELOG.md`, so read that by eye.
- **`private/X` adds to `framework/X`, and `private/dev/X` adds to
  `framework/dev/X`.**
- **Nothing outside a `dev/` folder depends on anything inside one.** The lint
  checks `framework/` for it; the few files allowed to point here are its `POINTERS`.
- **Admin: after any change to the framework, a skill, or how a data file is used,
  run the three review agents** (standards, ripple, dogfood) in parallel, per
  `framework/dev/skills/framework-audits.md`, and fix what they confirm in the same
  batch: commit first, then review, then amend the fixes in (unpushed only).
- **An installed script has two copies.** Edit the one in `framework/scripts/`,
  then run `python3 framework/scripts/bootstrap.py --update`.
- **When an item closes,** update the backlog in the same commit.

## What is here

| folder | holds |
|---|---|
| `skills/` | how to change the kit, the ripple map, the review method |
| `agents/` | the records for the review agents |
| `scripts/` | the checks (`run_checks.py` runs them all), the upkeep index, the daily hook, the routing-eval runner |
| `tests/` | the tests, run by `run_checks.py`, which also runs `private/dev/tests/` |
| `evals/` | routing cases: does a session load the right skill |
