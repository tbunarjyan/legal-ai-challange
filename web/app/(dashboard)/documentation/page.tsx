"use client";

import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Code2,
  FileText,
  GitBranch,
  Lock,
  PenLine,
  Puzzle,
  Scale,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { MultiAgentDiagram } from "@/components/multiagent-diagram";
import { PipelineMap } from "@/components/pipeline-map";
import type { StageKind } from "@/lib/labels";
import { GENERATE_FLOW, LEARN_FLOW } from "@/lib/pipeline";
import { cn } from "@/lib/utils";

/**
 * In-app documentation: the architecture as a visual walkthrough.
 *
 * The markdown under docs/ is for reading in the repo. This page is for someone
 * sitting in the product — a lawyer or an interviewer — who needs to see what is
 * an agent, what is code, and how a filing moves through the system without
 * opening a file.
 */

const KIND_STYLE: Record<StageKind, string> = {
  agent: "bg-primary/10 text-primary",
  code: "bg-muted text-muted-foreground",
  human: "bg-caution/15 text-caution",
};

const SECTIONS = [
  { id: "idea", label: "The idea" },
  { id: "journey", label: "User journey" },
  { id: "multiagent", label: "Multi-agent" },
  { id: "agents", label: "Who does what" },
  { id: "learn", label: "Learn flow" },
  { id: "generate", label: "Generate flow" },
  { id: "conflicts", label: "When they disagree" },
  { id: "template", label: "What a template is" },
  { id: "results", label: "What a run produces" },
  { id: "failures", label: "When things fail" },
  { id: "limits", label: "Limits" },
] as const;

/** Offline demo numbers — `make demo` / `lps eval all`. Keep in sync with PROGRESS.md. */
const RESULTS = {
  dps: {
    label: "Dismissal protection (5 filings)",
    sections: 10,
    locked: "19 fixed (7 locked)",
    slots: 22,
    gaps: 26,
    intake: 19,
    coverage: "49%",
    qa: 8,
    recall: "37%",
    generate: "0 blockers",
  },
  cfd: {
    label: "Claim for damages (3 filings)",
    sections: 11,
    locked: "12 fixed (3 locked)",
    slots: 21,
    gaps: 22,
    intake: 16,
    coverage: "38%",
    qa: 9,
    recall: "22%",
    generate: "0 blockers",
  },
} as const;

const SAMPLE_CONFLICTS = [
  {
    stage: "TEMPLATE_QA",
    winner: "Corpus",
    loser: "Synthesizer",
    subject: "legal_grounds.02",
    reason:
      "Support corrected to 2/5. Demoted out of the default document and unlocked — a firm-wide lock needs unanimity.",
  },
  {
    stage: "BUILD_TEMPLATE",
    winner: "Corpus",
    loser: "Synthesizer",
    subject: "witness_list titles",
    reason:
      "Annotator mapped Witness List (4/5) and Expert Witnesses (1/5) to one role. Pattern detect kept both titles as variants; string similarity alone would have split them.",
  },
  {
    stage: "VALIDATE",
    winner: "Validators",
    loser: "Critic",
    subject: "locked_spans / arithmetic",
    reason:
      "If the critic approves a draft whose subtotals do not add up, the document is still blocked. Soft findings cannot clear a hard check.",
  },
] as const;

const FAILURES = [
  {
    fail: "Annotator fails on one filing",
    response: "Drop that filing; learn from the rest",
    why: "N−1 documents still form a pattern",
  },
  {
    fail: "Annotator fails on all but one",
    response: "Abort the learn run",
    why: "One filing is a copy, not a pattern",
  },
  {
    fail: "Synthesizer fails",
    response: "Abort — no template saved",
    why: "Without names and gap instructions there is nothing usable to approve",
  },
  {
    fail: "Drafter fails on one gap",
    response: "Leave a visible [DRAFTING FAILED] hole; escalate",
    why: "A hole a lawyer sees beats a plausible invention",
  },
  {
    fail: "Critic fails",
    response: "Escalate as unreviewed by QA",
    why: "Absence of criticism is not approval",
  },
  {
    fail: "Budget exceeded / contract never satisfied",
    response: "Halt; keep the partial artifact and the call trace",
    why: "Cost ceilings must bind; a debuggable failure beats a guess",
  },
] as const;

const LIMITS = [
  {
    title: "Eight filings is not a corpus",
    body: "Held-out line recall is 37% (dismissal) and 22% (damages). That is the honest generalisation signal at this size — reported, not hidden.",
  },
  {
    title: "Pattern detect is code, not embeddings",
    body: "Clause variants are merged in a token space weighted by this batch. Synonyms like dismissed / terminated still need an embedding model behind the same protocol.",
  },
  {
    title: "Providers are unequal in proof",
    body: "OpenAI has been run live end-to-end. Anthropic, Gemini and Cursor adapters are written and unit-tested via a stub; the offline fake provider makes demos and CI reproducible.",
  },
  {
    title: "No case-law research",
    body: "When a case needs precedent beyond the learned template, the system escalates to the lawyer rather than invent a citation.",
  },
] as const;

const AGENTS = [
  {
    name: "Annotator",
    kind: "agent" as const,
    why: "Judgement",
    in: "One parsed filing",
    out: "Role per section",
    does: "Labels what each section is for. Needed because Witness List and Expert Witnesses are the same section — no string metric knows that.",
  },
  {
    name: "Pattern detect",
    kind: "code" as const,
    why: "Bookkeeping",
    in: "Annotated batch",
    out: "Clusters + support",
    does: "Aligns filings, masks values, counts agreement, coreferences one date across sentences. Deterministic on purpose: the same corpus always yields the same pattern.",
  },
  {
    name: "Synthesizer",
    kind: "agent" as const,
    why: "Judgement",
    in: "Induction result",
    out: "Names + instructions",
    does: "Names variables a lawyer can read and writes drafting instructions for each gap. Identity of values was already settled by the documents.",
  },
  {
    name: "Drafter",
    kind: "agent" as const,
    why: "Writing",
    in: "One gap + case facts",
    out: "Prose for that gap",
    does: "Writes only the reserved gaps. Never receives locked legal language as editable text.",
  },
  {
    name: "Critic",
    kind: "agent" as const,
    why: "Judgement",
    in: "Drafted spans",
    out: "Findings",
    does: "Reports soft failures validators cannot decide. Reports only — never rewrites. Pinned lawyer text is skipped.",
  },
  {
    name: "Validators / Template QA",
    kind: "code" as const,
    why: "Proof",
    in: "Rendered text / sources",
    out: "Pass / block / override",
    does: "Locked text, slots, dates, arithmetic, citations. Evidence can overrule the synthesizer; validators outrank every agent.",
  },
];

const JOURNEY = [
  {
    step: "1",
    title: "Upload past filings",
    href: "/learn",
    body: "Sample corpus, PDFs, or markdown. Patterns are learned across the batch, never from one filing alone.",
  },
  {
    step: "2",
    title: "System learns a template",
    href: "/learn",
    body: "Annotator and synthesizer where judgement is needed; pattern detection counts agreement in code.",
  },
  {
    step: "3",
    title: "Lawyer approves",
    href: "/template",
    body: "Settle split wordings, then approve by name. The system never activates its own template.",
  },
  {
    step: "4",
    title: "Enter a new case",
    href: "/generate",
    body: "Typed case facts — not another PDF. Slots fill by code; the drafter writes the gaps.",
  },
  {
    step: "5",
    title: "Review and improve",
    href: "/review",
    body: "Every line has provenance. Edits are attributed to the template element that produced them; a repeated fixed-span edit becomes a new draft version that still needs approval.",
  },
];

// The order in src/lps/conflicts.py, with the same numbers. `resolve()` refuses to
// record a resolution that inverts it, so this list is not a description of intent.
const RANK = [
  {
    rank: 0,
    name: "Named lawyer",
    detail:
      "Approves the template and every document, and can overrule the corpus itself. Last to act, first in authority.",
  },
  {
    rank: 1,
    name: "Corpus",
    detail:
      "What the source filings actually contain. Replaces wording no filing carries and corrects support the synthesizer claimed.",
  },
  {
    rank: 2,
    name: "Validators",
    detail:
      "Locked text, required slots, date order, arithmetic, citations. Never argued away.",
  },
  {
    rank: 3,
    name: "Pipeline",
    detail:
      "Mechanical fact, such as a call that failed. Nothing to debate with.",
  },
  {
    rank: 4,
    name: "Critic",
    detail:
      "A model reviewing another model's prose. Can force one redraft, cannot clear a blocker.",
  },
  {
    rank: 5,
    name: "Drafter",
    detail: "Writes prose into a gap, and only into the gap it was given.",
  },
  {
    rank: 6,
    name: "Synthesizer",
    detail:
      "Names variables and writes instructions. Everything it claims about the corpus is re-checked against it.",
  },
];

export default function DocumentationPage() {
  const [focus, setFocus] = useState<string>("idea");

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Documentation"
        subtitle="How the system is put together: what is an agent, what is deterministic code, and how a filing moves from past examples to a reviewed draft. Click a section in the map or a role card to focus it."
      />

      <nav className="mb-8 flex flex-wrap gap-1.5">
        {SECTIONS.map((section) => (
          <a
            key={section.id}
            href={`#${section.id}`}
            onClick={() => setFocus(section.id)}
            className={cn(
              "rounded-md border px-2.5 py-1 text-xs transition-colors hover:border-primary/40",
              focus === section.id
                ? "border-primary bg-primary/5 text-primary"
                : "text-muted-foreground",
            )}
          >
            {section.label}
          </a>
        ))}
      </nav>

      <section id="idea" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={Scale}
          title="The idea the design rests on"
          body="A filing is three kinds of text. Treating them the same is where legal drafting systems go wrong — so the template separates them, and the renderer (not any agent) owns the final document."
        />
        <div className="grid gap-3 md:grid-cols-3">
          <TextKind
            icon={Lock}
            tone="text-verified"
            title="Fixed legal language"
            example="The dismissal is socially unjustified under § 1 KSchG."
            owner="The firm — reproduced byte for byte"
            who="code"
          />
          <TextKind
            icon={Puzzle}
            tone="text-primary"
            title="Typed values"
            example="Employed as {position} from {hire_date}."
            owner="The case file — substituted by code"
            who="code"
          />
          <TextKind
            icon={PenLine}
            tone="text-drafted"
            title="Case-specific prose"
            example="What actually happened in this dismissal."
            owner="Drafter agent, then a lawyer"
            who="agent"
          />
        </div>
        <p className="mt-4 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          That split is why “a model cannot alter locked legal language” is a
          property of the architecture, not a line in a prompt. Agents only ever
          return prose for the gaps reserved for them.
        </p>
      </section>

      <section id="journey" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={GitBranch}
          title="End-to-end user journey"
          body="What the lawyer does, in order. Each step links into the live screen."
        />
        <ol className="relative space-y-0">
          {JOURNEY.map((item, index) => (
            <li key={item.step} className="relative flex gap-4 pb-6 last:pb-0">
              {index < JOURNEY.length - 1 && (
                <span
                  aria-hidden
                  className="absolute top-8 left-[15px] h-[calc(100%-1.5rem)] w-px bg-border"
                />
              )}
              <span className="relative z-10 flex size-8 shrink-0 items-center justify-center rounded-full border border-primary/30 bg-primary/5 font-mono text-primary text-xs">
                {item.step}
              </span>
              <div className="min-w-0 flex-1 rounded-lg border bg-card px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-medium text-sm">{item.title}</h3>
                  <Link
                    href={item.href}
                    className="ml-auto flex items-center gap-1 text-primary text-xs hover:underline"
                  >
                    Open <ArrowRight className="size-3" />
                  </Link>
                </div>
                <p className="mt-1 text-muted-foreground text-xs leading-relaxed">
                  {item.body}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section id="multiagent" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={Workflow}
          title="Multi-agent architecture"
          body="Same idea as a main-agent orchestration diagram: one orchestrator enclosure, ports to shared memory / model / contract, then sub-agents and tools below. Click any node. Agents do not chat with each other and do not keep their own memory — the pipeline routes through the contract layer; SQLite is shared state the orchestrator owns."
        />
        <MultiAgentDiagram />
      </section>

      <section id="agents" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={Bot}
          title="Who does what"
          body="Four LLM agents where judgement or writing is required. Pattern detection and most QA are deterministic code — specialized roles in the architecture, not model calls. Click a card for the short contract."
        />
        <div className="mb-3 flex flex-wrap gap-3 text-[11px] text-muted-foreground">
          {(
            [
              ["agent", "LLM agent — judgement or writing"],
              ["code", "Deterministic — reproducible and free"],
              ["human", "Named person — nobody else may decide"],
            ] as const
          ).map(([kind, hint]) => (
            <span key={kind} className="flex items-center gap-1.5">
              <span
                className={cn(
                  "rounded px-1.5 py-0.5 font-medium uppercase tracking-wide",
                  KIND_STYLE[kind],
                )}
              >
                {kind}
              </span>
              {hint}
            </span>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {AGENTS.map((role) => (
            <RoleCard key={role.name} role={role} />
          ))}
        </div>
      </section>

      <section id="learn" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={Code2}
          title="Learn flow"
          body="Past filings in, a draft template out. Pattern detect is the learning step: it counts what the filings agree on. Agents label and name; they do not invent the pattern."
        />
        <PipelineMap flow={LEARN_FLOW} stages={[]} status="idle" />
        <p className="mt-3 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          On the{" "}
          <Link href="/learn" className="text-primary hover:underline">
            Learn
          </Link>{" "}
          screen the same map lights up live as stages complete. Click any step
          here to read what it does.
        </p>
      </section>

      <section id="generate" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={FileText}
          title="Generate flow"
          body="Template + case facts in, a document awaiting review out. Validators run before the critic and again after any redraft, so a model is never the last word on something that can be decided."
        />
        <PipelineMap flow={GENERATE_FLOW} stages={[]} status="idle" />
        <p className="mt-3 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          A new case is entered as structured facts on{" "}
          <Link href="/generate" className="text-primary hover:underline">
            Generate
          </Link>
          — not uploaded as another PDF. Upload is for learning from past work.
        </p>
      </section>

      <section id="conflicts" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={ShieldCheck}
          title="When parts disagree"
          body="Disagreement is resolved by rank, not by agents negotiating. One module holds the order and refuses to record a resolution that inverts it, so a drafter cannot be written down as having overruled a validator. Every resolution is stored with the run, rank included."
        />
        <div className="overflow-hidden rounded-lg border bg-card">
          {RANK.map((item, index) => (
            <div
              key={item.rank}
              className={cn(
                "flex gap-4 px-4 py-3",
                index > 0 && "border-t",
                item.rank === 0 && "bg-caution/[0.04]",
              )}
            >
              <span
                className={cn(
                  "flex size-7 shrink-0 items-center justify-center rounded-full font-mono text-xs",
                  item.rank === 0 && "bg-caution/20 text-caution",
                  item.rank === 1 && "bg-verified/15 text-verified",
                  (item.rank === 2 || item.rank === 3) &&
                    "bg-muted text-muted-foreground",
                  item.rank >= 4 && "bg-primary/10 text-primary",
                )}
              >
                {item.rank}
              </span>
              <div className="min-w-0">
                <div className="font-medium text-sm">{item.name}</div>
                <p className="mt-0.5 text-muted-foreground text-xs leading-relaxed">
                  {item.detail}
                </p>
              </div>
              {index < RANK.length - 1 && (
                <ArrowRight className="mt-1.5 ml-auto size-3.5 shrink-0 rotate-90 text-muted-foreground/40" />
              )}
            </div>
          ))}
        </div>
        <p className="mt-3 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          Out of scope on purpose: case-law research and precedent search. When
          a case needs that, the system escalates to the lawyer rather than
          invent a citation.
        </p>
      </section>

      <section id="template" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={Puzzle}
          title="What a template is"
          body="The central artifact. Every element carries support (how many filings back it) and sources (which lines). That is how a lawyer can ask why the system believes something is firm standard."
        />
        <div className="grid gap-3 md:grid-cols-3">
          <AnatomyCard
            icon={Lock}
            title="FixedSpan"
            bits={["text", "locked | preferred", "support", "variants"]}
            note="Firm language. Locked spans are asserted byte-for-byte after rendering."
          />
          <AnatomyCard
            icon={Puzzle}
            title="SlotLine"
            bits={["pattern with {placeholders}", "variables", "computes?"]}
            note="Same sentence across filings; values come from intake or are computed."
          />
          <AnatomyCard
            icon={PenLine}
            title="GeneratedSpan"
            bits={["instruction", "required_inputs", "style_exemplars"]}
            note="The only place a model may produce new text. The instruction is what the Generate form shows."
          />
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link
            href="/template"
            className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs hover:border-primary/40"
          >
            Open Template <ArrowRight className="size-3" />
          </Link>
          <Link
            href="/evaluation"
            className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs hover:border-primary/40"
          >
            Open Evaluation <ArrowRight className="size-3" />
          </Link>
          <Link
            href="/runs"
            className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs hover:border-primary/40"
          >
            Open Runs <ArrowRight className="size-3" />
          </Link>
        </div>
      </section>

      <section id="results" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={FileText}
          title="What a run produces"
          body="Measured on the sample corpus with the offline provider — reproducible with make demo and lps eval all. These numbers are the proof that multi-document learning and evidence-over-model actually fire."
        />
        <div className="grid gap-3 md:grid-cols-2">
          {([RESULTS.dps, RESULTS.cfd] as const).map((row) => (
            <div
              key={row.label}
              className="overflow-hidden rounded-lg border bg-card"
            >
              <div className="border-b px-4 py-2.5 font-medium text-sm">
                {row.label}
              </div>
              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 px-4 py-3 text-xs">
                {(
                  [
                    ["Sections", row.sections],
                    ["Fixed / locked", row.locked],
                    ["Slot lines", row.slots],
                    ["Drafting gaps", row.gaps],
                    ["Intake fields", row.intake],
                    ["In-sample coverage", row.coverage],
                    ["QA corrections", row.qa],
                    ["Held-out recall", row.recall],
                    ["Generated doc", row.generate],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-muted-foreground">{k}</dt>
                    <dd className="font-mono text-right">{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>

        <h3 className="mt-6 mb-2 font-medium text-sm">
          Concrete multi-document learning
        </h3>
        <p className="mb-3 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          Four dismissal filings title a section{" "}
          <span className="font-mono text-foreground">Witness List</span>; one
          writes{" "}
          <span className="font-mono text-foreground">Expert Witnesses</span>.
          The annotator maps both to the same role; pattern detect keeps one
          section with two title variants and 5/5 support. That merge is why the
          annotator exists — and it is pinned by a test.
        </p>

        <h3 className="mt-6 mb-2 font-medium text-sm">
          Sample conflict resolutions
        </h3>
        <p className="mb-3 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          Real shapes of disagreement the pipeline records on a learn or generate
          run. The ranking above is not aspirational — each of these is enforced.
        </p>
        <div className="overflow-hidden rounded-lg border bg-card">
          <div className="hidden grid-cols-[7rem_5.5rem_5.5rem_1fr] gap-2 border-b bg-muted/40 px-3 py-2 font-medium text-[10px] text-muted-foreground uppercase tracking-wide sm:grid">
            <span>Stage</span>
            <span>Winner</span>
            <span>Loser</span>
            <span>What happened</span>
          </div>
          {SAMPLE_CONFLICTS.map((row, index) => (
            <div
              key={`${row.stage}-${row.subject}`}
              className={cn(
                "grid gap-1 px-3 py-3 text-xs sm:grid-cols-[7rem_5.5rem_5.5rem_1fr] sm:gap-2",
                index > 0 && "border-t",
              )}
            >
              <div className="font-mono text-[11px]">{row.stage}</div>
              <div className="text-verified">{row.winner}</div>
              <div className="text-muted-foreground">{row.loser}</div>
              <div>
                <div className="font-medium">{row.subject}</div>
                <p className="mt-0.5 text-muted-foreground leading-relaxed">
                  {row.reason}
                </p>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link
            href="/learn"
            className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs hover:border-primary/40"
          >
            Run Learn live <ArrowRight className="size-3" />
          </Link>
          <Link
            href="/generate"
            className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs hover:border-primary/40"
          >
            Run Generate live <ArrowRight className="size-3" />
          </Link>
        </div>
      </section>

      <section id="failures" className="mb-12 scroll-mt-6">
        <SectionTitle
          icon={AlertTriangle}
          title="When things fail"
          body="Degradation is decided per stage by what that stage’s output is for. Most of the system degrades; the parts where degrading would produce something misleading abort instead."
        />
        <div className="overflow-hidden rounded-lg border bg-card">
          <div className="grid grid-cols-[1.2fr_1fr_1fr] gap-3 border-b bg-muted/40 px-4 py-2 font-medium text-[10px] text-muted-foreground uppercase tracking-wide max-md:hidden">
            <span>Failure</span>
            <span>Response</span>
            <span>Why</span>
          </div>
          {FAILURES.map((row) => (
            <div
              key={row.fail}
              className="grid gap-1 border-t px-4 py-3 text-xs md:grid-cols-[1.2fr_1fr_1fr] md:gap-3"
            >
              <div className="font-medium">{row.fail}</div>
              <div>{row.response}</div>
              <div className="text-muted-foreground leading-relaxed">
                {row.why}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section id="limits" className="mb-8 scroll-mt-6">
        <SectionTitle
          icon={ShieldCheck}
          title="Limits — stated on purpose"
          body="A design is only useful if its edges are visible. These are the ones that matter for this submission."
        />
        <div className="grid gap-3 sm:grid-cols-2">
          {LIMITS.map((item) => (
            <div
              key={item.title}
              className="rounded-lg border bg-card px-4 py-3"
            >
              <div className="font-medium text-sm">{item.title}</div>
              <p className="mt-1.5 text-muted-foreground text-xs leading-relaxed">
                {item.body}
              </p>
            </div>
          ))}
        </div>
        <p className="mt-4 max-w-3xl text-muted-foreground text-xs leading-relaxed">
          Reproduce everything offline:{" "}
          <span className="font-mono text-foreground">make demo</span>,{" "}
          <span className="font-mono text-foreground">make eval</span>,{" "}
          <span className="font-mono text-foreground">make test</span>. Longer
          design notes live in{" "}
          <span className="font-mono text-foreground">docs/architecture.md</span>{" "}
          and{" "}
          <span className="font-mono text-foreground">docs/questions.md</span>.
        </p>
      </section>
    </div>
  );
}

function SectionTitle({
  icon: Icon,
  title,
  body,
}: {
  icon: typeof Scale;
  title: string;
  body: string;
}) {
  return (
    <div className="mb-4">
      <h2 className="flex items-center gap-2 font-medium text-base">
        <Icon className="size-4 text-primary" />
        {title}
      </h2>
      <p className="mt-1 max-w-3xl text-muted-foreground text-sm leading-relaxed">
        {body}
      </p>
    </div>
  );
}

function TextKind({
  icon: Icon,
  tone,
  title,
  example,
  owner,
  who,
}: {
  icon: typeof Lock;
  tone: string;
  title: string;
  example: string;
  owner: string;
  who: StageKind;
}) {
  return (
    <div className="rounded-lg border bg-card px-4 py-4">
      <div className="flex items-center gap-2">
        <Icon className={cn("size-4", tone)} />
        <span className="font-medium text-sm">{title}</span>
        <span
          className={cn(
            "ml-auto rounded px-1.5 py-0.5 font-medium text-[10px] uppercase tracking-wide",
            KIND_STYLE[who],
          )}
        >
          {who}
        </span>
      </div>
      <p className="mt-3 border-border border-l-2 pl-3 font-serif text-[13px] italic leading-relaxed">
        {example}
      </p>
      <p className="mt-3 text-muted-foreground text-xs">{owner}</p>
    </div>
  );
}

function RoleCard({ role }: { role: (typeof AGENTS)[number] }) {
  const [open, setOpen] = useState(false);
  const KindIcon = role.kind === "agent" ? Bot : Code2;

  return (
    <button
      type="button"
      onClick={() => setOpen((current) => !current)}
      aria-expanded={open}
      className={cn(
        "rounded-lg border bg-card px-4 py-3 text-left transition-colors hover:border-primary/40",
        open && "border-primary/40 ring-2 ring-primary/20",
      )}
    >
      <div className="flex items-start gap-2">
        <KindIcon
          className={cn(
            "mt-0.5 size-4 shrink-0",
            role.kind === "agent" ? "text-primary" : "text-muted-foreground",
          )}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-sm">{role.name}</span>
            <span
              className={cn(
                "rounded px-1.5 py-0.5 font-medium text-[10px] uppercase tracking-wide",
                KIND_STYLE[role.kind],
              )}
            >
              {role.kind}
            </span>
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">{role.why}</p>
        </div>
      </div>
      {open && (
        <div className="mt-3 space-y-2 border-t pt-3 text-xs">
          <p className="leading-relaxed">{role.does}</p>
          <div className="grid grid-cols-2 gap-2 text-[11px] text-muted-foreground">
            <div>
              <div className="font-medium text-foreground">In</div>
              {role.in}
            </div>
            <div>
              <div className="font-medium text-foreground">Out</div>
              {role.out}
            </div>
          </div>
        </div>
      )}
    </button>
  );
}

function AnatomyCard({
  icon: Icon,
  title,
  bits,
  note,
}: {
  icon: typeof Lock;
  title: string;
  bits: string[];
  note: string;
}) {
  return (
    <div className="rounded-lg border bg-card px-4 py-4">
      <div className="flex items-center gap-2">
        <Icon className="size-4 text-primary" />
        <span className="font-mono text-sm">{title}</span>
      </div>
      <ul className="mt-3 space-y-1 font-mono text-[11px] text-muted-foreground">
        {bits.map((bit) => (
          <li key={bit}>· {bit}</li>
        ))}
      </ul>
      <p className="mt-3 text-xs leading-relaxed">{note}</p>
    </div>
  );
}
