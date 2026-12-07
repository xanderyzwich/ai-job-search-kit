# Skill: Framework Audits

**Load when:** closing out ANY change to the framework, a skill, or how a data
file is used (dispatch the three review agents), or auditing whether the docs
still match reality — after any split, move or rename.

**Depends on:** `framework-maintenance.md` and `framework-ripple-map.md` (the ripple map says what a change
owes; this says how to check the batch actually paid it).

---

## The post-change review — three agents, every time

**After any change to the framework, to any skill, or to how a data file is
used, run three read-only review agents IN PARALLEL before calling the batch
done.** The owner calls for these after every such change; they are standing
practice, not a favour.

| agent | skill it reads (exact path) | asks |
|---|---|---|
| standards | `framework/skills/reviews/standards.md` | does the change obey the project's declared rules (CLAUDE.md files, CONTRACT, header contract, public/private boundary, changelog)? |
| ripple | `framework/skills/reviews/ripple.md` | did the change pay everything the ripple map says it owes, and what else does it touch that the map does not know? |
| dogfood | `framework/skills/reviews/dogfood.md` | does the instance still follow its own rules, and do any two files now contradict each other? |

**Commit first, then review, then amend.** Commit the primary edits BEFORE
dispatching the agents, so the work between the edits and the review fixes can
never be lost to a clobbered file or a crash, and fold the confirmed fixes into
that commit with an amend. Amend only while the commit is unpushed: run
`git merge-base --is-ancestor HEAD @{u}` immediately before each amend (exit 0
means it is already pushed, so make a new commit instead; local remote refs are
only as fresh as the owner's last fetch, so when unsure treat it as pushed).
Before the first commit run the leak scan, exercise anything executable (the
ripple map's rule stands), and stage only this batch's own files. A batch that
spans both repos is one commit per repo: amend only a repo's own batch commit,
never the private day's `log:` commit that `daily_log.py close` owns (if HEAD is
not the batch commit, make a new commit). The agents then scope to the commit,
not to a dirty working tree: give each one the SHA per repo. Fixes made by amend
are re-checked by the lint, leak and changelog scripts, not by new agents.

**Dispatch.** One agent per row, each given: (1) the exact path of its skill,
(2) the scope as a git range or an explicit file list (public AND private
repos; after the commit above, the commit itself), (3) its OWN report file, `private/temp/review-<date>/standards.md`, `ripple.md` or `dogfood.md` respectively. **No two agents ever write the same file**; the agents run concurrently and a shared file would be overwritten or interleaved. Name files,
not directories. The agents run in isolation, so the skill must be enough; do
not paraphrase it into the prompt.

**Then the coordinator:** verifies each finding against the file before acting
(agents are wrong sometimes), fixes in the same batch (an amend of the commit, as above), queues deliberate
deferrals in `private/data/open_threads.md` with a reason, and re-runs
`lint_skills.py`, `leak_scan.py` and the changelog check. Hand-backs are not
the owner's authority; a finding that changes a rule goes to the owner.

**If `leak_scan.py` reports hits, dispatch a fourth read-only agent** that reads `framework/skills/reviews/leak-triage.md` and writes `private/temp/review-<date>/leak-triage.md`. It classifies each hit (common word, technology or vendor, real mention, count without a name, cannot tell) and recommends a change; it never edits, never adds an allow marker and never touches the `STOP` set. The coordinator decides and applies. A vendor that is also an employer gets a line-level marker, never a `STOP` entry.

The three closing audits below are folded into these agents (docs match
reality and wiring: ripple; reader trace: dogfood). Run them by hand only for a
split, move or rename.

---

## The three closing audits

End every maintenance batch by asking, and actually checking:

1. **Do the human-readable docs match reality?** Both READMEs, QUICKSTART,
   both directory trees, CONTRACT — against the actual filesystem.
2. **Is every script wired to its moment?** Named in the task-time skill
   that governs when it runs, and in the always-loaded private map — not
   just in setup docs.
3. **Can every role actually do its job with what it loads?** See below. Run
   this one after any split, move, or rename — it is the only audit here that
   asks about READERS rather than files.

If an audit finds nothing, say so and stop; if it finds something, the fix
belongs in the same batch, not a someday list.

### A zero is not an answer until the check has proved it can fire

**Every check that can report "nothing found" can also report it because the
check is broken, and the two are identical in the output.** On 2026-10-20 that
happened five times in one session, each time reading as good news:

- a shell that **silently declined to split an unquoted list**, so a loop over
  twenty search terms ran once, against the whole string, and found nothing;
- a **glob that matched no files and aborted the loop** before its first
  iteration, printing zeros for every term;
- a **case-sensitive match** against an uppercased heading;
- phrase searches **spanning a line break**, twice, each looking like deleted
  content after a move;
- a name scan whose patterns came only from contact records, which **passed a
  planted real surname** because that person was named in a company brief
  instead.

**So: before believing a clean result, make the same check fire.** Plant what it
hunts for and confirm it is reported, then remove the plant. A scan that has
never produced a positive in your presence has not been tested, it has merely
been run — and the last of those five was found exactly this way, by planting a
real name and watching a "clean" scan sail past it.

**Where a check is permanent, build the control in.** `leak_scan.py` refuses to
print a clean result unless a known-positive probe matched first, and reports
the broken control instead. That is the difference between a check and a
decoration, and it costs four lines.

### Splitting a file safely

A split is the operation where content disappears without anyone noticing,
because nothing errors and the result looks finished.

1. **Account for the lines**, section by section: what left the source should
   equal what arrived, allowing for added headers.
2. **Then check the destination is LIVE.** Line accounting alone is not enough
   and has already failed once: a split's arithmetic balanced perfectly while
   three blocks of real methodology sat in a scratch directory, counted as
   accounted-for because they had moved *somewhere*. **Somewhere is not
   somewhere a reader will ever load.** Grep a distinctive phrase from each
   moved block and confirm it resolves to a file a role actually loads.
3. **Read the seams.** A mechanical split cuts paragraphs in half. Twice in one
   day a boundary rule left an orphaned sentence behind — a dangling "This
   compounds the standing risk…" with its antecedent now in another file. Line
   counts cannot see this; only reading the edges can.
4. **Re-point inbound references in the same batch**, and run the reference
   check. A moved file breaks links silently.
5. **Re-run the leak scan per moved section**, not once at the end. N new files
   is N new chances to put private content in a public one.

### Audit 3 — trace a role, not a file

Audits 1 and 2 ask whether the files are right and whether they are reachable.
Both can pass while a role is unable to work, because neither asks what any
particular reader ends up holding. On 2026-10-06 every structural check passed
— valid headers, resolving references, planned sizes — while **three roles were
missing inputs they could not function without**, including one whose skill
documents a real failure caused by exactly the input that had been left out.

For each role in turn:

1. **Write down what it must DO**, from the flow, in one line. Not what it
   loads — what it produces.
2. **List what it loads**, resolving every path. An input that does not exist
   is the cheap failure and the structural checks already catch it.
3. **Close the list transitively.** For every skill it loads, read that skill's
   `Depends on:` and confirm each name is also in the role's list. This is
   where the 2026-10-06 defect was: a role loaded the scoring skill and none of
   the six things that skill declares it needs.
4. **Ask the judgment question the script cannot:** given ONLY this, could the
   reader produce what step 1 says it must? Read the files and answer honestly.
   The failures look like a rule filed under the wrong reader — present in the
   repo, absent from the one role that performs it.
5. **Check for two documents disagreeing about who does what.** Closing a list
   transitively tends to surface these: one file says the scorer deduplicates,
   the flow says the coordinator does, and following both means an agent
   repeating finished work with hundreds of lines of state it should never have
   loaded.
6. **Record the load size per role.** Not a pass/fail — a cost. A role that is
   expensive for a good reason (honest matching needs the whole verified
   record) is different from one that is expensive by accident.

**Why this is not a script.** The mechanical half — resolve the paths, check
the transitive closure — could be automated, and it would have caught the worst
defect. It is not automated yet because the load lists are prose in a table,
and making them machine-readable means either parsing that prose, which is
fragile, or adding a structured copy, which is a second source of truth about
the same thing. **If those lists ever become structured for another reason,
build the check that day.** Until then the procedure above finds more than the
script would, because step 4 is the half that matters and no parser can do it.
