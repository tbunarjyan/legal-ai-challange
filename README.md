<div align="center">

# Legal Pattern System

**Learn a law firm's drafting patterns from its own past filings, then draft new ones —
without a language model ever touching the legal language.**

[![CI](https://github.com/tbunarjyan/legal-ai-challange/actions/workflows/ci.yml/badge.svg)](https://github.com/tbunarjyan/legal-ai-challange/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-269%20passing-brightgreen.svg)](tests)
[![API key](https://img.shields.io/badge/API%20key-optional-success.svg)](#no-key-no-problem)

[Quick start](#quick-start) · [How it works](#how-it-works) · [The agents](#four-agents-and-everything-that-is-deliberately-not-one) · [Results](#what-it-produces-measured) · [Docs](#documentation)

</div>

<img src="docs/images/template.png" alt="The learned template, section by section, showing which lines are reproduced verbatim and which are drafted per case" width="100%">

---

## The problem

A firm's tenth dismissal protection suit is not a new document. It is the ninth one with
different names, dates and facts — the same sections in the same order, the same statutory
language, the same house style. Lawyers handle that three ways, and all three are bad:
drafting from scratch is slow, static templates are too rigid to fit a real case, and
copy-pasting last year's filing quietly carries over last year's mistakes.

The obvious fix — hand ten filings to a language model and ask for an eleventh — trades one
risk for a worse one. In a legal filing a single changed word has consequences. "The
dismissal is socially unjustified under § 1 KSchG" is not a sentence a model may paraphrase,
and no amount of instructing it to be careful makes that a guarantee.

## How it works

The system rests on one distinction. A filing is three kinds of text, and the whole design
follows from refusing to treat them the same:

| | Example | Who owns it |
|---|---|---|
| **Fixed legal language** | `- The dismissal is socially unjustified under § 1 KSchG.` | The firm. Reproduced byte for byte. |
| **Typed values** | `- Employed as {position} from {hire_date}.` | The case file. Substituted by code. |
| **Case-specific prose** | The account of what actually happened | A drafting agent, then a lawyer. |

A **renderer owns the document**. Agents never return a document — they return prose for the
specific gaps reserved for them, which the renderer drops into place. That is why "a model
cannot alter locked legal language" is a structural property of the system rather than a line
in a prompt, and why every line of the output can be traced to where it came from:

<img src="docs/images/provenance.png" alt="Every line of the generated filing coloured by origin: reproduced verbatim, filled from the case file, or drafted for this case" width="100%">

Patterns are learned **across** documents, never lifted from one. A span is only reproduced
verbatim if the filings agree on it, and how many agreed is recorded and shown — `5/5` next
to a section means all five sources had it. Anything the corpus disagrees about becomes a
slot or a gap instead. Where the filings word the same clause differently, counting cannot
settle it and nothing in the pipeline tries: the template keeps every wording, and the review
screen shows each one diffed against the others, with the filings behind it, for a named
person to choose.

### The loop

```mermaid
flowchart LR
  PDF["PDFs"] -->|"one vision call<br/>per page"| MD["markdown"]
  MD --> L
  F["past filings"] --> L["LEARN"]
  L --> T["template"]
  T --> AP(["lawyer approves"])
  CF["case facts"] --> G["GENERATE"]
  AP --> G
  G --> D["document<br/>+ provenance<br/>+ checks"]
  D --> RV(["lawyer reviews"])
  RV -->|"edits attributed<br/>to elements"| NV["new template version"]
  NV --> AP
```

A lawyer's edits are not thrown away either. Each one is attributed back to the element it
touched, and an edit the firm keeps making becomes a proposed amendment to the template —
which a human still has to approve before any future filing uses it.

## Quick start

You need Python 3.11+, [uv](https://github.com/astral-sh/uv) and [pnpm](https://pnpm.io).
Everything else installs itself.

```bash
git clone https://github.com/tbunarjyan/legal-ai-challange.git
cd legal-pattern-system
make start
```

That installs both halves, starts the API and the web app, and opens the browser. **Learn**
takes the eight sample filings, your own markdown, or PDFs it transcribes first. Then a new
case is a form — and the form only asks for what the template could not work out for itself:

<img src="docs/images/generate.png" alt="The intake form for a new case, asking only for the variables the template needs" width="100%">

Prefer the terminal?

```bash
make demo    # learn, approve, generate and check both document types
make         # every target, with what it does
```

### No key, no problem

**The whole system runs with no API key at all.** With no key present it uses a
deterministic offline provider, so the pipeline, the tests and the evaluation are
reproducible, instant and free. Try it, read the output, and decide afterwards whether to
point it at a real model.

When you do want real agents:

```bash
make live                              # installs the four SDKs, writes a .env to fill in
echo 'OPENAI_API_KEY=sk-...' >> .env   # any one of the four keys is enough
make providers                         # which backends can run, on which models
make demo-live                         # billed. PROVIDER=anthropic to pick another
```

Four backends are supported — **OpenAI**, **Anthropic**, **Gemini** and **Cursor**. Which one
runs is `provider.active` in `config.yaml`; left at `auto` it picks the first backend whose
key is set and falls back to the offline one, so whichever key you happen to have is the one
that gets used.

## Four agents, and everything that is deliberately not one

The interesting question in an agentic system is not what you give the agents. It is what you
refuse to.

| Agent | What it does | Why it cannot be code |
|---|---|---|
| **Annotator** | Labels each section with a role from a closed enum | `Witness List` and `Expert Witnesses` are the same section; no string metric knows that |
| **Synthesizer** | Names variables, writes drafting instructions, proposes invariants | `relief_sought_05__date_1` is a correct name and a useless one |
| **Drafter** | Writes one gap, given its neighbours and the case facts | This is the actual writing |
| **Critic** | Finds unsupported assertions and tone problems | Everything decidable was already decided |

Parsing, alignment, masking, support counting, rendering, arithmetic, date ordering, statute
whitelisting, repetition detection, edit attribution and all eight validators are
deterministic code — reproducible, free, instant and testable. Every claim the system makes
about a document it can also prove:

<img src="docs/images/checks.png" alt="Every check that ran against the generated filing, with what it found" width="100%">

The eight validator kinds are attached to the template as invariants during learning and
expand into one check per element they guard, which is why a filing with four lists runs more
than eight of them.

Every agent call goes through one contract layer: render the prompt, check the cache, call,
extract JSON out of prose, validate against a Pydantic schema, one repair call carrying the
validation error, one clean retry, then fail loudly. The budget counts attempts, so a run
that keeps failing its contract cannot spend without limit. Nothing is a black box — every
stage and every call is recorded and readable afterwards:

<img src="docs/images/runs.png" alt="Every run the system has done, with its stages and per-call trace" width="100%">

## What it produces, measured

On the eight sample filings, offline provider:

| | Dismissal suits (5) | Damages claims (3) |
|---|---|---|
| Sections learned | 10 | 11 |
| Fixed spans (of them locked) | 19 (7) | 12 (3) |
| Slot lines | 22 | 26 |
| Drafting gaps | 26 | 24 |
| Variables learned | 19 | 26 |
| …required at intake | 16 | 14 |
| …optional | 3 | 8 |
| …computed instead of asked | 0 | 4 |
| Invariants attached | 10 | 11 |
| In-sample coverage | 43.5% | 36.6% |
| Held-out line recall | 35.8% | 22.4% |
| Held-out citation recall | 92.0% | 91.7% |
| Seeded defects caught | 7/7 | 8/8 |

Both generated example documents pass every check with zero blockers and zero warnings.
[`docs/evaluation.md`](docs/evaluation.md) explains what those numbers do and do not mean —
in particular, why held-out recall in the thirties is the honest signal at this corpus size
rather than a disappointing one.

## Configuration

Every tunable in the system lives in one file, [`config.yaml`](config.yaml): paths, which
backend is active, the model used per agent role, spend ceilings, retry policy, and the
pattern-detection thresholds.

```yaml
provider:
  active: auto                    # auto | fake | openai | anthropic | gemini | cursor
  auto_order: [cursor, openai, anthropic, gemini]
  backends:
    openai:
      api_key_env: OPENAI_API_KEY
      models:                     # a model per agent role, not one for the system
        annotator: gpt-5.4-nano
        synthesizer: gpt-5.4-nano
        drafter: gpt-5.4-nano

induction:
  near_match_ratio: 0.88          # masked lines this similar are treated as one pattern
  min_shared_support: 2           # a line must appear in this many documents to count
  majority_support: 0.5           # below this, an element ships switched off by default
```

Every backend is set to its cheapest tier out of the box: a full `lps demo` is 50 calls,
about four cents on OpenAI. The file says which role to raise first if quality disappoints,
and why.

## Commands

```bash
lps ingest <file.pdf|dir/>           # transcribe PDFs to markdown with a vision model
lps learn [dps|cfd|all]              # induce a template from past filings
lps template list | show | approve   # read a template, approve a version
lps generate <facts.yaml>            # draft a document from case facts
lps run list | show <run-id>         # stage timeline and per-call trace
lps review apply <doc-id> <file.md>  # feed a lawyer's edits back
lps eval [dps|cfd|all]               # held-out reconstruction + corruption suite
lps calibrate [dps|cfd|all]          # sweep the variant threshold, show what each costs
lps providers [--check]              # configured backends, keys, model IDs
lps demo --reset                     # all of it, both document types
```

Every command takes `--provider fake|openai|anthropic|gemini|cursor` to override the
configured backend for one run and `--no-cache` to ignore the model-call cache, and prints
the backend it is about to use before it spends anything. `lps -v <command>` narrates every
stage and model call to the terminal as it happens.

`make` wraps the common ones: `start`, `api`, `web`, `setup`, `live`, `ingest`, `demo`,
`eval`, `calibrate`, `test`, `test-web`, `providers`, `learn`, `generate`, `reset`, `clean`.

## Project layout

```
legal-pattern-system/
├─ corpus/              8 sample filings, German employment and contract law in English
├─ web/                 the app: Next.js 16, seven screens  (see web/README.md)
├─ docs/                architecture, data analysis, walkthrough, evaluation
├─ examples/            case facts for a new dismissal suit and a new damages claim
├─ prompts/             annotator / synthesizer / drafter / critic / transcriber, versioned
├─ config.yaml          every tunable in the system
├─ tests/               269 tests, offline, ~18 seconds
└─ src/lps/
   ├─ schemas/          every structure that crosses a boundary, as Pydantic models
   ├─ ingestion/        PDF pages -> images -> markdown, one vision call per page
   ├─ parsing/          markdown -> ParsedDoc, deterministic, fails loudly
   ├─ induction/        alignment, masking, grouping, variants, coreference  (no model calls)
   ├─ templating/       builds the Template, then holds it against the sources
   ├─ agents/           the four agents, and nothing else
   ├─ provider/         the call contract, four backend adapters, the offline fake
   ├─ rendering/        template + facts + drafts -> document + provenance
   ├─ validation/       the deterministic checks, in a registry
   ├─ pipeline/         the two flows, with recorded stages
   ├─ feedback/         edit attribution and amendment promotion
   ├─ evaluation/       leave-one-out and seeded corruption
   ├─ storage/          SQLite, plus the file-backed call cache
   ├─ api/              the HTTP surface the app talks to, and the job runner behind it
   └─ cli/              the lps command line
```

## Documentation

| | |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | The agents, the contract layer, orchestration, conflict resolution, failure handling, monitoring |
| [`docs/data_analysis.md`](docs/data_analysis.md) | What is actually in the eight documents, measured, and what it forced in the design |
| [`docs/walkthrough.md`](docs/walkthrough.md) | The flow one command at a time, with real output |
| [`docs/evaluation.md`](docs/evaluation.md) | What is measured, what it means, and what is not measured |
| [`docs/questions.md`](docs/questions.md) | Pattern detection, flexibility versus legal risk, and the edge cases |
| [`web/README.md`](web/README.md) | The front end: structure, conventions, how to check it |
| [`PROGRESS.md`](PROGRESS.md) | Build status: what is verified, what is unproven, what is missing |

## Limitations

Stated plainly, because a system that drafts legal documents should not be coy about what it
cannot do.

- **Eight documents is not a corpus.** Held-out line recall of 35.8% and 22.4% is the honest
  signal at this size, not a claim of production accuracy. The method is what is on offer
  here; the numbers are what the method scores on eight files.
- **One of the four backends has been run live.** OpenAI, for both the pipeline and PDF
  transcription. Anthropic, Gemini and Cursor are written against their SDKs but have not
  been called. Every quality number above comes from the offline provider, which answers from
  the structured payload rather than by understanding prose.
- **PDF ingestion goes through a vision model**, one call per page at 96 DPI — verified on 25
  pages of real tribunal judgments and German court forms with no invented text. What it
  cannot do is see across pages, so repeated headers and footers are stripped afterwards by
  counting how many pages carry them.
- **Two values are only proved identical when two documents say so.** A dismissal date
  stated in three sentences becomes one intake field, because the filings agree on it and
  the sentences share wording; a notice date that overlaps only one other filing keeps a
  duplicate field instead. With N=5 that bar leaves duplicates behind on purpose, since a
  wrong merge renders one value into two sentences that needed two.
- **Nothing is filed.** Every document ends in a review queue, whether or not any check
  complained. That is a design decision, not a missing feature.

## Roadmap

The most useful things this does not do yet, roughly in order of what a new contributor
could pick up. [`PROGRESS.md`](PROGRESS.md) has the full list with the reasoning.

- **Generate the TypeScript client from the OpenAPI schema.** `web/lib/types.ts` is
  hand-written against the Pydantic models and drift between them is invisible to both test
  suites. FastAPI already publishes the schema; generating the types would make a whole class
  of bug impossible rather than merely tested for.
- **DOCX ingestion.** A firm's archive is PDFs and Word files. Word carries real structure, so
  this needs no vision model at all — just a different reader behind the same contract.
- **Native schema-constrained output.** OpenAI, Anthropic and Gemini can all enforce a JSON
  schema at the API, which would make the repair round mostly dead code on those three.
- **A second read of each transcribed page.** Nothing currently verifies a transcript against
  the page it came from, which leaves the misread figure invisible — the ingestion failure
  that matters most.
- **Browser tests in CI.** The flows are driven end to end in a headless browser while
  developing, but as scripts rather than as a suite that guards the screens.
- **Authentication.** The API assumes a single trusted user on localhost. Anything
  multi-tenant needs a user on every run, template and document row first.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for how to set
up, what the tests expect, and the conventions the codebase holds to. The short version:
`make test` and `make test-web` both have to pass, and neither needs an API key.

## License

[MIT](LICENSE) © Tigran Bunarjyan

The sample filings under `corpus/` are synthetic documents written for testing. They are not
real cases, and nothing in this repository is legal advice.
