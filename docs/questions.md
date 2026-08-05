# Three hard questions

The three design questions this system exists to answer: how to detect patterns
across documents that vary wildly in length and rigidity, how to be flexible
without being dangerous, and what to do at the edges. Answered against what this
repository does, with the parts that are designed but not built marked as such.

---

# Question 1: Pattern detection architecture

> Detect both structural patterns (sections, hierarchies, formatting) and semantic
> patterns (legal arguments, clause types, language patterns) across documents that
> range from 2 to 20+ pages, some strictly templated, some free-form.

## The split: structure is code, semantics is a model

The detection pipeline is deliberately layered, cheapest and most reliable first:

| Layer | Technique | Why not the other option |
|---|---|---|
| Segmentation | markdown headings, `**Field:** value` blocks | A model asked to segment a document it can already see the headings of is spending money to be less reliable |
| Section identity | annotator agent assigns a role from a closed enum | `Witness List` and `Expert Witnesses` are the same section. No string metric knows that |
| Line patterning | masking + exact grouping on the masked form | Deterministic, reproducible, free |
| Near-variant merging | difflib ratio at 0.88, slot-bearing lines only | Two attorney names are similar strings and are not the same element |
| Naming and instructions | synthesizer agent | `relief_sought_05__date_1` is a correct name and a useless one |
| Verification | template QA against the sources | The model's claims about the corpus are checked against the corpus |

The general rule: **an LLM is used for judgement, never for bookkeeping.** Counting
support, aligning lines and computing sums are things code does exactly and a model
does approximately.

## Handling vastly different lengths and structures

Three mechanisms, in increasing order of what they cost:

1. **Alignment is by section role, not by document position.** A section can appear
   at index 4 in one filing and index 9 in another, or be absent. Within a section,
   lines are grouped by masked form with occurrence indexes, so length differences
   inside a section become support differences rather than misalignment.
2. **Support drives presence.** Long documents contribute extra elements at low
   support; those become `optional` rather than polluting the default document.
3. **Refuse rather than guess.** The current parser fails loudly on a document it
   cannot segment. For real 20-page PDFs the design is an LLM segmentation fallback
   behind the same `ParsedDoc` contract, called only when the deterministic parser
   finds no headings, and its output treated as one more annotation to be verified
   - not as truth. **Designed, not built.**

## Representation and storage

A pattern is a `Template`: sections, each with ordered content blocks, each block
one of three types with a support count and source references. Stored as JSON in
SQLite, append-only, one row per version.

```python
FixedSpan     text, protection (locked|preferred), presence, support, variants, sources
SlotLine      pattern with {placeholders}, variables, computes (subtotal|total), support
GeneratedSpan instruction, required_inputs, constraints, style_exemplars, support
```

Two properties matter more than the schema itself. Every element carries
**support** (how many documents back it) and **provenance** (which lines of which
documents). That means any element can be traced back to the evidence for it, and
the template review screen can show a lawyer *why* the system believes something is
the firm's standard wording.

## Validating that a detected pattern is meaningful

Four gates, applied in order:

1. **Support threshold.** Majority support to be part of the default document;
   unanimity to be locked.
2. **Template QA re-reads the sources.** Wording no document contains is replaced
   by an observed variant; wrong support counts are corrected and `presence`
   recomputed with them; a locked span that is not in every document is unlocked.
   On this corpus: 8 corrections on the dismissal batch, 9 on the damages batch.
3. **Invariants must be verified before they are emitted.** A date ordering is
   checked across every document first. An arithmetic relation that holds in 4 of 5
   filings becomes a warning, not a blocker.
4. **Leave-one-out.** A pattern that only ever matches the documents it came from
   is measured as such. Held-out line recall: 37% and 22%.

## When a document does not fit

| Situation | Response |
|---|---|
| unparseable | reject with a reason, do not guess a structure |
| annotator fails on it | drop it from consensus, keep learning from the rest |
| a section only it has | learned at low support, marked `optional`, flagged for review |
| it contradicts an invariant | the invariant is downgraded to a warning, not silently dropped |
| 80% similar overall | see Question 3 |

---

# Question 2: Template flexibility vs legal accuracy

> A single word can carry legal weight, yet templates need flexibility.

## Flexible and fixed are different types, not different attitudes

The three block types above are the whole answer. Fixed text is reproduced by the
renderer; values are substituted by code; only `GeneratedSpan` gaps are ever
written by a model, and a drafter can only return text for the gap it was given.

`protection` grades the fixed text:

- **locked** - unanimous in the corpus. Byte-equality is asserted after rendering,
  line by line. On this corpus: 7 locked spans in the dismissal template, 3 in the
  damages template.
- **preferred** - rendered by default, may be dropped by a human, because the
  corpus itself sometimes drops it.

## What actually prevents a model from changing legal language

Not the prompt. Four structural facts:

1. **The renderer owns the document.** Agents return prose for a gap. Nothing an
   agent returns can reach the fixed text, because the fixed text is never in a
   prompt as something to edit.
2. **`locked_spans` verifies after the fact.** Every locked span must appear as its
   own line in the finished document. This is a blocker.
3. **The whole-line comparison closes the qualifier loophole.** Appending
   "(as amended)" to a locked clause leaves the original as a substring; the seeded
   corruption suite found that, and the check now compares complete lines.
4. **Deterministic checks run before the critic and again after any redraft**, so a
   model is never the last word on something decidable.

## Conditional logic

Two levels, both deliberately small:

- **Presence.** `required` renders always; `optional` renders only when the case
  asks for it, by element id. This covers the real case in this corpus: the damages
  claim's statutory groupings differ per filing, so each heading is optional and
  the case file lists the ones that apply.
- **Conditions.** A fixed grammar evaluated against the case facts:
  `field == "value"`, `field != "value"`, `field in ["a", "b"]`. No `eval()`,
  because conditions arrive from learned data and from a UI. Anything outside the
  grammar is refused rather than approximated.

Jurisdiction rules ("this clause only in California") are the same mechanism with
`jurisdiction` as the field. What is missing for a real deployment is a way for a
lawyer to *author* a condition on an element in the review screen; the evaluator
and the schema support it, the UI does not yet. **Partly built.**

## Validating that a generated document is still valid law

It is not validated as law - nothing here practises law. Eight deterministic checks
verify the properties that are decidable, and the rest goes to a lawyer:

| check | severity | what it decides |
|---|---|---|
| `locked_spans` | blocker | locked wording survived byte for byte |
| `required_slots` | blocker | every required value present, no placeholder left |
| `statute_whitelist` | blocker | no statute outside the learned corpus |
| `no_repeated_content` | blocker | no drafted passage restates another, or a template line |
| `date_order` | blocker | the corpus's date ordering holds |
| `money_subtotals` | blocker | items, subtotals and total agree in the finished text |
| `derivation` | warning | a derived amount matches its formula |
| `item_count` | warning | a list the firm keeps at a fixed length still is |

Blockers escalate the document with reasons. Warnings travel with it. Nothing is
filed either way.

A blocker that can name the span at fault buys one redraft first: the drafter is
told what its text did wrong and gets the same single retry it would have got from
the critic. Only `no_repeated_content` can currently attribute a failure that way -
a missing intake value is nobody's drafting error.

## The lawyer's role

Three mandatory points, one optional:

1. **Template approval.** A learned template is a draft until a named person
   approves it. `approved_by` is stored on the version.
2. **Every document is reviewed.** The generate flow ends in `AWAITING_REVIEW`
   unconditionally. A clean document is escalated with nothing attached.
3. **Amendments need evidence or authority.** An edit to fixed wording becomes a
   *proposed* amendment. It folds into a new template version at support 2, or when
   a partner forces it explicitly. Either way the new version is a draft that needs
   approval again.
4. **Optionally, pinning.** Exhibit lists and itemised figures come from the case
   file, so the intake can supply text verbatim (`block:<element_id>`) or drop an
   element (`block:<element_id>: omit`). Pinned text is never shown to the critic:
   it is not the model's to review.

---

# Question 3: Edge cases and ambiguity

> Documents with inconsistencies, errors, ambiguity, and scenarios not seen before.

## A document 80% similar to a known pattern

This is the normal case, not the edge case, and the answer is that similarity is
never a single number. Each element is judged separately:

- shared lines join existing groups and raise their support;
- the 20% that differs becomes low-support elements, marked `optional`, kept as
  evidence rather than discarded;
- a section with a new role appears at low support and is flagged for review;
- if the annotator cannot assign a role at all, that is recorded on the document.

The result is a template that has *learned* the variation instead of averaging it
away. What the system does **not** do yet is decide that a batch contains two
different document types and split it. Every filing in a learn run is assumed to
be the same type. Detecting a bimodal batch is a clustering step before annotation.
**Designed, not built.**

## Errors and inconsistencies in the source documents

The system's stance is that source documents are evidence, not truth.

- **The corpus contradicts itself and is allowed to.** Severance is six times
  monthly salary in four of five filings. The fifth settles differently. The
  relation is emitted as a warning-level derivation, so the exception does not
  become a rule and does not block a filing.
- **Support counts are re-derived, not believed.** Template QA counts occurrences in
  the source text and corrects what the synthesiser claimed.
- **Unsourced wording is refused.** If the synthesiser produces a line no document
  contains, it is replaced by an observed variant, or flagged and unlocked.
- **Anomalies are recorded per document** by the annotator, carried out of the run
  on `LearnResult.source_anomalies`, counted on the `ANNOTATE` stage and listed on
  the learn screen rather than smoothed away. They are reported, never acted on:
  an oddity in a firm's own filing is a question for a lawyer, not something the
  template should quietly correct. The offline provider reports none on this
  corpus, which is the right answer for it — these eight filings are clean.

## When a case needs research beyond the corpus

The honest answer is that the system detects the boundary and stops, rather than
reasoning past it:

- **A statute outside the whitelist is a blocker.** If a new case genuinely needs
  `§ 823 BGB` and the corpus has never cited it, the document is stopped and a
  lawyer decides. That is the correct failure: the alternative is a system that
  invents citations, which is the single worst failure mode available in this
  domain.
- **A value the intake does not have stays visible** as `{placeholder}` and fails
  `required_slots`.
- **A gap the drafter could not fill** renders
  `[DRAFTING FAILED — attorney to complete this section]`.

No retrieval, no precedent search, no case-law reasoning. Those are a different
system, and pretending otherwise in a legal tool would be dishonest.

## Confidence and uncertainty

Confidence here is a count, not a model score, because a count can be shown to a
lawyer and defended:

| signal | source | where it is used |
|---|---|---|
| `support: 4/5` | how many documents contain the element | presence, locking, template review |
| `presence` | derived from support | whether it renders by default |
| `protection` | unanimity | whether byte-equality is asserted |
| `needs_review` | QA disagreement, split variants | the review screen, where a named person settles it |
| `attempts`, `cache_hit`, `ok` | the contract layer | run trace and the Runs page |
| held-out recall | evaluation | whether the template generalises at all |

Deliberately absent: a percentage confidence from a model about its own output.
Self-reported confidence is not calibrated and would give a lawyer a number they
cannot check.

## Graceful degradation

Degradation is decided per stage, by what that stage's output is for:

| failure | behaviour |
|---|---|
| annotator fails on one document | drop it from consensus, learn from N-1, record it |
| fewer than 2 usable documents | abort: one document is a copy, not a pattern |
| synthesiser fails | abort: nothing to name or instruct with |
| drafter fails on one gap | visible marker in the document, escalate |
| critic fails | escalate with "this draft is unreviewed by QA" |
| budget exceeded | halt, keep the partial artifact and the trace |
| contract never satisfied | raise, with the last raw reply stored for debugging |

The pattern throughout: **a visible hole beats a plausible invention.**

## Human in the loop

Five specific places, all of them structural rather than advisory:

1. **Template approval**, by name, before a template is used.
2. **Element-level review flags** for anything QA disagreed with, and a wording
   choice where the filings disagreed with each other: each observed wording is
   shown diffed against the one in the template, with the documents that wrote it
   that way, and the pick is recorded against the person who made it.
3. **Optional clause selection** per case, by a lawyer, not by a model.
4. **Pinning and omitting**, so the parts that come from the case file come from
   the case file.
5. **Mandatory document review**, with edits attributed back to the element that
   produced each line, and amendments gated behind repeated support or explicit
   authority.

The last one is the feedback loop, and its design constraint is that one lawyer's
edit on one document must never silently rewrite a firm-wide template.
