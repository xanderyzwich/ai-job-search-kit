# Skill: Agent Contracts

**Load when:** dispatching a sub-agent for any part of the search, or writing
the agent prompt that will return to you. Both the coordinator and the agent
read this file.

**See also:** `sweep-pipeline.md` (the flow these contracts serve), `match-gap-scoring.md` (what a scoring agent returns) and `stack-rank-presentation.md`.

> **DEPRECATED AS THE DEFAULT, 2026-11-16: the apply agent (the `apply` contract below).** The owner ran
> the delegated fill-and-stop flow in real use and found it significantly slower
> than applying by hand, and it costs more: a browser-driving agent's time and
> tokens, plus a review pass on the live form, to do what a person does faster
> from the posting. **The default is now human applying.** The coordinator
> presents each role with company, role, comp range and apply link; the human
> applies and reports the resume version and the salary entered; the
> coordinator logs them and never prepares or fills a form. The material below
> stays for an owner who still wants browser-assisted filling, and the rule that
> an agent fills and STOPS, never submits, still holds there. Browser
> delegation for READING (harvest, JD fetch, liveness) is unaffected.

**Pairs with:** the delegation section of `search-apply-ritual.md`, which says
WHY browser work is delegated; this file says what crosses the boundary.

---

## Why a contract and not a conversation

A sub-agent's working context is discarded when it returns. Only its final
message reaches the parent — which is the whole point, and also the whole risk:
anything the agent knew and did not say is gone. A contract is what makes the
return small enough to be worth delegating and complete enough to act on.

**The parent holds decisions and tables. Agents hold pages, text and
screenshots. Disk holds everything in between.** Content that one agent produces
for another goes to a file; the parent passes paths, never payloads.

## The three rules that make returns usable

**1. Demand a literal shape.** End the prompt with `FINAL message: ONLY one
JSON object` followed by the literal object. Tested across eight agents: all
eight complied, with no prose and no code fence. Without it, returns drift into
narrative and the parent has to re-derive what the agent already knew.

**2. Errors come back IN the object, never as prose.** Give every contract an
`error` field and say that a failed item belongs in the result rather than in an
apology. With several agents running, partial failure is the normal case.

**3. Create the output directory before dispatching.** A file-write tool that
does not create parent directories will let every agent do its work and then
fail at the last step — a whole batch lost for one missing `mkdir`.

## Which skills an agent loads

**Role skills are a fixed list. Surface skills are derived from a name.** The
parent hands the agent a surface name; the agent derives the path. Nothing scans
an index to choose.

**The list for each role is its agent record**, `framework/agents/<name>.yml`
plus the instance's `private/agents/<name>.yml` overlay (schema:
`framework/CONTRACT.md`, "Agent records"). The record also fixes the model
class, the effort, how the work is partitioned and what returns. Read both
files before dispatching and hand the agent exactly the skills and `reads`
they name. This file does not repeat the lists.

The deprecated `apply` flow has no record.

**A ROLE INHERITS ITS SKILLS' DEPENDENCIES.** If a skill declares
`Depends on: X`, a role that loads that skill loads X too. This is not
bookkeeping: the scoring skill names an experience record as its verified
backbone *and documents a real under-scoring caused by that record's absence* —
agents marked genuine, already-written-down experience as unmatched because the
evidence pack was short. A load list that names the skill but not its
dependencies rebuilds that exact failure structurally. **Close the list
transitively, or the `Depends on:` header is decoration.** The one exception:
a role that does not judge (ranking) may leave out the DATA files a skill
depends on. It never leaves out a skill.

**Why an instance's overlay adds a query-construction skill to harvest and to no other role:** a board
and a careers site do not share a title vocabulary, so a query narrowed against
the wrong words measures the query rather than the board. That rule is
execution-time knowledge and it has to reach the agent running the sweep, not
only the coordinator choosing the board.

**No file for that surface yet?** That is not an error state — it is the
new-surface evaluation in `board-evaluation.md`, whose deliverable IS that
file.

## Dispatching

- **Skills are resident from the start.** Name the files in the prompt; an agent never searches for them.
- **The coordinator allocates the sweep id and opens the ledger before dispatch.** No agent opens a ledger row: the ledger holds one open sweep while agents run in parallel.
- **Never ask an agent for a number it can only estimate.** `minutes` is measured (`sweep.py` counts it from `start` to `stop`), or it is `null`; `signal` is the coordinator's judgement, never an agent's. A field that permits a guess collects one, and it arrives looking like a measurement.
- **A role whose record lists no skills gets its literal return shape in the prompt.**
- **Let `framework/scripts/score_batches.py plan` make the first-score batches and the overlap sample**; never split those by hand. (Second scores near the bar are few: hand them out yourself, mixed the same way.) It does the next two rules, and each batch file it writes goes to a new agent.
- **Interleave scoring batches.** Never group a batch by employer: one employer's boilerplate requirements would fill it and skew it.
- **Keep an overlap sample.** Give about one posting in ten to a second scorer and compare where each places it in the rank, not the raw scores. Disjoint batches cannot reveal disagreement, or a formula defect several scorers hit at once. `score_batches.py check` does the comparison and fails while a score is missing; `sweep.py end` says so if it was never run. This is on top of the second score for postings near the bar.
- **Keep what outlives the run.** A research file or job description worth keeping moves to `private/data/research/<topic>/`; the run folder gets swept.
- **Split by the record.** `batch_size` and `max_parallel` come from measured runs; a larger batch risks running out of time with work unwritten.

## The contracts

Shapes below are the minimum. Add fields freely; never drop one.

**harvest** — one row per listing seen, plus the sweep's own counts.
```
{ "rows": [ {company, role, url, comp, location, remote, posted, live} ],
  "screened": N, "already_known": null, "minutes": null,
  "capability_delta": "" , "error": "" }
```
`screened` and `already_known` **cannot be recovered later**: the tracker keeps
only survivors. `screened` is the agent's count. `already_known` is the
coordinator's count at the dedup step, so an agent returns `null`.

**When a script did the harvest** (`framework/scripts/ats_harvest.py`, for boards
in the public ATS map), the rows are not returned: they are `harvest.json` on
disk, and each record carries these eight fields under these names, plus the
fields the fetch step needs (`system`, `host`, `board_id`, `site`, `title`,
`job_id`, `query`, `api_url`, `fetch_key`). A search result does not say what a
posting pays or whether it is remote, so `comp` is blank and `remote` and `live`
are `unknown` until the posting is read. `screened` is `totals.screened` in
`harvest_report.json`; `already_known` is the coordinator's count from the dedup
step, which no script does.

**fetch / browser-JD** — a manifest, never the text.
```
{ "written": ["run/<sweep_id>/<id>.txt"], "failed_urls": [], "error": "" }
```
`score_batches.py plan` needs the employer too, so the coordinator writes `private/run/<sweep_id>/postings.csv` from the harvest rows and this manifest, with the columns `id`, `company` and `file`.

For those same boards `framework/scripts/ats_fetch_postings.py` is the fetch: the
files it lists in `private/run/<sweep_id>/fetch_index.json` (each a JSON file in the cache folder, with
the description in `desc`) are `written`, and its `fetch_failures.jsonl` is
`failed_urls`, each entry carrying its `kind` (`gone`, `unfetchable`, `refused`,
`retryable`, or `unmatched` for an `--only` entry no record has) and what to do
about it. A `refused` entry is never fetched again that day, by any tool.

Acquire raw text. **Never use a summarising fetch tool for anything that will be
scored** — a summary erases requirement counts and the signals that expose an
inflated score, and it still reads like a posting, so the substitution is
silent.

**score** — the record goes to disk; only the count returns.
```
{ "scored": N, "records": ["run/<sweep_id>/scores/<id>.json"], "error": "" }
```
The batch file names the folder to write to: `scores/`, or `scores_overlap/` for the overlap sample. The second and third scores of a posting near the bar go to `scores_second/` and `scores_third/`, so no score overwrites another; a sampled posting already has an unseen second score, so use that one. An agent never opens a folder it was not given. Each file is one JSON object, one record.

Each record holds the agent's **judgements, not its arithmetic**: `id`, `company`, `title`, `url`, the labelled item lists (`hard_reqs`, `nice_reqs`, `mgmt_reqs`), the `core_work` items, an optional `unlisted` list (terms the instance's scoring terms file did not cover, each with the scorer's call and a one-line reason), the gate, the pay tier and the flags (`match-gap-scoring.md` says how to write them). The coordinator runs `framework/scripts/fit_score.py` over the records to compute `tech_fit`, `mgmt_fit` and the rank score, so a constant lives in one place and a scorer cannot get a sum wrong.

**rank** — the one artifact the parent actually shows a human.
```
{ "table": [ {rank, score, core, reqs, company, role, pay, flag, section, ads} ], "error": "" }
```
`section` is `main` or `stretch` (a posting whose title holds a `role_criteria.level_stretch_words` entry is ranked in its own section), `ads` is how many near-identical postings the row collapses (1 when none), `core` is the core-work score, and `flag` carries `LEVEL-BELOW` and the other flags.

**apply** — a fill report, and nothing submitted.
```
{ "filled": [{field, value}], "blank": [{field, why}],
  "unanswered_by_profile": [], "needs_foreground": [],
  "req_id": "", "jd_divergence": {}, "login_required": false, "error": "" }
```
`needs_foreground` is for fields a DOM-level set cannot drive — typeahead
widgets, comboboxes, file upload. `login_required` returns as a **decision** for
the human ("this one wants an account — worth it?"), never as a silent block.

**process** (runner) — one command, reported as it ended.
```
{ "exit_code": N, "log": "private/run/<sweep_id>/<name>.log", "minutes": null, "error": "" }
```
`minutes` is filled only when the runner timed the command itself.

**report** (the three reviewers) — the findings go to the report file; three
sentences naming that file come back. The shape of the report is in each review skill.

**assessment** (term-assess) — proposals only; the owner decides.
```
{ "proposals": [ {"term": "", "quote": "", "source": "file:line", "mark": "", "core_kind": ""} ], "error": "" }
```

## What an agent must never do

- **Submit anything.** The agent fills and stops; the human reviews on the live
  form and submits. Delegation costs the review nothing, because the review was
  never happening in the transcript.
- **Choose what to apply to.** The parent presents; the human picks.
- **Edit a skill file.** A capability change returns as `capability_delta` data.
  Writing it into the right file is a separate job for a context that knows the
  repository's standards — not an agent mid-sweep, and not a coordinator in the
  middle of getting applications out.
- **Return content the parent did not ask for.** If it is large, write it and
  return the path.

## Write as you go

A long harvest that returns everything at the end loses everything if the agent
dies near the end. One file per item, as it lands, means a crash costs one item.
