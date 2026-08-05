/**
 * The shapes the Python API returns.
 *
 * Hand-written rather than generated from the OpenAPI schema, and narrowed to what
 * the UI reads. The tradeoff is deliberate: generated types would cover the whole
 * surface but would also inline every Pydantic detail, and the parts that matter
 * here - a template's three kinds of span, a check's three severities - are worth
 * stating explicitly because the UI branches on them.
 */

export type DocTypeCode = string;

export interface DocTypeInfo {
  code: DocTypeCode;
  label: string;
}

export interface Settings {
  doc_types: DocTypeInfo[];
  providers: string[];
  active_provider: string;
  offline_provider: string;
  database: string;
  corpus_dir: string;
  budget: Record<string, number>;
  ingestion_dpi: number;
  promotion_threshold: number;
}

export interface BackendInfo {
  name: string;
  active: boolean;
  state: string;
  needs_key: boolean;
  has_key: boolean;
  api_key_env: string | null;
  models: Record<string, string>;
  available: string[];
  unknown_models: string[];
  error: string;
}

// --- templates ----------------------------------------------------------

export interface Support {
  count: number;
  total: number;
}

/** Where in a source filing an element was observed. */
export interface SourceRef {
  doc_id: string;
  start_line: number;
  end_line: number;
  text: string;
}

/**
 * A span reproduced verbatim from the corpus.
 *
 * "locked" is asserted byte-for-byte after rendering and no generation step may
 * touch it. "preferred" is rendered by default but a human may drop it, because the
 * corpus itself sometimes drops it.
 */
export interface FixedSpan {
  kind: "fixed";
  element_id: string;
  text: string;
  protection: "locked" | "preferred";
  presence: "required" | "optional";
  support: Support;
  sources: SourceRef[];
  variants: string[];
  condition: string | null;
  needs_review: boolean;
  /** Who settled the wording during template review, when someone did. */
  chosen_by: string | null;
}

/** A line with typed holes the renderer fills from the case file. */
export interface SlotLine {
  kind: "slot_line";
  element_id: string;
  pattern: string;
  variables: string[];
  presence: "required" | "optional";
  support: Support;
  sources: SourceRef[];
  /** Set when the line states arithmetic over the lines above it, so the renderer
   * derives the figure instead of the intake form asking for it. */
  computes: "subtotal" | "total" | null;
}

/** A gap an agent drafts, under an instruction learned from the corpus. */
export interface GeneratedSpan {
  kind: "generated";
  element_id: string;
  instruction: string;
  required_inputs: string[];
  constraints: string[];
  style_exemplars: SourceRef[];
  support: Support;
}

export type Element = FixedSpan | SlotLine | GeneratedSpan;

/** A heading as one of the source filings actually wrote it. */
export interface TitleVariant {
  text: string;
  support: Support;
}

export interface SectionSpec {
  section_id: string;
  canonical_title: string;
  title_variants: TitleVariant[];
  presence: "required" | "optional" | "conditional";
  condition: string | null;
  support: Support;
  order_index: number;
  level: number;
  numbering: string;
  needs_review: boolean;
  content: Element[];
}

/** A value a variable took in one of the source documents, and which one. */
export interface Example {
  doc_id: string;
  value: string;
}

export type VariableType =
  | "person"
  | "company"
  | "address"
  | "date"
  | "money"
  | "statute"
  | "court"
  | "id"
  | "text";

export interface VariableSpec {
  name: string;
  type: VariableType;
  required: boolean;
  examples: Example[];
  /** Arithmetic such as "6 * monthly_salary". A suggestion, never applied silently. */
  derivation: string | null;
  /** Computed at render time, so the intake form must not ask for it. */
  computed: boolean;
  /**
   * The name the synthesiser wanted, when a source document had already given that
   * name a different value. The merge was refused and this value kept its own field.
   */
  split_from: string | null;
  note: string | null;
}

export interface Invariant {
  id: string;
  check: string;
  params: Record<string, string>;
  severity: "blocker" | "warning";
  description: string;
  /** Null for an invariant the system always applies, rather than one induced
   * from the corpus and therefore backed by a count of filings. */
  support: Support | null;
}

export interface Template {
  template_id: string;
  doc_type: string;
  version: number;
  status: "draft" | "active";
  parent_version: number | null;
  created_at: string;
  learned_from: string[];
  approved_by: string | null;
  variables: Record<string, VariableSpec>;
  sections: SectionSpec[];
  invariants: Invariant[];
  style: Record<string, unknown>;
}

export interface TemplateSummary {
  template_id: string;
  doc_type: string;
  version: number;
  status: string;
  created_at: string;
  approved_by: string | null;
  learned_from: string[];
  sections: number;
  variables: number;
  locked_spans: number;
  generated_spans: number;
}

// --- documents ----------------------------------------------------------

export interface ProvenanceEntry {
  element_id: string;
  section_id: string;
  kind: string;
  start_line: number;
  end_line: number;
}

export interface RenderedDoc {
  text: string;
  provenance: ProvenanceEntry[];
  degraded: boolean;
  computed: Record<string, string>;
}

export interface CheckResult {
  check: string;
  invariant_id: string | null;
  passed: boolean;
  severity: "blocker" | "warning";
  message: string;
  elements: string[];
}

export interface ValidationReport {
  results: CheckResult[];
}

export interface Finding {
  element_id: string;
  kind: string;
  severity: string;
  evidence: string;
  suggested_fix: string;
}

export interface DraftedSpan {
  element_id: string;
  text: string;
  facts_used: string[];
}

export interface DocumentSummary {
  document_id: string;
  run_id: string;
  template_id: string;
  doc_type: string;
  created_at: string;
  has_final_text: boolean;
}

export interface DocumentDetail {
  document: DocumentSummary;
  rendered: RenderedDoc;
  final_text: string;
  checks: CheckResult[];
  template: TemplateSummary | null;
}

export interface Attribution {
  kind: string;
  element_id: string;
  before: string;
  after: string;
  note: string;
}

export type AmendmentStatus = "pending" | "approved" | "rejected";

export interface AmendmentRow {
  amendment_id: string;
  template_id: string;
  element_id: string;
  before: string;
  after: string;
  support: number;
  status: AmendmentStatus;
}

export interface SlotCorrectionRow {
  element_id: string;
  corrections: number;
  before: string;
  after: string;
  last_at: string;
}

export interface ReviewResult {
  attributions: Attribution[];
  amendments: AmendmentRow[];
  slot_corrections: SlotCorrectionRow[];
}

// --- runs ---------------------------------------------------------------

export type StageStatus =
  | "done"
  | "degraded"
  | "failed"
  | "skipped"
  | "running";

export interface RunSummary {
  run_id: string;
  kind: string;
  doc_type: string;
  status: string;
  calls_used: number;
  summary: string;
  started_at: string;
  finished_at: string | null;
}

export interface StageRow {
  position: number;
  stage: string;
  status: StageStatus;
  detail: string;
  at: string;
}

export interface CallRow {
  role: string;
  model: string;
  prompt_version: string;
  prompt_hash: string;
  cache_hit: boolean;
  attempts: number;
  latency_ms: number;
  ok: boolean;
  error: string;
  raw: string;
  at: string;
}

export interface RunDetail {
  run: RunSummary;
  stages: StageRow[];
  calls: CallRow[];
}

// --- ingestion ----------------------------------------------------------

export interface PageTranscript {
  number: number;
  source: "vision" | "text_layer";
  warning: string;
  characters: number;
}

export interface IngestedDocument {
  filename: string;
  doc_id: string;
  markdown: string;
  pages: PageTranscript[];
  warnings: string[];
  degraded: boolean;
  unreadable_regions: number;
  parse_error: string;
}

export interface IngestResult {
  documents: IngestedDocument[];
  calls_used: number;
}

export interface ParsedSummary {
  doc_id: string;
  title: string;
  sections: number;
  lines: number;
  parties: string[];
}

// --- jobs ---------------------------------------------------------------

export interface JobHandle {
  job_id: string;
  kind: string;
  status: string;
}

export interface JobState<T = unknown> {
  job_id: string;
  kind: string;
  status: "running" | "done" | "failed";
  run_id: string;
  error: string;
  started_at: string;
  result: T | null;
}

export interface QAIssue {
  level: string;
  element_id: string;
  message: string;
}

export interface ConflictEvent {
  stage: string;
  winner: string;
  loser: string;
  subject: string;
  reason: string;
  rank: number;
}

export interface SourceAnomaly {
  doc_id: string;
  section_key: string;
  note: string;
}

export interface LearnOutcome {
  run_id: string;
  template: TemplateSummary;
  coverage: Record<string, number>;
  generated_share: Record<string, number>;
  mean_coverage: number;
  issues: QAIssue[];
  conflicts: ConflictEvent[];
  source_anomalies: SourceAnomaly[];
  dropped_docs: string[];
  calls_used: number;
}

export interface GenerateOutcome {
  run_id: string;
  document_id: string;
  escalated: boolean;
  escalation_reasons: string[];
  redrafted: string[];
  conflicts: ConflictEvent[];
  calls_used: number;
  rendered: RenderedDoc;
  validation: ValidationReport;
  critique: { findings: Finding[] };
  drafts: Record<string, DraftedSpan>;
}

// --- evaluation ---------------------------------------------------------

export interface HoldoutResult {
  doc_id: string;
  learned_from: string[];
  line_recall: number;
  slot_recall: number;
  intake_sufficiency: number;
  unfilled: string[];
  type_conformance: number;
  type_failures: string[];
  citation_recall: number;
  unknown_citations: string[];
}

export interface CorruptionResult {
  name: string;
  expected_check: string;
  detected: boolean;
  severity: string;
  message: string;
}

export interface EvaluationOutcome {
  doc_type: string;
  template_id: string;
  in_sample_coverage: number;
  holdouts: HoldoutResult[];
  corruptions: CorruptionResult[];
  skipped: string[];
  notes: string[];
  detection_rate: number;
}

export interface ExampleFacts {
  name: string;
  path: string;
  doc_type: string;
  values: Record<string, string>;
  narrative: Record<string, string>;
  include_optional: string[];
}
