# Walkthrough

Every command here runs offline on the deterministic provider, so no API key is
needed and the output is reproducible. Output below is real, trimmed for width.

If you have put a key in `.env`, add `--provider fake` to each command: `auto`
prefers a real backend once it can reach one, and these numbers are the offline
ones.

```bash
make setup
```

---

## 0. The whole thing at once

```bash
make demo
```

Learns both templates, approves them, generates a document for each example case,
runs every check, and writes the results to `out/`. Roughly one second.

The rest of this page is the same flow, one step at a time, so it can be watched.

---

## 1. Learn a template

```bash
.venv/bin/lps learn dps --no-cache
```

```
Dismissal Protection Suit: learning from 5 document(s) with the fake provider
│ template             │ dps-v1                                      │
│ sections             │ 10                                          │
│ fixed spans          │ 19 (7 locked)                               │
│ slot lines           │ 22                                          │
│ generated spans      │ 26                                          │
│ intake variables     │ 19                                          │
│ mean source coverage │ 49%                                         │
│ QA corrections       │ 8                                           │
│ model calls          │ 6                                           │
  corrected legal_grounds.02: Support corrected to 2/5. Now optional in the default document.
  corrected legal_grounds.02: Unlocked: present in only 2/5 documents. Flagged for review.
  corrected documents_attached.04: Support corrected to 1/5.
```

The corrections are the interesting part. The synthesiser claimed higher support
for several spans than the documents actually show; template QA counted the source
text, corrected them, demoted the ones that lost their majority out of the default
document, and unlocked one that was not unanimous. Evidence beat the model, and it
is on the record.

Six model calls: five annotator calls, one per document, and one synthesiser call.

## 2. Read what was learned

```bash
.venv/bin/lps template show dps-v1 --content
.venv/bin/lps template show dps-v1 --variables
```

Worth looking for:

- `witness_list` has 5/5 support and two title variants, `Witness List:` (4/5) and
  `Expert Witnesses:` (1/5). That merge is the annotator agent earning its place.
- the locked spans are the statutory assertions that appear in all five filings;
- `severance_amount` carries `derivation: 6 * monthly_salary`, which the intake
  pre-fills and a lawyer can override.

## 3. Approve it

```bash
.venv/bin/lps template approve dps-v1 --by "Tigran Bunarjyan"
```

A learned template is a draft until a named person approves it. Nothing forces the
approval - `lps generate` will use a draft and say so - but the approver is stored
on the version, and the app shows it.

There is one thing to decide first, and the app's **Approval** tab is where it is
decided: the spans the filings worded differently. Each alternative is shown against
the wording in the template with the difference marked and the filings that wrote it
that way, and choosing one records it against your name. Only wordings the corpus
used can be chosen — new language belongs in a document edit, which is attributed
and needs support before it reaches the template. A draft is edited in place; once
approved, a version is never rewritten.

## 4. Generate a new document

```bash
.venv/bin/lps generate examples/cfd_nordwerft.yaml --out out/cfd_generated.md
```

```
cfd-v1: drafting 24 span(s) from 21 intake value(s) with the fake provider
│ document            │ doc-gen-cfd-542d878e                                  │
│ spans drafted       │ 24                                                    │
│ spans redrafted     │ none                                                  │
│ computed values     │ subtotal_amount=€270,000, subtotal_amount_2=€60,000,  │
│                     │ subtotal_amount_3=€20,000, total_damages=€350,000     │
│ critic findings     │ 0                                                     │
│ model calls         │ 19                                                    │
No blockers. Still awaiting the mandatory lawyer review.

│ locked_spans        │ pass │ All 3 locked span(s) preserved.                │
│ required_slots      │ pass │ All required values present and substituted.   │
│ statute_whitelist   │ pass │ All 4 statute reference(s) are known.          │
│ no_repeated_content │ pass │ No drafted sentence repeats another (9 compared)│
│ date_order          │ pass │ 4 date(s) in order: contract_date <            │
│                     │      │ deadline_date < interest_start_date < date_filed│
│ money_subtotals     │ pass │ 3 subtotal(s) and the total add up.            │
│ item_count          │ pass │ 6 item(s) in documents_attached, as expected.  │
```

The four money figures were not typed by anyone. The case file lists six itemised
amounts; the renderer adds them up per group, totals the groups, and the relief
section reuses the same total:

```markdown
### III. DAMAGES CLAIMED

1. **Direct Damages:**
- Client penalty payments: €120,000
- Lost charter contracts: €85,000
- Emergency solution costs: €40,000
- Additional labor costs due to delay: €25,000
- **Subtotal: €270,000**

2. **Consequential Damages:**
- Lost profits on delayed project completion: €60,000
- **Subtotal: €60,000**

3. **Additional Costs:**
- Legal and expert fees: €20,000
- **Subtotal: €20,000**

**TOTAL DAMAGES CLAIMED: €350,000**

### IV. RELIEF SOUGHT
...
- Award compensatory damages of €350,000 plus statutory interest.
```

And `money_subtotals` did not take the renderer's word for it: it read those lines
back out of the finished text and checked the arithmetic independently.

Look at `examples/cfd_nordwerft.yaml` alongside this. It shows the three ways a gap
can be filled: `block:<element_id>` pins exact text for the exhibit list, `omit`
drops an element this case has nothing for, and a plain element id gives the
drafter guidance.

## 5. Audit the run

```bash
.venv/bin/lps run list
.venv/bin/lps run show gen-cfd-542d878e
```

The stage timeline, then every model call with its role, model, prompt version,
prompt hash, cache status, attempt count and latency. Failed calls keep the raw
reply so a contract failure is debuggable rather than mysterious.

## 6. Feed a lawyer's edits back

```bash
cp out/cfd_generated.md /tmp/filed.md
# edit /tmp/filed.md as a lawyer would
.venv/bin/lps review apply doc-gen-cfd-542d878e /tmp/filed.md
```

Each edit is attributed to the element that produced the line, using the
provenance map, and routed by what it touched:

- a **slot value** edit is an intake or extraction correction, and changes nothing
  in the template. It is counted against the slot instead: the same value corrected
  on document after document is a defect in the intake, and the review screen shows
  the running count so it is visible as one;
- a **generated span** edit is kept as a style exemplar and fed into future
  drafting prompts for that same gap;
- a **fixed span** edit becomes a *proposed* amendment.

Run it against a second document with the same edit, then:

```bash
.venv/bin/lps review apply doc-gen-cfd-... /tmp/filed2.md --promote
```

At support 2, the amendment folds into `cfd-v2`, created as a **draft**. The active
version is untouched, and the new one needs approval before use. One lawyer editing
one document never rewrites a firm template.

## 7. Measure it

```bash
.venv/bin/lps eval all --details
```

Leave-one-out reconstruction and the seeded corruption suite. See
`docs/evaluation.md` for what the numbers mean; the short version is that held-out
line recall is 37% and 22%, and every seeded defect is currently caught.

## 8. The lawyer-facing app

```bash
make start
```

Two processes: the API on `localhost:8000`, with its own documentation at `/docs`,
and the app on `localhost:3000`. One Ctrl-C stops both.

Seven screens, in the order the work happens: an overview, **Learn** (the sample
corpus, your markdown, or PDFs it transcribes first), **Template** (read element by
element, settle the split wordings, then approve), **Generate** (intake form built
from the template, with pin/omit per gap), **Review** (side-by-side edit with live
attribution), **Runs** (stage timeline and call trace), and **Evaluation**.
**Documentation** (under Evidence) walks the architecture visually: the three kinds
of text, the user journey, who is an agent vs code, the learn and generate maps,
conflict ranking, and what a template is.

Learning and generating are long enough to watch, so they run as jobs and stream
their stages into the page as they happen — the same stages printing in the terminal
you started it from. Both screens draw the flow as a map above the log: one step per
stage, labelled with the role that owns it and whether that role is an agent,
deterministic code or a person. The step being worked on is marked as the run moves
through it, and any step can be clicked to read what it does and what it reported —
including the steps a run has not reached, so the architecture is readable before
the first run.

The header switches between the offline stand-in and any live backend that has a
key, and turns the call cache on or off. A backend with no key is shown but
disabled, and the choice travels with each request rather than being set on the
server, so nothing you do in one browser can change what another one spends.

---

## Running against live agents

```bash
uv pip install -e ".[live]"            # or just the one you need: .[openai]
echo 'OPENAI_API_KEY=sk-...' >> .env   # or ANTHROPIC_API_KEY / GEMINI_API_KEY / CURSOR_API_KEY

.venv/bin/lps providers --check        # keys found, and whether the model IDs are current
.venv/bin/lps learn dps --provider openai
```

`provider.active: auto` in `config.yaml` means the key you supplied is picked up
without naming it, and `--provider` overrides that for one command. Each command
prints the backend before it spends anything:

```
Backend: openai (gpt-5.4-nano) - live calls, billed
```

Which model each of the four agent roles calls is `provider.backends.<name>.models`
in `config.yaml`, and `lps providers --check` will tell you if one of those IDs is
not on your plan before a run fails on it.

Every backend ships on its cheapest tier, because a full demo is 50 calls of
mostly closed-enum classification and short prose: about 85k input and 20k output
tokens, which is roughly 4 cents on OpenAI, 2 cents on Gemini and 18 cents on
Anthropic. The same run on flagship tiers costs a dollar or more. If a learn run
starts failing its contract, raise the synthesizer first — it is the one role that
has to return a large JSON object in one go, and the comments in `config.yaml`
list the next tier up for each backend with its price.

Untried. All four adapters are written against their SDKs and construct against the
installed versions, but no live call has been made, so the real structured-output
reliability of the contract layer is unmeasured. Everything in this repository was
produced offline.
