# Scoring terms (lookup, do not judge)

Copy this file to `private/data/scoring_terms.md` and fill it from the candidate's verified record. It is the shared vocabulary every scorer reads, so two scorers reading the same posting reach the same marks. It is OPTIONAL and is deliberately not copied by `bootstrap.py`: create it when more than one scorer is working the same instance, or when a re-score of the same postings disagrees with itself (`framework/skills/match-gap-scoring.md` says how to measure that).

**Every mark comes from the candidate's verified record, never from a scorer's guess.** Where the record is silent the mark is `missed` with the evidence "not in record". That makes the record's gaps the table's gaps: when the owner says they have done something the table calls missed, fix the RECORD first (the experience summary), then the table. A fact absent from the record is scored as missed forever.

The terms below are placeholders showing the format. Replace them; add no real figures to the framework copy.

## 1. How to use

1. Find the requirement in section 2 by term or alias and use its mark: `met` is `+`, `adjacent` is `~`, `missed` is `-`.
2. Never override a listed mark. Where the JD asks for depth the table does not give ("expert", "strong", a number of years the candidate lacks, internals, tuning, administration, or the primary responsibility), the listed adjacent mark is `-`; otherwise the listed mark applies as written.
3. Label every item `s:` (a skill) or `b:` (a baseline) by section 3.
4. A term in neither section: make your own call and write the item with its real mark (`+`, `~` or `-`, so the script scores it), add `[?]` after the label in the item text (`+s:[?] NestJS: scored as Node`), and list it with a one-line reason in the record's `unlisted` list so the owner can rule on it and it joins the table. A bare `?` mark is dropped by the script, so never use one.
5. Core work: choose two or three kinds from section 4 only, with shares summing to 100 and the JD phrase that justifies each. A kind outside the menu is allowed only when none fits, and is marked `?`.
6. Gates, remote verdicts, level and manager-word questions: section 5 decides.

## 2. Skill table

Group the rows by area (languages, data, cloud, practices, domain, leadership). One row per term, named without a scorer's notes (no `[?]`, no mark). Separate aliases with commas.

| term | aliases | mark | evidence |
|---|---|---|---|
| (a technology the candidate owns) | (alternate names) | met | (record section, one line) |
| (a technology worked beside, not owned) | | adjacent | (what was done, and what was not) |
| (a technology never used) | | missed | not in record |

## 3. Baseline list

Items that are always `b:` (weighted a fraction of a skill; cannot lift a score alone): plain years, a degree, work authorization, soft skills, a methodology everyone repeats. **Years tied to a named technology, domain or kind of work are a skill.**

## 4. Core-work menu

A fixed list of the kinds of work a posting mostly consists of, each with a one-line definition, the candidate's mark and the evidence. Cluster the kinds from the instance's own scored postings, so the menu covers what actually appears. A scorer picks from it instead of writing free text; the same job then gets the same labels. Include one catch-all (`mixed/other`, marked `?`).

| # | kind | definition | mark | evidence |
|---|---|---|---|---|
| 1 | (a kind of work) | (one line) | met | (one line) |

## 5. Rule cards

Short fixed decisions for the questions scorers answered differently: the entry-level markers, the remote verdict (card tag against the body against the structured field), manager-word false positives (a product name containing "Manager"), the travel and hyperscale thresholds, clearance (sponsorable against active), and how "such as" lists, "or similar" and years shortfalls are marked. Take each from the instance's own skills and note the source.

## 6. Contested

Terms two scorers marked differently, with the proposed resolution and a status: PROPOSED until the owner rules, then OWNER-SET with the date. Never leave a row PROPOSED once scorers have started to rely on it.
