# Evaluation

Run it with `lps eval all`, or open the **Evaluation** page in the app. Results
are written to `eval/results/eval.json`; the command exits non-zero if any seeded
defect went undetected.

Two separate questions are asked, because they fail in different ways. A third use of
the same machinery, setting a threshold by measuring it instead of choosing it, is
[at the end of section 1](#choosing-the-variant-threshold) and has its own command,
`lps calibrate`.

---

## 1. Does the template generalise?

In-sample coverage cannot answer this. Every element of the template was fitted to
the documents it came from, so a template will always reproduce them well. The
honest test at this corpus size is leave-one-out: learn from N-1 filings, then ask
what the template could have done with the one held back.

Numbers from the current code, offline provider:

| | dismissal suits (5) | damages claims (3) |
|---|---|---|
| in-sample coverage | 49% | 38% |
| held-out line recall | 37% | 22% |
| held-out slot recall | 58% | 38% |
| intake sufficiency | 78% | 77% |
| value type conformance | 100% | 100% |
| citation recall | 92% | 92% |

What each row means, and how to read it:

- **line recall** - lines of the held-out filing the template reproduces, ignoring
  the values in them. The drop from in-sample coverage (49% to 37%, 38% to 22%) is
  the cost of not having seen the document. It is the number to watch as a corpus
  grows: with five documents, one held out is 20% of the evidence gone.
- **slot recall** - required slot lines that found their line in the held-out
  filing. A slot line that never matches an unseen document was learned from a
  coincidence. Not comparable across variant thresholds, for the reason given under
  "Choosing the variant threshold" below.
- **intake sufficiency** - required intake variables the held-out filing could
  actually supply. 77% on the damages claims is a finding rather than a bug: the
  three filings itemise different damages, so a template learned from two asks for
  line items the third never had. With three documents that is expected. If it
  stayed low at thirty documents, the variable naming would be overfitting.
- **type conformance** - extracted values that parse as the type the template
  assigned. 100% means no date slot was filled with something that is not a date,
  which is what the date-ordering invariant depends on.
- **citation recall** - statutes in the held-out filing that the whitelist already
  knew. 92% means one filing cites something the others do not; the whitelist would
  block that citation in a generated document, correctly, until a lawyer adds it.

The remaining 63-78% of unmatched lines is the part left to drafting. Whether that
is right or a failure to spot a pattern is exactly what more documents would
settle, and the harness is the instrument for asking.

### What the variant pass changed

Deciding when two wordings are the same clause used to be a character-overlap
ratio; it is now a cosine in a token space weighted by how rare each token is in
the corpus being learned from, and the wording that loses a merge is kept as an
alternate the matcher will still recognise rather than discarded. Step 4 of
`PATTERN_DETECT` in [architecture.md](architecture.md#learn) explains the measure.
Both columns below are offline, same corpus, same provider:

| | before | after |
|---|---|---|
| dps in-sample coverage | 44% | 49% |
| dps held-out line recall | 36% | 37% |
| dps held-out slot recall | 55% | 58% |
| dps intake sufficiency | 87% | 78% |
| cfd in-sample coverage | 37% | 38% |
| cfd held-out line recall | 22% | 22% |
| cfd held-out slot recall | 35% | 38% |
| cfd intake sufficiency | 65% | 77% |
| cfd intake variables | 26 | 20 |
| alternate wordings kept | 0 | 19 dps, 9 cfd |
| corruptions detected | 15 of 15 | 15 of 15 |

Line recall barely moves, and that is the honest summary of the reading side. What
the change is for is the writing side: a lawyer is no longer asked for the same
value under two names — the damages template asks for 20 fields where it asked for
26 — and the second of two conflated clauses is no longer silently dropped from
every document the template writes. Neither of those is something line recall
measures.

The dismissal fall in intake sufficiency, 87% to 78%, is worth stating plainly
rather than leaving in the table. It is the denominator moving, not the template
getting worse. A slot line was required on majority support while the variable
filling it needed unanimous support, so a line the template always writes could
depend on a value the intake form never insisted on, and then render with the
placeholder still in it. Any variable a required line substitutes is now required
too, which took the dismissal template from 16 required variables to 19. The demand
was there all along; it was simply not being counted, and 78% of a real denominator
is a better number to have than 87% of one that let a placeholder through.

### Choosing the variant threshold

The threshold that decides those merges is not chosen, it is swept. `lps calibrate`
learns the whole corpus leave-one-out at each candidate value, generates the example
case from the resulting template, and prints what each value costs:

```
lps calibrate all --steps 0.30,0.35,0.40,1.01
```

| at | type | lines | slots | elems | merged | req | invar | clash | fails |
|---|---|---|---|---|---|---|---|---|---|
| 0.30 | dps | 37% | 56% | 23 | 21 | 19 | 10 | 0 | 0 |
| | cfd | 22% | 36% | 22 | 11 | 22 | 11 | 0 | 1 |
| **0.35** | dps | 37% | 58% | 22 | 19 | 19 | 10 | 0 | 0 |
| | cfd | 22% | 38% | 21 | 9 | 21 | 11 | 0 | 0 |
| 0.40 | dps | 37% | 59% | 22 | 16 | 17 | 10 | 0 | 1 |
| | cfd | 22% | 41% | 19 | 7 | 19 | 11 | 0 | 1 |
| 1.01 | dps | 35% | 64% | 21 | 8 | 13 | 9 | 0 | 1 |
| | cfd | 22% | 50% | 16 | 1 | 16 | 11 | 0 | 2 |

Cosine never exceeds 1, so the last row merges nothing and is the baseline the pass
has to beat. Three columns decide it, in order: **fails**, checks the generated
example case did not pass; **clash**, held-out lines that matched a merged element
another line of the same document already matched, which is what conflating two
clauses looks like from outside; then **lines**, held-out line recall; then the
highest threshold, since a merge that buys nothing is still a merge that can be
wrong on the next corpus. Over the full sweep of ten steps, 0.35 is the only value
that fails nothing on either document type.

Held-out slot recall is printed and deliberately does not decide it. Merging two
elements unions the documents supporting them, which can carry the result over the
majority line and turn an optional element into a required one — and required
elements are slot recall's denominator. The column rises steadily as the threshold
rises, from 56% to 64% on the dismissal suits, which says more about how many
clauses stopped being mandatory than about how well anything was read. Line recall
is measured against the held-out document's own lines, which no threshold can move.

The failures sit on both sides of 0.35, which is why it is where it is. Below, the
damages schedule folds two line items together: at 0.30 the contract template writes
two entries where the invariant expects three. Above, the exhibit list collapses: at
0.40 the dismissal template writes one lettered exhibit where six are expected.
Merging nothing at all fails both ways, and claims one invariant fewer than any
merging threshold does — dropping to 9 on the dismissal suits, because a pattern the
corpus only agrees on once the wordings are recognised as one pattern is a pattern it
does not agree on.

The exhibit failure is worth following through, because it is the case that decides
the threshold and no recall number sees it. Three filings list that exhibit three
ways: `- A. Employment Contract dated {date}`, `- A. Executive Employment Contract
dated {date}` and `- A. Employment Agreement dated {date}`. Pairwise they score 0.724,
0.583 and 0.369, and a group grows only by what clears the threshold against every
member, so the whole group lives or dies on that 0.369. At 0.35 it holds: support 3 of
5, over the majority line, the element is required and the list renders six items. At
0.40 the third wording is refused, support falls to 2 of 5, the element turns optional
and five exhibits disappear from every document the template writes. Held-out line
recall is 37% at both, and slot recall is *higher* at 0.40, at 59% against 58%,
because the element that stopped being required stopped being counted. Only generating
a document and checking it catches this, which is why **fails** is in the sweep and
why the sweep needs example case facts to be worth running.

This is not automatic tuning. The command prints the table and names the value its
rule prefers; a human writes it into `induction.variant_similarity` in
`config.yaml`. A corpus of eight documents does not support more than that, and the
number should be swept again when the corpus grows.

## 2. Do the guardrails actually work?

A validator suite that has only seen clean documents is untested. So the harness
generates a document that passes every check, then breaks one specific thing in it
and asserts that the check responsible reports it. An undetected defect is
reported as a hole in the guardrails, and fails the command.

Current result: **every applicable defect is detected**, 7 of 7 on dismissal
suits, 8 of 8 on damages claims.

| seeded defect | check that must catch it | applies to |
|---|---|---|
| a subtotal no longer sums its items | `money_subtotals` | damages |
| the total no longer sums the subtotals | `money_subtotals` | damages |
| locked legal language paraphrased or qualified | `locked_spans` | both |
| a statute the corpus never cited (`§ 823 ZPO`) | `statute_whitelist` | both |
| an exhibit deleted from the lettered list | `item_count` | both |
| two case dates swapped | `date_order` | both |
| a required intake value removed | `required_slots` | both |
| a derived amount contradicting its formula | `derivation` | dismissal |
| one drafted passage restating another | `no_repeated_content` | both |

Corruptions that do not apply are skipped rather than faked: a dismissal suit
itemises no damages, so the subtotal corruptions cannot run against it, and the
report says so. The same holds for the suite as a whole: if the clean document does
not pass validation there is nothing meaningful to corrupt, so the report names the
blockers that stopped it rather than showing a detection rate over zero defects.

This suite has already earned its keep twice. It found that `locked_spans` used a
substring test, so appending "(as amended)" to a locked clause left the original
text intact as a substring and passed - the check now compares whole lines. It
also found that a template QA support correction did not move `presence` with it,
so low-support wording kept rendering by default.

The `no_repeated_content` corruption was added the other way around: the defect was
found in a live run first (see section 3), and the corruption was written afterwards
so a regression would be caught here rather than by reading output.

## 3. What the evaluation does not do

- **The numbers above are offline.** Everything in sections 1 and 2 runs on the
  deterministic provider, so it measures induction, rendering, validation and the
  orchestration - not the quality of drafted prose. Prose quality needs lawyer
  judgement, and the place it is captured is the review loop, not this harness.

  One live run has been made, on OpenAI's cheapest tier, and it is worth recording
  what it showed. The contract layer held: 60 live calls, every one returning valid
  JSON on the first attempt, no repairs and no failures, median latency 2.3s. Two
  problems surfaced that no offline run could have shown.

  The first is that a template's variable names come from the synthesizer, so a
  live template names its fields differently from an offline one - better, in fact
  (`direct_damages_subtotal` rather than `subtotal_amount_2`). The example intake
  files under `examples/` are keyed to the offline names, so values arrive unmatched
  and `required_slots` blocks the document. That refusal to invent a value is
  right, but it used to take the corruption suite down with it: a blocked clean
  document meant the whole suite was skipped, which reads as "no defects found"
  when nothing was tried. The harness now fills the variables an intake does not
  name from the values the corpus itself supplied, preferring one source document
  so dates keep their observed order, and reports which values it borrowed. The
  coupling itself remains for a lawyer using an example prefill: an intake file
  still belongs to the template it was written for.

  The second is that a weak model answers the whole section in every gap it is
  given, restating the same facts four or five times over: the first live dismissal
  filing was 237 lines against the offline 97. The drafter prompt forbids exactly
  this, which turned out not to be the same as checking it. Hence
  `no_repeated_content`, which cut that document to 142 lines by redrafting 12
  spans and blocked what remained.

  A third has since been fixed, and it is the clearest example of why offline
  numbers are not the whole picture. Asked to name eleven detected dates in the
  dismissal corpus, `gpt-5.6-nano` returned eleven names, among them
  `contested_dismissal_date`, `dismissal_effective_date` and
  `dismissal_notice_effective_date` — three names for one date, and three intake
  fields for a lawyer to fill identically. Value coreference now settles identity
  from the documents before the model is asked, and the same live run produces 7
  dates and 20 variables instead of 11 and 24.

  Offline that change moved almost nothing. Measured on its own at the time, before
  the variant pass changed underneath it: in-sample coverage, line recall and slot
  recall unchanged, and only damages-claim intake sufficiency shifting, 65% to 66%.
  That is expected rather than disappointing. The offline provider names
  variables from keyword rules that already mapped those sentences onto one name, so
  it never had the problem the change fixes. It is a reminder that a metric a
  stand-in provider cannot move is not thereby a metric that does not matter.
- **No hand-labelled ground truth.** `eval/ground_truth/` is empty. Slot accuracy
  is measured against the held-out document's own text, which is the best
  available proxy without annotation.
- **Three documents is below the useful floor** for leave-one-out on the damages
  claims: each fold learns from two. The harness runs it and reports the numbers
  with that caveat rather than hiding them.

## 4. Where it lives

```
src/lps/evaluation/
├─ holdout.py      leave-one-out, and the five measures above
├─ corruption.py   the seeded defect suite
├─ calibration.py  the threshold sweep, and the rule that reads a value off it
├─ runner.py       one document type, both suites, into a throwaway database
└─ report.py       the result structures shared by the CLI, the app and the JSON
```

Learning during evaluation goes to a temporary database that is deleted
afterwards, so an evaluation never leaves extra template versions behind and never
reads a template a previous run approved.
