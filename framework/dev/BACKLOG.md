# Backlog — framework work to revisit

The index of framework work that is open, blocked or deferred. Start here when
returning to the framework after a gap; each item says what is left and where
the detail lives. Finished work moves to `CHANGELOG.md`, with the commit.

This file is public. Keep personal data, employers and figures out of it. Private
search work belongs in the instance's own queue, not here.

**Rules**
- An item is added when work is known to be left, not when it is merely possible.
- Each item has an ID, a status (`open`, `blocked`, `deferred`), what is left,
  why it matters, and where the detail lives.
- A `deferred` item states what would reopen it.
- When an item closes, remove it here and add the CHANGELOG entry.

## Open

**F-001 Eval fixtures for the public suite.** Each case under `framework/dev/evals/`
needs a synthetic `files/` fixture (invented posting, profile, record), so the
suite runs with `private/` absent. None of the cases has one. Detail: the
private plan of 2026-12-29, step 4.

**F-002 Repeat runs for the routing evals.** The plan calls for three runs per
query. The distance-50 baseline has one run per case, so the rates have no
spread. Detail: `framework/dev/evals/README.md`.

**F-003 Measure turn 5 and post-compaction across the suite.** Only the
`logs-an-application` case has been run at turn 5 and after `/compact`.

**F-004 Leak scan covers eval graders and cases.** `framework/dev/evals/**`, including
`graders/` and `case.yaml`, must be scanned. Expected outputs can leak private
figures, so the scan has to reach them. Confirm first whether `leak_scan.py`
already walks these paths.

**F-005 Sweep contract fixes.** Four changes from the plan are not marked done:
- `minutes` and `signal` in the sweep return are measured or null, never estimated.
- The main agent allocates the sweep ID before dispatch.
- About one item in ten goes to two scorers, and the two are compared on rank
  placement, not raw score.
- Scorer partitions are interleaved, never grouped by employer.
Check the sweep code before starting; the status of each is unknown.

**F-006 Per-agent token ceilings.** `budget_tokens` in the agent records has no
values. Set them after the first resident payload has been measured.

**F-007 One `fetch` record or two.** One record with a capability flag is the
current lean. Decide when the fetch work is next touched.

**F-008 Scoring formula cap.** `mgmt_fit` is structurally capped: preferred
management items are rarely named, and the `min()` propagates the cap. Settle
the formula before finalising the `score` record.

**F-012 Watch someone else set this up.** `test_new_user.py` proves the first day
runs. It cannot show where a person gets stuck or loses interest. Have one
person who has not seen the kit set it up unaided, and record each place they
stopped.

**F-013 A smaller way in.** A new user meets every skill and board at once. Decide
which few pieces a first week needs and lead with those. Do it after F-012, which
says where the size hurts.

**F-015 Promote the term-review tooling.** The method is public
(`framework/skills/term-review.md`) and the scripts that carry it out exist in one
instance only. Before promoting: the import's quote check is exact apart from capitals
while the method promises a looser match; the queue and worksheet have
no CONTRACT row; an instance can set its own rule for plain years, and the public
scoring method does not say so.

**F-014 Terms links for the other board files.** Eight files under
`framework/skills/boards/` say none is on record. Find each site's current terms
page and add the link, there and in `TERMS_AND_PRIVACY.md`. Several files cover
more than one site.

## Deferred

**F-009 Generated `.claude/` emitter.** Step 7 of the plan: generated agents and
skills under an ignored path. Reopen only if the routing table alone does not
reach the target pass rate at distance 50 (see F-002 and F-003).

**F-010 Portable conformance layer.** Step 8 of the plan: extract the header
contract, linter, emitters and public eval suite into their own repo, with
conformance levels. Reopen after step 5 has numbers across the suite (F-002,
F-003).

**F-011 Caps-density pass on skills.** Emphasis in the skills mostly carries its
reasoning, but when every rule is in capitals the emphasis stops meaning
anything. Reopen when a skill is next rewritten for another reason.
