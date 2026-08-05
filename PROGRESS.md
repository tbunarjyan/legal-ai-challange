# Build status

Working notes for the legal document pattern learning system: what is verified,
what is written but unproven, and what is missing. Kept honest on purpose — the
things that do not work are more useful to a reader than the things that do.

Last updated after the Streamlit prototype was replaced by a FastAPI service and a
Next.js app, and its page tests were rewritten against the API.

---

## Verified, by running it

Every number below is reproducible offline: `lps demo --reset --provider fake`, `lps eval all`,
`pytest`.

| | dismissal suits (5 docs) | damages claims (3 docs) |
|---|---|---|
| sections learned | 10 | 11 |
| fixed spans (locked) | 19 (7) | 12 (3) |
| slot lines | 22 | 21 |
| alternate wordings kept | 19 | 9 |
| drafting gaps | 26 | 22 |
| intake fields | 19 | 16 |
| computed values | 0 | 4 |
| invariants | 10 | 11 |
| in-sample coverage | 49% | 38% |
| QA corrections | 8 | 9 |
| held-out line recall | 37% | 22% |
| seeded defects caught | 7/7 | 8/8 |
| generated document | 0 blockers, 0 warnings | 0 blockers, 0 warnings |

Behaviours confirmed working, not just written:

- **Multi-document learning.** Templates are induced from the whole batch with a
  support count on every element, never copied from one document.
- **The witness-section merge.** `Witness List` (4 docs) and `Expert Witnesses`
  (1 doc) collapse into one section with two title variants, via the annotator's
  role labels rather than string similarity. This is the case that justifies having
  an annotator agent at all, and it is pinned by a test.
- **Support drives presence and locking.** Majority support to render by default,
  unanimity to lock. Low-support wording is kept as optional evidence of variation
  instead of polluting the default document.
- **Evidence beating model opinion.** Template QA re-checks every fixed span
  against the sources: corrects support counts, recomputes presence with them,
  replaces unsourced wording with an observed variant, and unlocks spans that are
  not unanimous.
- **Learned invariants, verified before emission.** Date ordering is checked across
  every document. The severance derivation holds in 4 of 5 filings, so it is a
  warning rather than a blocker.
- **Value coreference, so one date is one field.** A dismissal filing states its
  dismissal date three times, in three different sentences. The documents settle
  whether those are one value, so they settle it before the synthesiser is asked:
  same type, equal values in every document supplying both, at least two such
  documents, and a shared informative word between the sentences. That last
  condition is what keeps it from merging a completion deadline with the date
  interest runs from, which agree in two filings of three without being one field.
  Live on OpenAI's cheapest tier the dismissal template goes from 11 date fields to
  7, and where the synthesiser still names two contradicting values the same thing,
  the merge is refused and reported rather than applied.
- **The generate flow, end to end.** Drafting in parallel, deterministic rendering,
  all eight validators, the critic, one targeted redraft, escalation with reasons.
- **Computed money.** Four figures in the damages claim are derived at render time
  rather than typed: three subtotals and the total, with the relief section reusing
  the same total. `money_subtotals` then reads the finished text back and checks
  the arithmetic independently.
- **Pinning and omitting.** `block:<element_id>` supplies exact text for an element
  and `omit` drops it, so exhibit lists come from the case file and are never shown
  to the critic.
- **The feedback loop.** Edits are attributed per line via provenance, routed by
  what they touched, and a repeated fixed-span edit folds into a new **draft**
  version that needs approval again.
- **The contract layer.** JSON extraction from prose, schema validation, a caller's
  own requirement about the answer's content, a repair call carrying whichever
  failed, one clean retry, attempt-counted budget, full call trace, and a cache that
  treats a damaged entry as a miss.
- **The evaluation harness.** Leave-one-out reconstruction plus a seeded corruption
  suite that currently catches every defect it plants: 7 of 7 on dismissal suits, 8
  of 8 on damages claims.
- **`no_repeated_content`.** A drafted sentence may not restate a template line or
  another drafted passage, compared after normalising markup and numbering so a
  reformatted repeat still counts. It names the span at fault, which is what earns
  it a redraft rather than a bare escalation: on the live document that prompted it,
  12 spans were rewritten and the output fell from 237 lines to 142, with what the
  model still would not fix blocked and escalated by line.
- **The app.** Seven screens over an HTTP API, with the whole flow driven end to end
  in a headless browser: upload, learn, approve, generate, edit, attribute. A learn
  or generate run is a job whose stages stream into the page as they happen rather
  than a spinner followed by a result.
- **Narration while a run happens.** One log line per stage and per model call, from
  the two points every run already passes through, so the terminal is not silent for
  the minute a live run takes. `INFO` in the API, `WARNING` in the CLI unless given
  `-v`, `LPS_LOG_LEVEL` over both. The browser is fed from the same observer, so the
  two views cannot disagree.

- **One configuration file.** Every tunable - paths, the model per agent role per
  backend, spend ceilings, pattern-detection thresholds, the statute list - is in
  `config.yaml`, and a key missing from it is a startup error naming the key rather
  than a hidden default in the source.
- **Four live backends behind one interface.** Cursor, OpenAI, Anthropic and Gemini,
  each ~25 lines, plus the offline stand-in. `provider.active: auto` picks the first
  backend whose key is set, so any one of the four keys runs the system and none
  runs it offline.

## Run live, once

The OpenAI adapter has been run for real, on the cheapest tier, learning and
generating both document types: **60 live calls, all valid JSON on the first
attempt, no repairs, no failures**, median latency 2.3s and 78s for the full demo.
The trace for it is in the database.

That read as "the repair ladder is unnecessary on this model" until the fourth
finding below, which is a reply that satisfies the schema and answers nothing. Valid
JSON on the first attempt turns out to be a weaker guarantee than it sounds.

It also broke four things that no offline run could have broken.

- **An intake file belongs to the template it was written for.** Variable names come
  from the synthesizer, so the live templates named their fields differently - and
  better: `direct_damages_subtotal` where the offline stand-in produced
  `subtotal_amount_2`. The files in `examples/` are keyed to the offline names, so
  three or four values arrive unmatched and `required_slots` blocks the document.
  The refusal is right; the coupling is a rough edge. **Fixed for the evaluation
  harness**, which now completes an intake from the values the corpus supplied and
  reports what it borrowed, so a renamed variable no longer silently skips the
  corruption suite. **Still open for a lawyer using an example prefill**: those
  files remain keyed to one template's variable names.
- **The drafter answered the section instead of its gap.** Given the same case facts
  in every gap of a section, a weak model restates all of them in each: the first
  live dismissal filing was 237 lines against the offline 97, the same facts written
  four and five times over. The drafter prompt forbids it in as many words, which
  turned out to be worth nothing. **Fixed**, by deciding it in code instead - see
  `no_repeated_content` below.
- **The synthesizer named one date eleven ways.** Asked to name eleven positionally
  detected dates in the dismissal corpus, it returned eleven names, among them
  `contested_dismissal_date`, `dismissal_effective_date` and
  `dismissal_notice_effective_date` - three names for the date that every filing
  states three times, and three intake fields a lawyer would fill identically. The
  offline stand-in never showed this, because its keyword rules happen to map those
  three sentences onto one name. **Fixed** by settling identity from the documents
  before the model is asked: 7 dates and 20 variables where there were 11 and 24.
- **A well-formed answer with nothing in it.** About one synthesizer call in four,
  the same model returns a valid `SynthesisResult` whose `variable_names` is empty.
  No stage fails and no validator objects; the template simply ships fields called
  `factual_background_01__date_1`. Measured over four uncached runs of the same
  corpus, one was affected. **Fixed** by letting a caller state a requirement the
  schema cannot - `call_json(..., check=...)` - so a reply that names nothing goes
  down the existing repair ladder. This is also the first thing to make the repair
  ladder earn its place on this model.

## PDF ingestion, run live on real filings

A lawyer uploads PDFs, and until now the system only read markdown, which made the
sample corpus the only thing it could learn from. `lps ingest` closes that: each
page is rendered to an image and transcribed by a vision model into the markdown
the parser already accepts.

Vision rather than the PDF's embedded text layer, for a reason visible in the test
set. A text layer is positioned fragments with no structure, and recovering "this
line is a heading, that one is a field, these three are one wrapped sentence" from
font sizes is heuristics tuned to one firm's letterhead. It also cannot read a
scan: **one page in the eight real documents has no text layer at all**, so a
text-extraction parser would have silently dropped it.

Measured on 8 real filings, 25 pages - six UK Employment Tribunal judgments and two
German `Kündigungsschutzklage` forms, all downloaded from public sources:

| | |
|---|---|
| Pages transcribed by vision | 25 of 25, 33 seconds, 23 calls |
| Words invented against the source text | 0 |
| Words in the PDF missing from the transcript | 1, and it was a stray fragment in the text layer that is not on the page |
| Documents the markdown parser then accepted | 8 of 8 |
| Cost | about 2 cents on `gpt-5.4-nano` |

**DPI is the cost dial, and the vendors cap what a higher one buys.** OpenAI scales
an image's short side to 768px before tiling, so on A4 every render above ~93 DPI is
discarded before the model sees it: measured, 96 DPI and 200 DPI both cost 1105
image tokens while the 200 DPI upload is four times the bytes. Anthropic bills by
pixel area, so there a high DPI is charged in full. `ingestion.dpi: 96` sits just
above OpenAI's cut-off, and the reasoning is written next to the value.

Two things the live run taught, both fixed:

- **A page reader cannot see that a line repeats.** The prompt asks it to leave
  headers and footers out, and per page that is not a decision it can make - a
  court's name at the top of page 3 looks exactly like a heading. The German form's
  footer came through on all five pages. Now stripped after stitching, by how many
  pages carry a short line, which is evidence that only exists once every page is
  in hand.
- **Sentences split by a page break cannot be rejoined by inspection.** "...as a
  Senior Software" / "Developer from June 1, 2019" reads like a new sentence and is
  not one, and getting this wrong corrupts the text that everything downstream
  aligns on. So the transcriber is asked to mark a page that opens mid-sentence,
  and stitching acts on that rather than guessing.

Still open: the transcript is only as good as one model on one page, and nothing
checks it against the source. A second pass that re-reads a page and diffs the two
transcripts would catch a misread figure, which is the failure that matters most in
a filing and the one this design is least able to notice.

## Written but not executed

- **Three of the four live adapters.** Anthropic, Gemini and Cursor are each written
  against their SDK (Messages, `generate_content`, `Agent.prompt`), and the shared
  retry and error-classification path is unit-tested with a stub backend, but only
  OpenAI has been run for real. The three are now the largest untested surface,
  though a much smaller one than before: everything above the adapter's single
  `complete()` method is the same code the live run exercised.

## Missing

| Piece | Why it would matter |
|---|---|
| Committed call cache | Would let the walkthrough and the evaluation replay the live run without paying. The cache now holds one, and replaying it costs nothing; it is not committed yet. |
| A facts skeleton per template | The intake files are keyed to one template's variable names, so a freshly learned template blocks on values the file supplies under other names. See "Run live, once". |
| Native schema-constrained output | OpenAI, Anthropic and Gemini can all enforce a JSON schema at the API. Using it would make the repair round mostly dead code on those three, and the contrast against Cursor (which cannot) would show what the repair ladder is worth. |
| Hand-labelled ground truth (`eval/ground_truth/`) | Slot accuracy is currently measured against the held-out document's own text. Annotation would make it exact. |
| Condition authoring in the UI | The schema and the evaluator support conditions on elements; the review screen has no way to attach one. |
| A committed browser test suite | The flows were driven end to end in a headless browser while building the app, but as scripts in `web/scripts/`, not as a suite that runs in CI. The API tests cover the behaviour; nothing currently guards the screens against a regression. |
| A generated API client | `web/lib/types.ts` is hand-written against the Pydantic models, and drift between the two is invisible to both test suites: four fields were wrong about whether they held a string or an object, and the one that crashed only did so when a section was expanded. FastAPI already publishes the schema at `/openapi.json`, so generating the types would make this class of bug impossible rather than merely tested for. |
| Authentication | The API is unauthenticated and assumes a single trusted user on localhost. Anything multi-tenant needs a user on every run, template and document row before it needs anything else. |
| An actual embedding model behind the similarity protocol | Lines are now compared in a token space weighted by the corpus, which reads two wordings of one clause as one clause. What it cannot do is read two *words* as one: "dismissed" and "terminated" share no token, so no weighting makes them alike. `LineSimilarity` is a protocol so a sentence-embedding model can be dropped in behind the same method and calibrated by the same sweep. |
| Per-section variant thresholds | One global threshold does two jobs badly. A relief section wants it low enough to merge rewordings; an enumerated damages schedule wants it high enough never to fold two line items, and those items score 0.19-0.24 against each other. 0.35 is the value that satisfies both on this corpus and there is no reason to think one number keeps doing so. Treating a numbered list as a structure rather than as lines is the better fix. |
| Relations between variables, mined rather than proposed | Date ordering is derived from the corpus, but every other relation - that salary continuation starts the day after termination, that interest runs from the deadline - comes from the synthesizer as a `derivation` and is only checked for arithmetic. Coreference built the graph these would be read off; nothing reads it yet. |
| Batch-splitting before annotation | A learn run assumes every filing is the same type. A bimodal batch would need clustering first. |
| A second read of each page | Nothing verifies a transcript against the page it came from. Re-reading and diffing would catch the misread figure, which is the ingestion failure that matters most and the one currently invisible. |
| DOCX ingestion | A firm's archive is PDFs and Word files. Word carries real structure, so it needs no vision model at all - just a different reader behind the same markdown contract. |

## Open questions worth someone's judgement

1. **`induction.near_match_ratio: 0.88` is still unvalidated.** It came from reading
   the corpus, not from measurement. `variant_similarity` used to be in the same
   position and is now swept by `lps calibrate`; the same treatment is available to
   this one and has not been applied. It governs the first grouping pass, where
   character overlap is the right unit — an exact masked form repeated across
   documents — so it is less exposed than the variant threshold was, but "less
   exposed" is not "measured".
2. **`validation.repetition.similarity: 0.85` is a judgement, not a measurement.**
   It catches every repeat in the live document and fires on neither example
   document nor any of the eight source filings, which is evidence but not a
   calibration. A filing that legitimately restates a claim in its relief section
   is the case to watch, and a corpus of rejected drafts is what would settle the
   number.
3. **Held-out recall of 22% on the damages claims needs more documents to
   interpret.** With three filings, each fold learns from two. The number is
   reported with that caveat rather than hidden, but it cannot currently be read as
   either good or bad.
4. **Intake sufficiency of 77% on damages claims** reflects the three filings
   itemising different damages. Expected at this size; if it stayed low at thirty
   documents it would mean the variable naming is overfitting.
5. **`induction.min_coreference_docs: 2` is the smallest bar an N=3 corpus allows,
   and it is a bar on the wrong side of comfortable.** Two documents agreeing is
   evidence; it is not much evidence, and the shared-word condition is what carries
   the rest of the weight. The honest test is a corpus where the same two values
   agree in ten filings, which is also where the number should be raised rather than
   left at its floor.
6. **Ordering within a section is approximate.** Blocks are ordered by mean
   normalised position, so a low-support block can land between high-support ones.
   The rendered documents read correctly today, so it has not been worth a better
   rule yet.
7. **One active template per document type is not enforced.** Activating v2 leaves
   v1's status as active too; `latest(status="active")` resolves it by version, so
   nothing misbehaves, but the template list can show two actives.

## How to run everything

```bash
make demo        # both types: learn -> approve -> generate -> check, offline and free
make eval        # held-out reconstruction + corruption suite
make test        # 269 tests, offline, ~18 seconds
make test-web    # typecheck, lint and build the app
make providers   # the configured model backends, and whether their keys work
make start       # the API on localhost:8000 and the app on localhost:3000
```

Each target installs what it needs first, so a fresh clone needs nothing but `make`
and `uv`. `make` on its own lists them all.

See `docs/walkthrough.md` for the same flow one step at a time, and `README.md` for
the map of the rest of the documentation.
