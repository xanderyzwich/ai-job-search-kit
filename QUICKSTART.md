# Quickstart

A step-by-step walkthrough for setting this up as your own workspace. If
you just want to understand the system, `README.md` and `ARCHITECTURE.md`
cover that. This document is for actually using it.

## What you need first

- **Python 3.10 or newer** and **git**, on Linux, macOS or Windows through WSL.
  It has not been tested on Windows without WSL.
- **Two Python packages**: PyYAML (every session) and python-docx (the resume
  builder). They are listed in `requirements.txt`.
- **An AI assistant that can read and write files and run commands in this
  folder.** It is built and used with Claude Code. Others can read the same
  files but do not get the hooks that keep the skill list in view. The assistant
  has its own cost, which depends on your plan.
- Being comfortable in a terminal. The kit was built for software roles in the
  US, and its job boards and application questions reflect that.

**Read [TERMS_AND_PRIVACY.md](TERMS_AND_PRIVACY.md) before you put your own data
in.** It covers job sites that restrict automated tools, where your information
goes, and what you are responsible for.

You don't have to check these by hand. The setup command does it first, stops
before creating anything if something needed is missing, and prints the command
that fixes it. To run only the check:

```bash
python3 framework/scripts/bootstrap.py --check
```

**The fast path:** steps 1 and 2 below are one command —

```bash
python3 framework/scripts/bootstrap.py
```

Then open your assistant in this folder and say "help me finish setting up". The
remaining steps are already written in `private/data/open_threads.md`, which it
reads first, so it can take you through steps 3 to 7. Once `private/` exists,
`--check` also lists what is still blank.

It creates the whole `private/` layout, copies every template and tool into
place, seeds the empty state files, initializes `private/` as its own git
repository, and never overwrites anything that already exists. If you ran
it, skip to step 3. The manual steps stay documented below because knowing
what the bootstrap did is worth more than having run it.

---

## 1. Set up `private/`

`private/` is gitignored by the root `.gitignore` already. Create the
directory, and if you want real version history for your own data (recommended
once you're actually using this for a search), initialize it as its own
independent git repository:

```bash
mkdir -p private/skills private/data/companies private/data/archive \
         private/scripts private/agents private/feedback private/resume private/temp private/run private/.cache
cd private && git init && cd ..
```

Nothing about the public repo needs to know this happened. See
`ARCHITECTURE.md`, "The three-layer separation," for why it's structured this
way. The `data/` directory is your working state, kept apart from the
methodology in `skills/` — see `framework/CONTRACT.md` for what goes where.

## 2. Copy the templates and tooling in

```bash
python3 framework/scripts/bootstrap.py
```

`private/agents/` starts empty; add an overlay only when your search needs a sub-agent to load something of its own (`framework/CONTRACT.md`, "Agent records").

**That script's `COPIES` list is the authoritative set of files an instance
starts with** — which template lands where, and which scripts get installed.
Read it if you want to do this by hand; do not transcribe it into a second
list here, because a copy of it in this file stood out of date within a day of
the last script being added (it still called them "the three scripts" when
there were five).

Why scripts are copied rather than run from `framework/`: each computes its
paths relative to where it sits. The framework copies stay canonical — **if you
improve one, improve it there.** After you pull a newer kit, or edit one, run
`python3 framework/scripts/bootstrap.py --update`; the daily `open` says when it is
needed, and a copy you changed yourself is left alone. Two scripts are deliberately not
installed and run from `framework/` directly; the installed set is whatever
`COPIES` names.

The session log and the open-threads file have no template: the bootstrap's
`SEEDS` list writes them. `private/data/session_log.md` starts with a header and
grows with use. `private/data/open_threads.md` starts with the list of setup
steps left, which goes away as you finish them.

Two templates aren't copied here on purpose: `company_brief.md` and
`feedback.md` are on-demand shapes, not setup files. Create one from its
template the first time you actually have a company thread to brief or a
piece of feedback to write up — the framework never requires either to exist.

## 3. Fill in `profile.yml`

This part is mechanical. Every field is a fact about you: contact info, your
salary floor, where you won't relocate, what lanes your search runs in (see
`framework/skills/resume-lane-strategy.md` if the lane concept doesn't apply
to your search, one lane is fine, just leave the other's title list empty).
Fill this in first; everything else in the system references it rather than
restating your numbers.

Later, if you sweep large employers' own boards from the public board map
(`framework/skills/ats-board-sweep.md`), two optional lists in this file are
what that sweep drops on (`role_criteria.level_avoid_words`,
`constraints.excluded_employers`), and the search terms come from a file you
write yourself, `private/data/ats_boards/terms.txt`, one term per line (and, for
a board's first sweep, a second hand-written file beside it, `vocab.txt`, the
words the vocabulary pass counts). Nothing creates either file for you and there
is no template: the words are your search.

## 4. Generate `experience_summary.md` — the part that isn't mechanical

This is the one file that can't be filled in quickly. It's the source of
truth every resume, cover letter, and piece of outreach copy has to trace
back to, and the whole point is that it's been stress-tested, not just
self-reported. The full methodology — what to push on, the walk-back
protocol, the overclaim patterns worth hunting specifically — lives in
`framework/skills/verified-experience-interview.md`; load that skill into
the session that does this work. See `ARCHITECTURE.md`, "Source of truth,
not just a reference document," for why this matters. The short version of
how to actually do it:

1. Start from whatever self-description you already have, a resume, a
   LinkedIn About section, notes on your own experience.
2. Go through each claim one at a time and interrogate it, rather than
   transcribe it. For every accomplishment: What exactly did *you* do, versus
   what did a team, a predecessor, or a tool do? What's the actual mechanism
   behind the outcome you're citing, not just the outcome? Is the number
   you're using something you verified, or something that sounds about
   right?
3. Have the assistant push back deliberately. Don't ask it to make your
   experience sound good, ask it to find the soft spot in each claim, the way
   a sharp interviewer would. This only works if you actually want the
   pushback rather than a nicer-sounding version of what you started with.
4. When a claim turns out to be rounder than the truth, write down the
   corrected version, and separately add the original overclaim to the
   "Overclaims to avoid" section. Both matter: the correction fixes today's
   document, the avoid-list stops the original overclaim from quietly
   resurfacing in a session that doesn't have this conversation in context.
5. Treat this as a real conversation, not a form. It took multiple passes,
   real back-and-forth, and a willingness to have something you were proud of
   get walked back once it was actually examined.

**A starter prompt**, if you want something concrete to paste to an
assistant to kick this off:

> I want to build a verified account of my work experience that I'll use as
> the source of truth for my resume and job search materials going forward.
> Here's my current resume/background: [paste it]. Go through each claim
> with me one at a time. For each one, ask what I specifically did versus
> what a team or predecessor did, what the real mechanism behind any result
> was, and whether any number I'm using is something I actually verified.
> Push back if something sounds rounder or more impressive than it probably
> was. I'd rather have an accurate, slightly less flashy account than a
> polished one I can't defend in a follow-up question.

## 5. Fill in the rest of `skills/`, as needed

Not all at once. Copy `framework/skills/resume-lane-strategy.md` (and any
others that apply) into `private/skills/` under the same name, and fill in
the generic pattern with your actual lane assignments and reasoning. Do this
as you need each one, not as a batch, there's no requirement to have all of
`skills/` filled in before you start.

## 6. Point an assistant at the repo

Have it read the root `SESSION_INIT.md` first. That file is a two-stage
bootstrap by design: on a fresh clone it walks the generic checklist, but
once `private/skills/session_init.md` exists (step 2 above put it there),
the root file's only job is finding and loading it — your private
session-init supersedes the generic one from then on, permanently. That
private file has its own checklist folded in (read `profile.yml`, read
`data/open_threads.md` and the top of `data/session_log.md`, read
`experience_summary.md`, and so on), so you never point at each private file
individually. If you use a persistent-context feature (a Claude Project or
similar), the private session-init is the one file to load there directly.
From there a session loads individual `framework/skills/` files only when
the task at hand actually needs them, and ends by running
`python3 private/scripts/daily_log.py close` — one commit per day, no
bookkeeping debt. During the session, checkpoint as often as you like with
`close --mid-day`: it amends the same daily commit but never runs the weekly
review, which only a bare end-of-day `close` should do.

The one part of that private file to fill in is its tool notes: which assistant
and browser tools you use, and anything about your machine a session must know.

## 7. Build your first resume

Fill in `private/resume/resume_content.yml` — every bullet traced to your
`experience_summary.md`, plus the two-layer skills ledger (`skills` tree and
`context_ledger`) that the renderer prints names-only and match/gap reads —
then:

```bash
python3 private/resume/build_resume.py
```

One layout-only renderer, one content file, one docx per lane you defined.
Reordering bullets, changing which bullet leads, or rewording a summary is
an edit to the YAML; the script never changes for a strategy change. If you
prefer a different document pipeline entirely, nothing else in the system
depends on this one — any process that produces a document from the verified
facts works.

## 8. Choose your first job board

Start with one. `framework/skills/board-evaluation.md` says how to judge whether a
board is worth returning to before you search it in earnest, and your assistant
gives you the site's current terms before it reads anything there.
