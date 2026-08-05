# Architecture

How the system is put together, why each agent exists, and what happens when a
part of it fails. Numbers quoted here come from runs on the eight sample filings
with the offline provider, and can be reproduced with `lps demo` and `lps eval`.

---

## 1. The idea the design rests on

A filing is not one kind of text. Line by line, it is three:

| | Example from the corpus | Who owns it |
|---|---|---|
| **Fixed language** | `- The dismissal is socially unjustified under § 1 KSchG.` | The firm. Reproduced verbatim. |
| **Typed values** | `- Employed as {position} from {hire_date}.` | The case file. Substituted deterministically. |
| **Case-specific prose** | the account of what actually happened | A drafting agent, then a lawyer. |

Most of the risk in this problem comes from treating all three the same way. If a
model rewrites the fixed language, the firm's legal position quietly changes. If a
model is asked to produce values, it will produce plausible ones. So the template
separates them, and the renderer, not any agent, owns the final document: fixed
text is emitted from the template, values are substituted by code, and generated
prose is only ever placed into the gaps reserved for it.

That is what makes "the model cannot alter locked legal language" a property of
the architecture rather than a line in a prompt.

---

## 2. The agents, and why each one is an agent

Four agents. Every one of them exists because a specific step needs judgement
that code cannot supply, and everything else in the system is deliberately not an
agent.

### annotator — `prompts/annotator.v1.md`

**In:** one parsed document (sections, lines, party fields).
**Out:** `DocAnnotation` - a role label per section from a closed enum, a document
subtype, plus notes on anything anomalous.

**Why it cannot be code.** The five dismissal filings do not agree on section
names. Four write `WITNESS LIST`, one writes `EXPERT WITNESSES`. String
similarity puts those in different buckets; a reader knows they are the same
section. The annotator maps both onto the role `witnesses`, which is what lets
alignment merge them into one section with two title variants. This case is the
justification for having an annotator at all, and it is verified in
`tests/test_pipeline.py`.

Runs once per document, in parallel, on the cheapest competent model.

### synthesizer — `prompts/synthesizer.v1.md`

**In:** the induction result: aligned section clusters, line groups with support
counts, masked placeholder patterns, candidate variables with their observed
values.
**Out:** `SynthesisResult` - canonical section titles, a name and type per
variable, drafting instructions for each gap, and proposed invariants.

**Why it cannot be code.** Induction can see that a placeholder holds
`February 28, 2024` in one document and `March 15, 2024` in another. It cannot
know that the right name for it is `termination_date` rather than
`relief_sought_05__date_1`. Naming is the part a lawyer will read on an intake
form, so it is worth a model call and worth the better model.

**What it is no longer asked to judge.** Whether two detected values are the same
value. A dismissal filing states its dismissal date three times: in the background
narrative, in the notice sentence, and again in the relief. Asked to name those
three in isolation, `gpt-5.6-nano` returns `contested_dismissal_date`,
`dismissal_effective_date` and `dismissal_notice_effective_date`, and the intake
form then asks a lawyer for one date three times. Identity is not a language
judgement when the documents settle it, so `induction/coreference.py` settles it
first and the synthesiser names one field. On the dismissal corpus that takes the
model from 11 date fields to 7, measured.

Runs once per learn run. Its output is the load-bearing artifact, and it is the
one agent whose failure aborts the run.

### drafter — `prompts/drafter.v1.md`

**In:** one `GeneratedSpan` (instruction, required inputs, constraints, style
exemplars from the corpus), the case facts, the literal lines the template states
immediately before and after this gap, which gap of the section this is, and up to
three (before, after) pairs from previous lawyer edits of this same element.
**Out:** `DraftedSpan` - markdown for that gap and the fact keys it used.

**Why it cannot be code.** This is the actual writing.

The surrounding context matters more than it looks. A section is usually several
gaps separated by shared lines; a drafter that cannot see its neighbours repeats
what the gap above already said. The prompt also allows an empty answer: if a gap
has nothing to add for this case, an empty passage is dropped, which is better
than padding a lawyer then has to delete.

Runs once per gap, in parallel, and at most once more per gap if the critic
blocks it.

### critic — `prompts/critic.v1.md`

**In:** the drafted spans and the case facts.
**Out:** `CritiqueResult` - findings with a kind, a severity and the evidence for
each.

**Why it cannot be code.** It looks for the failures that are not decidable:
unsupported assertions, a fact used in a way the case file does not support, tone
that does not match the firm. Everything decidable was already decided by the
validators before the critic ran.

The critic is never asked about a span the lawyer pinned. That text is not the
model's to review.

### Not agents, on purpose

Parsing, alignment, masking, slot induction, support counting, value coreference,
rendering, arithmetic, date ordering, statute whitelisting, edit attribution and
every validator are deterministic code. They are reproducible, free, instant, and
testable. Adding an agent where a regex will do buys nothing and costs
reliability.

Coreference is the interesting one, because it is a judgement that looks like it
needs a model and does not. See §4.

---

## 3. How they communicate

Not by talking to each other. Every agent exchange is a Pydantic model, and every
one goes through one function: `provider/contract.py::call_json`.

```
payload dict -> prompt template -> cache lookup -> provider.complete()
             -> extract JSON from prose -> validate against the Pydantic schema
             -> one repair call carrying the validation error
             -> one fresh retry
             -> ContractError
```

Structured output is enforced here rather than delegated to a backend feature,
because the backend is swappable and not all of them have one. Three details earn
their place:

- **JSON extraction tolerates prose.** Models wrap answers in fences and
  commentary. The extractor takes a fenced block if present, otherwise walks
  braces with string- and escape-awareness so a `}` inside a string does not end
  the object early.
- **The repair call carries the actual failure** rather than asking again and
  hoping. The prompt for the retry after that is the original, clean.
- **A caller can require something the schema cannot express.** `call_json` takes an
  optional `check`, and a complaint from it goes down the same ladder as a
  validation error. This exists because of a real failure of the cheap tiers: about
  one synthesiser call in four, `gpt-5.6-nano` returns a perfectly well-formed
  `SynthesisResult` with `variable_names` empty. Nothing downstream breaks, which is
  the problem — the template just ships fields called
  `factual_background_01__date_1` and the intake form asks a lawyer to fill them.
  Naming is the entire reason that agent is called, so an answer without it is not
  an answer.
- **The budget counts attempts, not logical calls.** A run that keeps failing its
  contract cannot spend without limit. Ceilings are in `config.yaml`:
  `learn_base_calls + documents`, `generate_base_calls + 2 * gaps`.

Shared state is the template and the run record in SQLite, not a message bus.
Agents are stateless; the pipeline holds the state.

### Which model answers

Below `call_json` sits one interface with one method — `complete(role, prompt,
payload, model) -> str`. Five backends implement it: Cursor, OpenAI, Anthropic,
Gemini, and a deterministic offline stand-in. Nothing above the `provider` package
knows which is in use, and the four live adapters are ~25 lines each because
everything that makes a call trustworthy sits above them.

What the adapters do share lives in `provider/remote.py`: refusing to start
without a key, retrying what is worth retrying, and mapping a vendor exception
onto the two failure classes the pipeline distinguishes — `ProviderStartupError`
for a call that never reached a model and never could (no key, missing SDK, stale
model ID), `ProviderRunError` for one that reached the backend and came back
unusable. A 401 is not retried; a 503 is, honouring the backend's own
`retry_after` before falling back to exponential backoff.

Which backend runs is `provider.active` in `config.yaml`. Left at `auto` it takes
the first backend in `provider.auto_order` whose key is set, so one key of any of
the four is enough to run the system, and no key at all runs it offline. The cache
key includes the backend name, so a recorded offline run can never be replayed as
though a live one had happened.

---

## 4. Orchestration

Two flows, each a linear sequence of recorded stages. `lps run show <id>` prints
the timeline afterwards.

### learn

```
INGEST -> PARSE -> ANNOTATE -> PATTERN_DETECT -> SYNTHESIZE -> BUILD_TEMPLATE -> TEMPLATE_QA -> AWAITING_REVIEW
          (code)   (agent xN)   (code)            (agent)      (code)            (code)          (human)
```

`PATTERN_DETECT` is where the pattern learning actually happens, and it is
deterministic:

1. Group sections across documents by annotator role, then by normalised title.
2. Mask party values, dates and money in every line, longest match first, so
   `Maria Schmidt` becomes `{plaintiff_name}` and `€6,500` becomes `{money_1}`.
   Statutes are never masked: they must stay literal to be lockable.
3. Group lines by their masked form, keeping occurrence indexes so the three
   `Subtotal` lines of a damages claim stay three separate elements.
4. Merge slot-bearing lines that are one clause differently worded
   (`variant_similarity = 0.35`), keeping the wording that lost as an alternate the
   matcher will still recognise. Fixed lines are not merged on similarity alone,
   because two different attorney names are similar strings and not the same
   element.
5. Count support: how many documents contain each element. Majority support makes
   an element part of the default document; a minority makes it optional
   evidence of variation.
6. Fold the detected values the documents prove are one value, so the synthesiser
   is asked to name a field once rather than name a sentence three times.

Steps 4 and 6 are the ones that decide something about meaning, so it is worth
saying exactly what they will and will not conclude.

Step 4 asks whether two lines are the same clause. Character overlap cannot answer
it. The dismissal corpus's relief sections hold eleven slot-bearing clauses, which
by hand are four requests worded three ways each: reinstatement, a declaration that
the dismissal was void, continued salary, and severance. Of the 55 pairs, the 10
that are one request reworded score 0.30 to 0.87 by character ratio and the 45 that
are different requests score 0.22 to 0.52 — overlapping ranges, and overlapping the
wrong way round. The severance request written two ways, `Severance payment of
{money_1} (3 years' salary) if reinstatement impossible` and `If reinstatement is
not feasible, award severance compensation of {money_1} (6 months' salary)`, is the
weakest of the ten at 0.295. The strongest of the forty-five is that same line
against `Award back pay from {date_1}, until actual reinstatement`, at 0.522: a
different request, scoring higher for sharing a word and a shape.

The lines are therefore compared as weighted token sets — each token weighted by how
few of the corpus's lines carry it, adjacent pairs included so word order still
counts, placeholders kept whole so `{date_1}` does not match the word "date" in
prose. The cosine puts the same 10 pairs at 0.222 to 0.736 and all 45 others at 0 to 0.217:
separated, with the whole population of wrong merges below the weakest right one. The
pair above inverts — 0.290 for the two severance phrasings against 0.031 for severance
and back pay. The margin at the boundary is a thousandth of a point, which is a corpus
of five documents talking rather than a boundary to trust, and the calibrated 0.35 sits
well above it: it admits no wrong merge here and pays for that by missing the weakest
right ones, the severance pair included.

Nothing is trained and nothing is neural; the only thing learned is the weighting,
from the batch in front of it. The measure sits behind a protocol, so an embedding
model can replace it without touching the pass, which is what it would take to also
see that "dismissed" and "terminated" are one word.

Two further rules keep a merge from spreading. A group grows only by lines similar
to everything already in it, never to the first member alone, so a group cannot
chain outwards one shared word at a time; and two lines from the same document are
never merged, because a document that writes both wrote them as two.

Complete linkage is not free. Three filings list the same exhibit as
`- A. Employment Contract dated {date}`, `- A. Executive Employment Contract dated
{date}` and `- A. Employment Agreement dated {date}`, which pairwise score 0.724,
0.583 and 0.369 — so the group holds together only below 0.369, on the strength of its
weakest pair rather than its strongest. That is the constraint from above.

The constraint from below is an enumerated list, where items genuinely resemble each
other and are still separate items: the three damages line items score 0.19 to 0.24
against each other, and folding two of them loses an amount. One global number is
therefore doing two jobs, and 0.35 is where both are satisfied on this corpus rather
than where either is right. Per-section thresholds, or treating a numbered list as a
structure rather than as lines, is the way out and is not implemented. The number is
measured rather than chosen — see
[evaluation.md](evaluation.md#choosing-the-variant-threshold) and `lps calibrate`.

Step 6 asks whether two detected values are one value. Two candidates are one value
when they share a type, their values are equal in **every** document that supplies
both, that agreement covers at least two documents, and their sentences share an
informative word.

The last condition is what keeps it honest. Equal values prove correlation, not
identity: in the damages corpus the completion deadline and the date pre-judgment
interest runs from are equal in two of three filings, because interest tends to run
from the breach — merge them and one intake value feeds two sentences that need
two. `- Critical completion deadline: {x}` and `- Award pre-judgment interest from
{x}` share no content word, so they stay apart. `- ... until the contested
dismissal on {x}` and `- Declare the dismissal of {x}, null and void` share
"dismissal", so they do not.

Which words count as informative is read off the corpus, not listed in the code: a
word carried by more than `max_anchor_line_share` of the shared lines distinguishes
nothing and cannot license a merge. On this corpus the ceiling is inert — the
commonest word, "plaintiff", reaches 13% of lines — so it is a guard for a
repetitive corpus rather than something doing work today.

Where the corpus is silent, nothing is claimed. The fifth dismissal filing states
its notice date in a sentence that overlaps only one other filing, so it keeps its
own field. That is the intended failure: a duplicate field is a nuisance, and one
field standing for two different values is a wrong document.

### generate

```
INTAKE -> FILL_SLOTS -> DRAFT -> VALIDATE -> CRITIQUE -> REDRAFT -> CRITIQUE -> REVALIDATE -> AWAITING_REVIEW
 (code)    (code)       (agent xN) (code)     (agent)    (agent)    (agent)     (code)        (human)
```

The order is the point. Deterministic validation runs **before** the critic is
consulted and **again** after any redraft, so a model is never the last word on
something that can be decided. Exactly one redraft round is allowed: unbounded
critic/redraft loops burn budget and tend to oscillate.

A redraft is triggered by a blocking critic finding, a span that failed to draft, or
a validation failure that can name the span responsible. The last case exists
because some defects are both mechanically decidable and fixable by the drafter
that caused them: a passage repeating its neighbour is one, and telling the model
which text it duplicated is a better response than escalating a document nobody has
tried to fix.

---

## 5. When agents disagree

Disagreement is resolved by rank, not by negotiation. The ranking is fixed, and it
lives in one module rather than at each site that applies it:

```
lawyer > corpus > validators > pipeline > critic > drafter > synthesiser
```

`conflicts.py` holds that order and is the only place a resolution is built.
`resolve()` refuses to record one that inverts the order, so a code path that lets
a drafter overrule a validator raises there instead of shipping a document with a
plausible-looking audit trail. Every event carries the winner's rank, and every
event is written to `run_conflicts` with the run, because "why is this not the
wording the model proposed" is asked long after the job response is gone.

The places that apply it:

**Template QA beats the synthesiser.** `templating/qa.py` re-checks every fixed
span against the source documents. If the synthesiser produced wording no
document contains, an observed variant replaces it and the span is flagged for
review. If its support count is wrong, the count is corrected - and `presence` is
recomputed with it, so an element the corpus mostly does not contain stops
rendering by default. If a span is marked locked but is not in every document, it
is unlocked, because a firm-wide guarantee needs unanimity. On the current corpus
QA makes 8 corrections on the dismissal batch and 9 on the damages batch.

**A document beats the synthesiser about what a value is.** Coreference decides
which values are one value before the synthesiser is asked anything, but the
synthesiser can still put one name on two of them. Where a source document has
already given that name a different value, `build_variables` refuses the merge:
the second value keeps a field of its own, records what it was nearly called in
`split_from`, and TEMPLATE_QA reports it with the documents that differ. The
alternative is worse than a duplicate field — one intake value silently rendered
into two sentences the corpus fills differently.

**The corpus settles it when two agents read one clause differently.** The
annotator copies out lines it reads as formulaic legal language while reading the
filings; the synthesiser proposes locks from the induction. Neither outranks the
other, so either can raise the question and neither decides it: the lock stands
only if the line reads as legal language or every filing carries it. Where the
annotator's reading is what produced the lock, the event is recorded at
`BUILD_TEMPLATE` so the disagreement is visible rather than absorbed.

**Validators beat the critic.** If the critic approves a document whose subtotals
do not add up, the document is still blocked. The critic's findings can add
reasons to escalate; they cannot remove one.

**Validators beat the prompt.** A rule the drafter is asked to follow is not a rule
the drafter follows. The prompt tells it to write only what its own gap needs; the
first live run had it restating the whole section in every gap, so the property is
now decided against the rendered text by `no_repeated_content`. Anything a prompt
merely requests and code can settle belongs in code.

**The lawyer beats everything.** Every document ends in `AWAITING_REVIEW`. A clean
document is still escalated, just with nothing attached.

**Where counting cannot decide, a person does.** Two filings wording the same
clause differently is not a defect either of them can be blamed for, so nothing in
the pipeline may settle it: the span keeps every observed wording, is flagged
`needs_review`, and the template review screen shows each one diffed against the
one in the template with the filings that wrote it that way. A named reviewer picks
one, and the choice is stored on the element as `chosen_by`. The pick is restricted
to wordings the corpus used — the screen settles a disagreement between filings, it
does not author legal language. New wording has to come in as an edit on a real
document, where it is attributed and needs support before it becomes the
template's.

---

## 6. Failure handling

Degradation is decided per stage, according to what the stage's output is for.

| Failure | Response | Why |
|---|---|---|
| annotator fails on one document | drop that document from consensus, record it | N-1 documents still learn a pattern |
| annotator fails on all but one | abort the run | one document is a copy, not a pattern |
| synthesiser fails | abort the run | nothing to name or instruct with |
| drafter fails on one gap | render `[DRAFTING FAILED — attorney to complete this section]`, escalate | a visible hole beats a plausible invention |
| critic fails | escalate with "this draft is unreviewed by QA" | absence of criticism is not approval |
| budget exceeded | halt, keep the partial artifact and the trace | cost ceilings must bind |
| contract never satisfied | `ContractError` with the last raw reply stored | a debuggable failure beats a guess |
| a value is missing from intake | blocker, placeholder left visible in the text | the system does not invent facts |

The two "abort" rows are deliberate. Most of this system degrades; the parts where
degrading would produce something misleading do not.

---

## 7. Monitoring and debugging

Everything needed to reconstruct a run afterwards is written as the run happens:

- **Stage timeline** per run, including the degraded ones, with detail strings.
- **Per-call trace**: role, model, prompt version, prompt hash, cache hit,
  attempts, latency, ok, error, and the raw reply for failures.
- **Provenance** on every rendered line, mapping it back to the template element
  that produced it. This is what makes edit attribution possible.
- **A run record** with the call count and a summary.

Surfaces: `lps run list`, `lps run show <id>`, `lps template show`, and the
**Runs** page in the app, which shows how many calls were served from cache, how
many needed a repair, and what the failed ones actually returned.

All of that is written for reading *afterwards*, which is the wrong tense while a
live run is a minute of silence. So the same two events are also narrated as they
happen, from the two places every run already passes through: `record_stage` and
the contract layer's call record. One line per stage, one per model call, with the
model, whether it came from cache, how many attempts it took and how long it took.

Who sees it differs by entry point, because the need does. The CLI reports itself in
its own voice and stays at `WARNING` unless given `-v`, so a degraded stage still
surfaces without narrating a run that is already printing tables. The API narrates
at `INFO` into the terminal it was started from, and publishes the same stages to
the browser: a learn or generate call becomes a job on a worker thread, and the
scoped observer the pipeline already pushes stages to is forwarded over Server-Sent
Events. So a lawyer watching the browser and a developer watching the terminal see
the same run at the same time, from one source.
`observability.log_level` sets the floor, `LPS_LOG_LEVEL` overrides it for one run.

Because the durable record is in SQLite and the stream is only narration, a dropped
connection costs the live view and nothing else — the Runs page reads the same run
back in full afterwards.

The model-call cache is content-addressed on backend, role, model, prompt version
and prompt text, and lives in files so it can be committed. That is what lets the
evaluation suite and a demo run without spending on live calls, and what makes a
walkthrough reproducible.

---

## 8. Where the boundaries are

Stated plainly, because a design is only useful if its limits are known:

- **PDFs are read by a vision model, one call per page.** The `ingestion` package
  renders each page at 96 DPI and asks a model to transcribe it into the markdown
  the parser already reads; `lps ingest` is the entry point, and the Learn page
  accepts PDF uploads. Verified on 25 pages of real UK Employment Tribunal
  judgments and German `Kündigungsschutzklage` forms: every page transcribed,
  zero invented words against the PDFs' own text, and one page in that set has no
  text layer at all, so a text-extraction parser would have silently lost it.
  The remaining weakness is per-page context - the model cannot see that a block
  repeats, so running headers and footers are stripped deterministically after
  stitching, by page-share rather than by prompt.
- **The parser still expects markdown** headings and `**Field:** value` blocks
  once transcription is done, and refuses a document it cannot segment rather
  than guessing. That contract is what lets the vision path drop in behind it.
- **One backend of the four has been run live.** OpenAI has: 60 calls, all valid on
  the first attempt, both document types. Anthropic, Gemini and Cursor are written
  against their SDKs and construct against the installed versions, but have not been
  called. Every *number* in this repository still comes from the deterministic
  offline provider, which answers from the structured payload rather than by
  understanding prose, so it exercises the plumbing and not the model quality.
- **Eight documents is not a corpus.** Held-out line recall is 37% and 22%. That
  is the honest generalisation signal available at this size, and
  `docs/evaluation.md` explains what it does and does not mean.
- **Conditional logic is a fixed grammar**, not expressions: `field == "value"`,
  `field != "value"`, `field in ["a", "b"]`. No `eval()`, because conditions
  arrive from learned data and from a UI. Anything else is refused rather than
  guessed at.
