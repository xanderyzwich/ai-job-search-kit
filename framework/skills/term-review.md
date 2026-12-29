# Skill: Term Review

**Load when:** a scorer meets a requirement term that the shared terms table does not list, or when an instance's owner is reviewing pending terms (new skills, aliases, baseline items) before they are applied to scoring.

**Pairs with:** `match-gap-scoring.md` (the scorer that raises unlisted terms), `framework/templates/scoring_terms.md` (the shape of the table), and `framework-audits.md` (the review that follows any change to this method).

---

## The rule

A term is decided by a **known table match first**, a **record check second**, and the **owner's confirmation last**. Nothing becomes a mark in the scoring table without the owner's confirmation. A mark the record supports also needs a quoted line that the record check can find.

## Step 1 — Table lookup

Match the scorer's item against the table by term name and by aliases, longest name first. A match takes the table's mark and cites the table row. No agent reads the record for a matched item.

- A match is a **hit**. Record the term name in the scorer's output.
- **Depth override:** where the posting asks for depth (expert, internals, administration, primary responsibility), a listed adjacent mark becomes `-`. This is the rule in `framework/templates/scoring_terms.md` section 1, item 2, and it applies to a table hit exactly as it does to any other item.
- Two terms that could both match take the longer one. If a near-match is ambiguous, treat the item as unlisted.

## Step 2 — Agent assessment on an unlisted term

An unlisted term goes to an agent (record `framework/agents/term-assess.yml`) with three instructions:

1. Find a line in the candidate's record that supports the item. Quote it **verbatim**, with the file and line number.
2. Propose a mark: `met` (the record shows the work), `adjacent` (related work in a different stack or a partial match, with the difference named), or blank.
3. Propose a core-work kind from the menu only when a posting duty clearly falls under it, otherwise blank.

The agent never sets a ruling, never writes to the table, and never marks `missed` on its own. An absence of record support leaves the mark blank and says "owner decides". Proposals go to a review worksheet, not to the table.

## Step 3 — Owner confirmation

The owner reviews each proposal and decides. The worksheet records the decision in one of two ways:

- **Record-backed:** the owner accepts a proposal whose quote is in the record. The import checks the quote against the record text (normalised for case, punctuation and markdown) and **refuses** a `met` or `adjacent` mark whose quote is absent.
- **Owner ruling:** the owner states a fact the record does not show. It is recorded as a ruling, with the owner's statement as the evidence. A ruling is never inferred from silence.

A refused row is **not** forced through. It returns to the owner as an open question: either the quote is wrong and the record supports a different line, or the owner rules it.

## Step 4 — Apply

Decided rows are written to the table in one group, dated, after a backup of the table and a count check. Names carry no trailing mark words (`Backend services and APIs`, not `Backend services and APIs: met`). Baseline items are written into their own section by hand.

---

## What the owner should expect to see

- Every new row cites its decision: a record line or a ruling.
- A batch of approvals is checked again before it is treated as settled: any quote that does not match is reported, not silently kept.
- Core-kind tags are a separate decision from the mark. A term can be decided met with no core kind.

## Boundaries

- The **table, the queue, the worksheet, the owner's rulings and the record** are instance data. They stay in the private repo. This skill describes the method only.
- The tooling that runs these steps is not yet in `framework/scripts/`. Until it is promoted, an instance runs the steps by hand or with its own copy, and the importer's record check must still be in place.
- Nothing here names a candidate, an employer or a figure. An example term, if one is needed, is generic ("a cloud provider other than the one in the record").
