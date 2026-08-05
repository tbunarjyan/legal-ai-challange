# What is actually in the eight documents

Read before designing anything. Every number here was measured with the code in
this repository, not estimated. Reproduce with `lps learn all --no-cache` and
`lps template show <id>`.

---

## 1. Shape of the corpus

| | Dismissal protection suits | Claims for damages |
|---|---|---|
| documents | 5 | 3 |
| lines of body text | 314 | 224 |
| lines per document | 60-65 | 73-77 |
| sections per document | 10 | 11 |
| header fields | `Case No.`, `Court`, `Date Filed` in all 8 | same |

They are strikingly uniform in length. That is a property of a curated sample and
not of real filings, and it is worth saying out loud: the parser and the aligner
would both meet harder cases in production, which is why the parser refuses
anything it cannot segment rather than guessing.

## 2. Sections, and the one that does not agree

Section presence across the corpus, by normalised heading:

| section | dismissal suits | damages claims |
|---|---|---|
| plaintiff, defendant, statement of claim | 5/5 | 3/3 |
| factual background, legal grounds, relief sought | 5/5 | 3/3 |
| supporting evidence, documents attached, conclusion | 5/5 | 3/3 |
| damages claimed | - | 3/3 |
| **witness list** | **4/5** | **2/3** |
| **expert witnesses** | **1/5** | **1/3** |

Those last two rows are the same section under two names. Every document has a
witness section; one document in each corpus calls it `Expert Witnesses`. Aligning
on titles yields two half-supported sections, and a template built from that would
either drop the witness list from a minority of cases or duplicate it.

This is the single most instructive fact in the corpus, and it is what the
annotator agent exists for. Both headings carry the role `witnesses`, alignment
merges them, and the learned template has one `witness_list` section with 5/5
support and two title variants (4/5 and 1/5). Verified in `tests/test_pipeline.py`.

## 3. What varies inside a section

Support distribution of the learned elements shows how much of a filing is
genuinely shared:

**Dismissal suits (5 documents)**

| element kind | 5/5 | 4/5 | 3/5 | 2/5 | 1/5 |
|---|---|---|---|---|---|
| fixed text | 7 | - | 4 | 3 | 5 |
| slot lines | 13 | 4 | 3 | 2 | - |
| drafting gaps | 11 | 2 | 2 | 2 | 9 |

**Damages claims (3 documents)**

| element kind | 3/3 | 2/3 | 1/3 |
|---|---|---|---|
| fixed text | 3 | 3 | 6 |
| slot lines | 17 | 9 | - |
| drafting gaps | 17 | 3 | 4 |

Two design consequences follow directly.

**Support has to be first-class, not a footnote.** An element in 1 of 5 documents
is not the firm's standard wording. Elements with majority support render by
default; the rest are kept as `optional` - visible in the template as evidence of
variation, switched on per case. Without this the damages claim would render six
statutory headings that only one filing ever used.

**Locking requires unanimity.** A span is only locked, meaning byte-equality is
asserted after rendering, if every document contains it: 7 spans in the dismissal
template, 3 in the damages template. Template QA unlocks anything that fails that
test and flags it for review.

## 4. Values, and which of them are really values

Masking party fields, dates and money across the corpus produces 19 candidate
variables for dismissal suits and 26 for damages claims. Only 16 and 14 of those
are asked for on the intake form. The gap is the interesting part.

**Money in the damages claims is not intake.** The damages section states its own
arithmetic: item lines, then a subtotal, then a total over the subtotals.
Induction correctly finds those subtotal lines shared across all three filings,
but treating their amounts as form fields would ask a lawyer to type four figures
the document already implies, and to keep them consistent by hand. So
`subtotal_amount`, `subtotal_amount_2`, `subtotal_amount_3` and `total_damages`
are marked computed. The renderer adds them up, the relief section reuses the same
total rather than a second typed number, and `money_subtotals` reads the finished
text back and checks the sums independently - a bug in the ledger surfaces as a
validation blocker, not as a wrong figure in a filing.

**One arithmetic relation holds across the dismissal corpus.** Severance equals
six times monthly salary. Four filings satisfy it, one does not - that filing
settles differently. So it is emitted as `derivation` with severity `warning`, not
`blocker`: the intake pre-fills the derived figure, a lawyer may override it, and
the mismatch travels with the document instead of stopping it. An invariant that
the corpus itself violates once must not be a blocker.

**Dates have a consistent order.** Verified across every document before being
emitted:

- dismissal: `contract_date -> hire_date -> notice_date -> termination_date -> salary_continuation_start -> date_filed`
- damages: `contract_date -> deadline_date -> interest_start_date -> date_filed`

## 5. Statutes

The corpus cites 8 distinct statutes in dismissal suits (`§ 1 KSchG`,
`§ 1 Abs. 3 KSchG`, `§ 102 BetrVG`, `§ 622 BGB`, and the acts themselves) and 5 in
damages claims (`§ 280 BGB`, `§ 286 BGB`, `§ 434 BGB`, `§ 634 BGB`, `BGB`).

Statutes are deliberately never masked during induction. A masked citation cannot
be locked, and a citation that cannot be locked is a hallucination waiting to
happen. The whitelist built from these lists is a blocking check: a generated
document citing anything outside it is stopped. The evaluation seeds exactly that
defect (`§ 823 ZPO`) and confirms the check catches it.

## 6. List lengths the firm keeps constant

Where every document agrees on the length of a list, that length becomes a checked
invariant, scoped to its section:

| list | dismissal | damages |
|---|---|---|
| lettered exhibits in `documents_attached` | 6 | 6 |
| numbered items in `factual_background` | 3 | 3 |
| numbered items in `relief_sought` | 3 | - |
| numbered items in `legal_grounds` | - | 3 |
| numbered items in `damages_claimed` | - | 3 |
| numbered witnesses | 3 | 3 |

Scoping matters: the exhibit pattern also matches numbered headings elsewhere in
the document, so counting over the whole text counts the wrong lines. Each count
uses the rendered provenance to look only at its own section. These are warnings
rather than blockers - a case with five exhibits is not wrong, it is unusual, and
the lawyer should be told rather than blocked.

## 7. How much of a filing can a template legitimately be?

Mean coverage - the share of source lines the template reproduces literally - is
**49%** for dismissal suits and **38%** for damages claims.

That number should not be read as an accuracy score. The remainder is not
failure: it is the account of what happened to this particular client, which
*should* be written per case. The evaluation exists to separate the two
interpretations, and `docs/evaluation.md` reports what it found.
