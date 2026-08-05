/**
 * Turning the system's internal names into something a lawyer can read.
 *
 * Variable names are written by the synthesiser agent and stage names by the
 * pipeline, so both arrive as `plaintiff_employee_id` and `TEMPLATE_QA`. Showing
 * them raw is how a form ends up asking for "plaintiff employee id".
 */

/** Words that are initialisms, so lower-casing them would be wrong. */
const INITIALISMS = new Set(["id", "hr", "qa", "vat", "iban", "eu", "gmbh"]);

/** Abbreviations with a conventional written form. */
const ABBREVIATIONS = new Map([
  ["no", "No."],
  ["nr", "Nr."],
]);

/**
 * Who executes a pipeline stage: an LLM agent, deterministic code, or a human.
 * Pattern detection and most QA are code on purpose — not "agents" by another name.
 */
export type StageKind = "agent" | "code" | "human";

const STAGE_KIND: Record<string, StageKind> = {
  INGEST: "code",
  PARSE: "code",
  ANNOTATE: "agent",
  PATTERN_DETECT: "code",
  ALIGN_INDUCE: "code",
  SYNTHESIZE: "agent",
  BUILD_TEMPLATE: "code",
  TEMPLATE_QA: "code",
  AWAITING_REVIEW: "human",
  INTAKE: "code",
  FILL_SLOTS: "code",
  DRAFT: "agent",
  VALIDATE: "code",
  CRITIQUE: "agent",
  REDRAFT: "agent",
  REVALIDATE: "code",
};

export function stageKind(stage: string): StageKind {
  return STAGE_KIND[stage] ?? "code";
}

/**
 * `plaintiff_employee_id` -> "Plaintiff employee ID", `TEMPLATE_QA` -> "Template QA".
 *
 * Only the first word is capitalised: a form of sentence-cased labels is easier to
 * scan than Title Case On Every Word, and it reads as prose next to the hint text.
 */
export function humanize(name: string): string {
  const words = name.split(/[_\s]+/).filter(Boolean);

  return words
    .map((word, index) => {
      const lower = word.toLowerCase();
      if (INITIALISMS.has(lower)) return lower.toUpperCase();
      if (ABBREVIATIONS.has(lower)) return ABBREVIATIONS.get(lower) as string;
      if (/^\d+$/.test(lower)) return lower;
      return index === 0
        ? lower.charAt(0).toUpperCase() + lower.slice(1)
        : lower;
    })
    .join(" ");
}

/** The same, for a list of names read as a sentence fragment. */
export function humanizeList(names: string[]): string {
  return names.map(humanize).join(", ");
}
