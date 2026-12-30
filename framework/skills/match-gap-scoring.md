# Skill: Match / Gap Scoring

**Load when:** scoring a job description against the candidate, or an agent is told to score a batch for a sweep.

**Pairs with:** `sweep-pipeline.md` and `stack-rank-presentation.md`; the arithmetic is `framework/scripts/fit_score.py`; the shared vocabulary is the instance's `data/scoring_terms.md` where it has one (the shape is `framework/templates/scoring_terms.md`). **The numbers live in `private/profile.yml`** (`base_salary_floor_usd`, `comp_priority_threshold_usd`); read them there and never copy a figure into this file. Gates and calibration specific to one candidate belong in the instance's own scoring skill.

---

## Step 0 — Already decided?

**In a delegated sweep skip this step:** the coordinator already deduped against the seen store and the tracker at sweep start, and a scoring agent must not load the whole tracker. Run it for a single-posting check. Match the JD against the tracker by `job_url` first, then by normalized company + title. The title key is not unique: read every hit. Any existing status stops the scoring; return the company, title, status and the row's `notes` verbatim — that is usually the actual answer.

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

## Step 2a — Look the terms up before judging them

**If the instance has a scoring terms file, read it first and look every requirement up in it.** A listed term takes the listed mark; scorers do not re-argue it from the JD's wording. This exists because independent scorers reading the same posting disagreed by a wide margin when each judged every term for itself, and a shared table of terms and kinds of work removed most of that disagreement. A term the table does not list takes the scorer's own call with its real mark (`+`, `~` or `-`, so the script scores it), `[?]` after the label in the item text, and a one-line reason in the record's `unlisted` list; the coordinator takes those to the owner so they join the table. The file also holds the baseline list, the core-work menu and the rule cards (sections after the skill table), which the later steps point to. **The table is only as good as the verified record behind it:** a fact the candidate has but the record lacks is scored as missed in every posting, so when the owner names something the table calls missed, correct the record first.

**Measure it before trusting it, and again after the owner has ruled on a batch of its contested terms.** Draw a random sample of about thirty postings that already have two independent scores (the tracker's score columns and the sweep's score files show which), score each again with the table by two or three scorers who have not seen the earlier scores, and compare the mean absolute difference in rank score between scorers with the same statistic before the table. Do not retest only the postings that disagreed: they would narrow on any re-score, and the improvement would be the table's credit by accident. Two scorers can agree and both be wrong, so agreement measures noise, not accuracy; the owner's review of the missed rows is the accuracy check.

## Steps 2-3 — Judge the items; do not compute

List every requirement the JD names (not preferred) as one item each, and mark it `+` met, `~` adjacent or `-` missed against the candidate's record, applying documented reframes only where the JD is not rigid about the literal technology. **Adjacent** is close enough to transfer: a technology worked beside but not owned, or a number of years a little short of the one asked. An adjacent item counts a fraction of a met one (`fit_score.py` holds the fraction). Where the JD asks for depth (an expert, a stated number of years the candidate lacks by a lot, internals, administration, the primary responsibility), an adjacent term is `-`. **Label every item** `s:` or `b:`:

- **`s:` a skill** — a named technology, system, domain or kind of work. **Years tied to a domain or technology ("5 years of payments") are a skill.**
- **`b:` a baseline** — plain years of experience, a degree, work authorization, or a soft skill ("communicates well", "team player", "passion for quality"). Nearly every candidate meets these and nearly every posting repeats them, so one cannot lift a score by itself.

```
+s:Java services: 12 yrs | ~s:Postgres: similar engine | -s:Kubernetes: none | +b:BS or equivalent | +b:communicates well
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

Write them as `share:mark:work` items in `core_work`, with the evidence (an employer and what was done) in the agent's record. **Choose the kinds from the terms file's core-work menu where the instance has one**, quoting the phrase of the description that justifies each; a menu fixed the labels but not the choice of which kinds a posting is mostly made of, and the choice is where independent scorers still disagree most. **So the coordinator, after `fit_score.py` and before the rank is presented, gives every posting whose rank score is within ten points of `fit_score.BAR` or above it to a second scorer who has not seen the first score; where the two core-work scores are more than about fifteen points apart a third scorer decides, and the median of the three is used (the lower of two when no third is run).** The rest of the sweep keeps its single score, apart from an overlap sample: about one posting in ten also goes to a second, unseen scorer, and the coordinator compares where each places it in the rank (`framework/scripts/score_batches.py` draws the sample and makes the comparison). A large gap is reported to the owner as a possible rule or formula defect; it changes no score beyond what the core-work rule above does. **Look for the missed ones before marking a skill missed**: check the candidate's whole verified record, not only the skills ledgers. A second independent judgement of the same posting can differ, so a small gap between two roles is noise and a large one is not. One agent per posting that holds the whole description should do steps 2 to 4b; two agents splitting the judgements read it twice.

**Write the result to the tracker columns**, not only the row's note: `tech_fit`, `mgmt_fit`, `hard_reqs`, `mgmt_reqs`, `nice_reqs` and `core_work`. The `*_reqs` columns hold the items themselves, pipe-delimited and labelled, not counts. A score that exists only in prose cannot be queried.

## Step 5 — Alignment

A lookup against the candidate's alignment register, matched by business practice rather than only by name. Good, bad or neutral. A rating only, unless the candidate has declared a specific employer excluded.

## Step 6 — Flags

Location and remote clarity (read the employer's own work-arrangement sentence; a multi-city posting proves nothing about remote), lane fit.

## Evidence, agents and the working bar

- **The evidence set is the candidate's whole verified record** (`experience_summary.md` and the resume ledgers), not only the skills ledgers. A requirement met by verified work is matched even if no ledger names the technology.
- **Rating agents are text-only:** they read the JD file from `run/<sweep_id>/` and return the row; they do not browse.
- **The working-bar floor lives downstream** (in `backlog.py`'s admission floor), not in the scorer. Score honestly; let the threshold act later.

## Gates are not gaps

A gate is a property of systems the candidate has or has not operated (for example a scale class or a clearance), not a learnable technology, so no reframe applies. Gates are declared in the instance and stop a role outright; gaps lower a score. Keep them in separate registers.

## What to return (one tight row, not a cover letter)

Company and exact title · pay tier with a one-line reason · gate, if one fired · the labelled item lists (required, preferred, management) · the core-work items with their evidence · alignment tag · flags · one-line recommendation. Not the computed scores: the coordinator adds those with `fit_score.py`. If a vague JD made the items hard to name, say so on the row.
