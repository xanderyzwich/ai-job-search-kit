# Skill: Match / Gap Scoring

**Load when:** scoring a job description against the candidate, or an agent is told to score a batch for a sweep.

**Pairs with:** `sweep-pipeline.md` and `stack-rank-presentation.md`; the arithmetic is `framework/scripts/fit_score.py`. **The numbers live in `private/profile.yml`** (`base_salary_floor_usd`, `comp_priority_threshold_usd`); read them there and never copy a figure into this file. Gates and calibration specific to one candidate belong in the instance's own scoring skill.

---

## Step 0 — Already decided?

**In a delegated sweep skip this step:** the coordinator already deduped against the tracker at sweep start, and a scoring agent must not load the whole tracker. Run it for a single-posting check. Match the JD against the tracker by `job_url` first, then by normalized company + title. The title key is not unique: read every hit. Any existing status stops the scoring; return the company, title, status and the row's `notes` verbatim — that is usually the actual answer.

## Step 1 — Pay tier, and stop early if it is Bad

Judge by the range TOP, never the bottom.
- **Priority** — top at or above `comp_priority_threshold_usd`: in scope and flagged Priority on the row (a tag and, where `profile.yml` states an ordering rule, an input to it — never an extra gate).
- **Standard** — top at or above `base_salary_floor_usd` but below the threshold: in scope, judged on fit.
- **Bad** — top below the floor: STOP. Return company, title, tier "Bad", one-line reason. Score nothing else; it never enters a stack rank. A pay exception is a deliberate owner override, not a scoring outcome.
- **Unknown** — comp not disclosed: proceed, except for an entry-level posting (step 1b). A strong result everywhere else is itself the signal to find the real number.

## Step 1b — The entry-level gate

A posting that states an entry marker is gated `entry-level` and not scored further, **unless its posted band clears `base_salary_floor_usd`**. **This is a documented exception to the rule above that an undisclosed band proceeds** (the CONTRACT's gate register lists it): a role that says it is entry level and shows no band that clears the floor is almost always under it, and that is the only reason for the gate. When the band does clear the floor, score the posting normally and flag `LEVEL-BELOW` so the owner decides.

**A marker is explicit text, read in the title or in the posting's own statement of the experience it asks for**, never inferred from a skill list: an experience RANGE that ends at three years or fewer ("0-2 years"; "3+ years" is not a range), the words "entry level", "intern", "junior" or "associate" in the title as a LEVEL (not "Associate Director" or "Associate Principal", which are senior), "graduate" as a program or level ("Graduate Engineer", "new graduate"; not "a graduate degree preferred"), or a title ending in the numeral "I" ("Engineer I", not "Engineer II"). When a marker is doubtful, do not gate: score it and say so in the flags.

**Years are never scored as a gap in either direction.** A posting that asks five years and one that asks ten can be the same job, so the distance between the candidate's years and the posting's is not a signal. A required number of years is one baseline item (below). The one place years decide anything is the entry marker above.

## Steps 2-3 — Judge the items; do not compute

List every requirement the JD names (not preferred) as one item each, and mark it `+` met or `-` missed against the candidate's record, applying documented reframes only where the JD is not rigid about the literal technology. **Label every item** `s:` or `b:`:

- **`s:` a skill** — a named technology, system, domain or kind of work. **Years tied to a domain or technology ("5 years of payments") are a skill.**
- **`b:` a baseline** — plain years of experience, a degree, work authorization, or a soft skill ("communicates well", "team player", "passion for quality"). Nearly every candidate meets these and nearly every posting repeats them, so one cannot lift a score by itself.

```
+s:Java services: 12 yrs | -s:Kubernetes: none | +b:BS or equivalent | +b:communicates well
```

Do the same for the items the JD frames as preferred: **one item each, labelled, in `nice_reqs`**, not a count. A posting that names no preferred items leaves the cell empty, which adds nothing to the score and takes nothing away. A second set the posting has (management duties) goes in `mgmt_reqs` the same way. A set the posting does not ask about is empty, never a failing score.

## Step 4 — The numbers come from a script

**Do not do the arithmetic.** The scorer returns the items and the core-work judgement below; the coordinator runs `framework/scripts/fit_score.py` over the records once the score agents return and before the rank step, which computes `tech_fit`, `mgmt_fit`, the core score and the rank score. The formula, its constants and its reasons are written once, in that script's docstring, and nowhere else; do not restate a number here. In outline:

- the required score is the weighted match rate with a few imaginary items at the pooled match rate added to every list, so **a short list cannot reach the top** and a long one barely feels the prior;
- a baseline item weighs a fraction of a skill's weight, so **boilerplate cannot lift a score**;
- the preferred items adjust the score up or down around the pooled preferred rate, so **an empty preferred list adds nothing** and **one preferred match cannot cover several missed requirements**;
- the score of a row is the minimum over the sets it has (required with its preferred adjustment, management, core work). The bar is `fit_score.BAR`.

**These scores are on a different scale from the older `tech_fit = hard + 0.5 × nice`**, and are not comparable with it; the labels in `hard_reqs` are how a reader tells which scale a row is on. Rows scored the old way are not rescored. The constants are defaults set on one candidate's history: measure the pooled match rates again on the instance's own itemized rows before trusting them, and change them in `fit_score.py` only.

## Step 4b — What the job mostly is (core work)

A requirement list can match while the job is another kind of work. From the description's duties and responsibilities (not its requirements list), name the **two or three kinds of work the job mostly consists of**, as concrete work and not as skills ("building Java services behind payment APIs", "configuring a content platform"). Give each a share of the job in percent (they sum to 100) and mark it:

- `met` — the candidate has done this work;
- `adjacent` — close enough to transfer, per the instance's lane definitions;
- `missed` — a different kind of work.

Write them as `share:mark:work` items in `core_work`, with the evidence (an employer and what was done) in the agent's record. **Look for the missed ones before marking a skill missed**: check the candidate's whole verified record, not only the skills ledgers. A second independent judgement of the same posting can differ, so a small gap between two roles is noise and a large one is not. One agent per posting that holds the whole description should do steps 2 to 4b; two agents splitting the judgements read it twice.

**Write the result to the tracker columns**, not only the row's note: `tech_fit`, `mgmt_fit`, `hard_reqs`, `mgmt_reqs`, `nice_reqs` and `core_work`. The `*_reqs` columns hold the items themselves, pipe-delimited and labelled, not counts. A score that exists only in prose cannot be queried.

## Step 5 — Alignment

A lookup against the candidate's alignment register, matched by business practice rather than only by name. Good, bad or neutral. A rating only, unless the candidate has declared a specific employer excluded.

## Step 6 — Flags

Location and remote clarity (read the employer's own work-arrangement sentence; a multi-city posting proves nothing about remote), lane fit.

## Evidence, agents and the working bar

- **The evidence set is the candidate's whole verified record** (`experience_summary.md` and the resume ledgers), not only the skills ledgers. A requirement met by verified work is matched even if no ledger names the technology.
- **Rating agents are text-only:** they read the JD file from `temp/<sweep_id>/` and return the row; they do not browse.
- **The working-bar floor lives downstream** (in `backlog.py`'s admission floor), not in the scorer. Score honestly; let the threshold act later.

## Gates are not gaps

A gate is a property of systems the candidate has or has not operated (for example a scale class or a clearance), not a learnable technology, so no reframe applies. Gates are declared in the instance and stop a role outright; gaps lower a score. Keep them in separate registers.

## What to return (one tight row, not a cover letter)

Company and exact title · pay tier with a one-line reason · gate, if one fired · the labelled item lists (required, preferred, management) · the core-work items with their evidence · alignment tag · flags · one-line recommendation. Not the computed scores: the coordinator adds those with `fit_score.py`. If a vague JD made the items hard to name, say so on the row.
