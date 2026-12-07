# Skill: Stack-Rank Presentation

**Load when:** presenting scored roles to the owner — after a sweep, or any time they ask what there is to apply to, even with no sweep running.

**Pairs with:** `sweep-pipeline.md` (where the rows come from) and `match-gap-scoring.md` (what the numbers mean).

---

## What a row carries

One row per role, with the fields the owner acts on first and never missing. They map onto the fixed columns in the next section:

1. **Company and title**, as the employer states them. Level and lane ride in the Title cell when they are not obvious from it (for example "Senior, manager lane").
2. **Comp range as posted** (the Comp column), saying whether it is base, bonus-inclusive, zone-banded or blank. Blank says "not posted", never a guess.
3. **Posting link:** the employer's own application page wherever known. An aggregator's listing URL is only the listing; if the aggregator routes the application through its own form, name that in the Caveat cell and prefer the employer's board.
4. **A one-line caveat** (remote unconfirmed, vague JD, prior application at that employer, possible duplicate requisition, liveness unconfirmed, the requirement and preference ratios where they explain a surprising score).

Scores and the actual missed requirements (quoted) ride on the row after those. **The number is the least useful part**: "two missed management requirements, both performance machinery, on a team of 4-6" tells the owner what the screen will be about; "75" does not.

## Table format — two deliveries, fixed columns, a caveat column that is required

A stack rank goes out two ways: as a table in the reply, and as a file the client can render in a side panel, so it can sit beside the owner's browser tabs while they work through the links.

**Columns, in this order:** `# | Score | Company | Title | Comp | Resume | Posting link | Caveat`. The Resume column names the resume variant the lane calls for (the instance's lane settings say which); the Comp column follows the comp rule above.

**The caveat column is required, not optional, and the reason is mechanical.** The desktop app offers its expand button and side-scroll view only when a table is wide enough to overflow. Measured in use (provisional; the exact width may differ by client): a table without caveats (about 150 characters per row) stayed narrow and the expand view never appeared, while caveats that brought rows to about 210 characters or more triggered it. Write the real one-line caveat for every row (it is also the most useful field after the link); never pad a caveat to reach a width. Check the columns and the caveat column before sending either delivery.

## Ordering

- Default order: strictly by the rank score (`min()` of the scores present: `tech_fit`, `mgmt_fit` and the core-work score, as `fit_score.py` computes it), ties marked "=" instead of an invented order. **A table never mixes scales** (`backlog.py`'s list is a to-do list sorted by date, not a rank, and marks a row on the newer scale). A row scored the older way (no `s:`/`b:` labels in `hard_reqs`) is ranked against its own kind and its own bar, not beside a labelled row. **If `profile.yml` states an ordering rule for a lane (for example that comp decides), that rule governs that lane's ordering**; the score then breaks ties.
- **The no-preference allowance applies to older rows only.** A row scored the older way whose posting named no preferred items is scored out of a lower ceiling: add the allowance in the SORT and mark it on the row (`100+15 NO-PREF`). A labelled row needs none, because an empty preferred list adds exactly nothing to its score.
- Pay tier, alignment and lane ride alongside as tags, never blended into the score.

*Provenance: the no-preference allowance, the flat-decline rule and the caveats below were measured on one sweep and are working practice, not settled law. The liveness check is newer still. Tune them against use.*

## What does not occupy a slot

A row carrying a flag the owner treats as a flat decline (a fired gate, an `entry-level` gate, an explicit crunch trigger) is excluded from the ranked list and listed separately. Rank what can be applied to.

**Collapse one ad into one row.** Postings of one employer with the same title and a near-identical description are one row; name how many requisitions it covers in the Caveat cell. Duplicates otherwise take several slots and push real alternatives out of the shown ten.

## A separate section for stretch levels

If `profile.yml` lists `role_criteria.level_stretch_words`, a posting whose title holds one is scored like any other and shown **in its own section below the main table**, ranked among its own kind. It is not dropped at harvest, and it is not mixed into the main ranking, so the owner sees the data without the level quietly choosing for them. Mark each row with any human already attached to the employer (a recruiter, a referral, a contact), since the owner's rule for these levels (`role_criteria.level_stretch`, in prose) may turn on that. The core-work score is what keeps an organization-scale role low: if the job's real work is setting direction across a large organization, that is a missed or adjacent item and the rank score falls with it.

## How many

Present about ten above the owner's working score bar, not every survivor. The tracker holds all of them, so nothing is lost; `backlog.py` is where the rest live.

## Caveats ride ON the row

Three that would each have misled in a footnote: a band that is total cash including bonus rather than base; an alignment tag that belongs to the parent company rather than the role; a role naming no hands-on duty, which can outrank genuinely hands-on rows under a comp-first ordering.

## Check before presenting

Rows from an old sweep may be dead. Check liveness first where the board allows it, and mark "liveness unconfirmed" where it does not. A role the owner has already applied to, or that is on the closed list, is not presented again.
