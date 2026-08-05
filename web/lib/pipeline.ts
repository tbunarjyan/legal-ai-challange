/**
 * The two flows, described for a reader rather than for the runtime.
 *
 * The backend records a stage name and a one-line detail per stage; that is enough
 * to see what happened but not enough to see the architecture. This file adds what
 * a stage is for, who runs it, and what it hands to the next one, so the map on the
 * Learn and Generate screens explains the system before it has run once — and, when
 * it has, shows exactly where the run is standing.
 *
 * Stage names must match `record_stage` in src/lps/pipeline/*.py.
 */

import type { StageKind } from "@/lib/labels";

export interface FlowNode {
  /** As recorded by the backend, so live stage rows can be matched to it. */
  stage: string;
  label: string;
  kind: StageKind;
  /** Who does the work: a named agent role, deterministic code, or a person. */
  actor: string;
  /** What it does, and why it is an agent's job or code's job. */
  does: string;
  /** Set when the stage fans out into one call per document or per gap. */
  fanout?: string;
}

export const LEARN_FLOW: FlowNode[] = [
  {
    stage: "INGEST",
    label: "Ingest",
    kind: "code",
    actor: "deterministic code",
    does: "Collects the filings to learn from. PDFs are transcribed page by page by a vision model first; markdown is taken as it stands.",
  },
  {
    stage: "PARSE",
    label: "Parse",
    kind: "code",
    actor: "deterministic code",
    does: "Splits each filing into headings, lines and numbered items, keeping line numbers so every later claim can point back at a source line.",
  },
  {
    stage: "ANNOTATE",
    label: "Annotate",
    kind: "agent",
    actor: "annotator agent",
    fanout: "one call per filing, run in parallel",
    does: "Reads one filing and labels what each section is for, which lines look like firm boilerplate, and which carry case-specific values. This is judgement about legal prose, so it is an agent. A filing whose annotation fails is dropped from the batch rather than allowed to distort the pattern.",
  },
  {
    stage: "PATTERN_DETECT",
    label: "Pattern detect",
    kind: "code",
    actor: "deterministic code",
    does: "Aligns the annotated filings against each other and counts what they agree on: section clusters, lines repeated across filings, typed values that vary, and which placeholders are the same value. This is the pattern-learning step, and it is deterministic on purpose — counting is bookkeeping, not judgement. An LLM here would make the same corpus yield a different pattern tomorrow; code makes every element carry a support count you can defend.",
  },
  {
    stage: "SYNTHESIZE",
    label: "Synthesize",
    kind: "agent",
    actor: "synthesizer agent",
    does: "Names what the alignment found and proposes the canonical phrasing where filings differ: a variable a lawyer recognises as plaintiff_hire_date, an instruction for each gap. Naming and phrasing need judgement; the evidence itself was already counted.",
  },
  {
    stage: "BUILD_TEMPLATE",
    label: "Build template",
    kind: "code",
    actor: "deterministic code",
    does: "Assembles the template: fixed spans, slot lines, gaps for drafting, and the invariants induced from the corpus. Nothing is invented here — each element is one thing the alignment found, wearing the name the synthesizer gave it.",
  },
  {
    stage: "TEMPLATE_QA",
    label: "Template QA",
    kind: "code",
    actor: "deterministic code",
    does: "Checks every span back against the source filings. This is where evidence overrules the synthesizer: wording no filing contains is replaced with wording one did, wrong support counts are corrected, and a span locked without full support is unlocked. Each override is recorded as a conflict resolution.",
  },
  {
    stage: "AWAITING_REVIEW",
    label: "Awaiting review",
    kind: "human",
    actor: "a named lawyer",
    does: "The template is stored as a draft. A person settles the wordings the filings disagreed on and approves the version — the system never approves its own template.",
  },
];

export const GENERATE_FLOW: FlowNode[] = [
  {
    stage: "INTAKE",
    label: "Intake",
    kind: "code",
    actor: "deterministic code",
    does: "Takes the case values and the per-gap case material. The form asks only for what the template needs and never for a figure the document computes.",
  },
  {
    stage: "FILL_SLOTS",
    label: "Fill slots",
    kind: "code",
    actor: "deterministic code",
    does: "Substitutes the case values into the learned slot lines and computes derived figures. No model touches a name, a date or an amount.",
  },
  {
    stage: "DRAFT",
    label: "Draft",
    kind: "agent",
    actor: "drafting agent",
    fanout: "one call per gap, run in parallel",
    does: "Writes the prose for each gap under the instruction learned for it, seeing the lines on either side so it does not repeat them. Gaps the lawyer pinned are taken verbatim instead.",
  },
  {
    stage: "VALIDATE",
    label: "Validate",
    kind: "code",
    actor: "deterministic code",
    does: "Runs the template's invariants on the rendered document: locked text intact, required values present, dates in order, arithmetic consistent, citations known. A validator outranks every agent, so a blocker is never argued away.",
  },
  {
    stage: "CRITIQUE",
    label: "Critique",
    kind: "agent",
    actor: "critic agent",
    does: "Reviews the drafted prose for the things a check cannot decide: unsupported assertions, tone that does not match the firm, a gap that answers the wrong question. The critic reports; it does not rewrite.",
  },
  {
    stage: "REDRAFT",
    label: "Redraft",
    kind: "agent",
    actor: "drafting agent",
    does: "One targeted retry of the flagged gaps, carrying the findings that rejected the previous attempt. At most once, so the cost is bounded and two agents cannot oscillate.",
  },
  {
    stage: "REVALIDATE",
    label: "Revalidate",
    kind: "code",
    actor: "deterministic code",
    does: "Re-runs every check on the redrafted document, so a model is never the last word on a property that can be decided deterministically.",
  },
  {
    stage: "AWAITING_REVIEW",
    label: "Awaiting review",
    kind: "human",
    actor: "a named lawyer",
    does: "Every document goes to a lawyer, clean or not; a clean one simply arrives with no reasons attached. Their edits are attributed back to the elements that produced the text, which is how the template improves.",
  },
];
