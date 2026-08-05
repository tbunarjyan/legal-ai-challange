"""The wire contract.

Requests are declared here; most responses are not, because the domain objects
are already Pydantic models and returning a `Template` or a `ValidationReport`
unchanged is both less code and a stronger guarantee - the browser sees exactly
what the pipeline produced, with no hand-written second copy to drift from it.

What is declared here is the shape of things the domain has no model for: the
rows SQLite returns, and the summaries a list view needs.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from lps.schemas import CheckResult, ConflictEvent, EditAttribution, RenderedDoc, Template

# --- requests ------------------------------------------------------------


class Backend(BaseModel):
    """Which model backend to run on, and whether to reuse recorded answers.

    Sent with every request that can spend money, so that a browser cannot bill an
    account by inheriting whatever the server was last configured with.
    """

    provider: str | None = Field(
        default=None,
        description="fake, cursor, openai, anthropic or gemini. Omit for config.yaml's active backend.",
    )
    use_cache: bool = True


class DocumentInput(BaseModel):
    """One filing to learn from, as markdown."""

    doc_id: str
    markdown: str


class LearnRequest(Backend):
    doc_type: str
    source: Literal["corpus", "uploads"] = "corpus"
    # Sent when source is "uploads": the markdown of each filing, which for a PDF
    # is what /ingest returned. Ignored for "corpus".
    documents: list[DocumentInput] = Field(default_factory=list)


class GenerateRequest(Backend):
    template_id: str
    values: dict[str, str] = Field(default_factory=dict)
    # Keyed by variable name for prose, or "block:<element_id>" to pin or omit a
    # drafted span - the same convention the renderer already reads.
    narrative: dict[str, str] = Field(default_factory=dict)
    include_optional: list[str] = Field(default_factory=list)


class ApproveRequest(BaseModel):
    approved_by: str


class FinalTextRequest(BaseModel):
    final_text: str


class PromoteRequest(BaseModel):
    force_ids: list[str] = Field(default_factory=list)


class WordingRequest(BaseModel):
    """A reviewer settling one span whose wording splits the corpus."""

    element_id: str
    text: str
    chosen_by: str


class EvaluateRequest(Backend):
    doc_type: str


# --- responses -----------------------------------------------------------


class DocTypeInfo(BaseModel):
    code: str
    label: str


class BackendInfo(BaseModel):
    name: str
    active: bool
    state: str
    needs_key: bool
    has_key: bool
    api_key_env: str | None
    models: dict[str, str]
    available: list[str] = Field(default_factory=list)
    unknown_models: list[str] = Field(default_factory=list)
    error: str = ""


class Settings(BaseModel):
    """What the UI needs to describe the system it is talking to."""

    doc_types: list[DocTypeInfo]
    providers: list[str]
    active_provider: str
    offline_provider: str
    database: str
    corpus_dir: str
    budget: dict[str, int]
    ingestion_dpi: int
    promotion_threshold: int


class TemplateSummary(BaseModel):
    template_id: str
    doc_type: str
    version: int
    status: str
    created_at: str
    approved_by: str | None = None
    learned_from: list[str] = Field(default_factory=list)
    sections: int = 0
    variables: int = 0
    locked_spans: int = 0
    generated_spans: int = 0


class RunSummary(BaseModel):
    run_id: str
    kind: str
    doc_type: str
    status: str
    calls_used: int = 0
    summary: str = ""
    started_at: str = ""
    finished_at: str | None = None


class StageRow(BaseModel):
    position: int
    stage: str
    status: str
    detail: str = ""
    at: str = ""


class CallRow(BaseModel):
    role: str
    model: str
    prompt_version: str = ""
    prompt_hash: str = ""
    cache_hit: bool = False
    attempts: int = 0
    latency_ms: int = 0
    ok: bool = True
    error: str = ""
    raw: str = ""
    at: str = ""


class RunDetail(BaseModel):
    run: RunSummary
    stages: list[StageRow]
    calls: list[CallRow]
    conflicts: list[ConflictEvent] = []


class DocumentSummary(BaseModel):
    document_id: str
    run_id: str
    template_id: str
    doc_type: str
    created_at: str
    has_final_text: bool = False


class DocumentDetail(BaseModel):
    document: DocumentSummary
    rendered: RenderedDoc
    final_text: str = ""
    checks: list[CheckResult] = Field(default_factory=list)
    template: TemplateSummary | None = None


class Attribution(BaseModel):
    kind: str
    # Empty when the diff hunk lands outside every element the renderer wrote,
    # which is what a lawyer adding a paragraph of their own looks like.
    element_id: str = ""
    before: str
    after: str
    note: str = ""


class AmendmentRow(BaseModel):
    amendment_id: str
    template_id: str
    element_id: str
    before: str
    after: str
    support: int
    status: str


class SlotCorrectionRow(BaseModel):
    """How often a lawyer had to correct one filled value, worst first."""

    element_id: str
    corrections: int
    before: str
    after: str
    last_at: str


class ReviewResult(BaseModel):
    """What recording a lawyer's edits produced."""

    attributions: list[Attribution]
    amendments: list[AmendmentRow]
    slot_corrections: list[SlotCorrectionRow] = []


class PageTranscript(BaseModel):
    number: int
    source: str
    warning: str = ""
    characters: int


class IngestedDocument(BaseModel):
    filename: str
    doc_id: str
    markdown: str
    pages: list[PageTranscript]
    warnings: list[str] = Field(default_factory=list)
    degraded: bool = False
    unreadable_regions: int = 0
    parse_error: str = ""


class IngestResult(BaseModel):
    documents: list[IngestedDocument]
    calls_used: int = 0


class ParsedSummary(BaseModel):
    doc_id: str
    title: str
    sections: int
    lines: int
    parties: list[str]


class JobHandle(BaseModel):
    """Returned as soon as a job starts, before it has done anything."""

    job_id: str
    kind: str
    status: str


class JobState(BaseModel):
    job_id: str
    kind: str
    status: str
    run_id: str = ""
    error: str = ""
    started_at: str = ""
    result: Any = None


class ExampleFacts(BaseModel):
    name: str
    path: str
    doc_type: str
    values: dict[str, str] = Field(default_factory=dict)
    narrative: dict[str, str] = Field(default_factory=dict)
    include_optional: list[str] = Field(default_factory=list)


def attribution_of(edit: EditAttribution) -> Attribution:
    """An edit the renderer cannot place has no element, and the screen still shows it."""
    return Attribution(
        kind=edit.kind,
        element_id=edit.element_id or "",
        before=edit.before,
        after=edit.after,
        note=edit.note,
    )


def template_summary(template: Template, created_at: str = "") -> TemplateSummary:
    return TemplateSummary(
        template_id=template.template_id,
        doc_type=template.doc_type,
        version=template.version,
        status=template.status,
        created_at=created_at or template.created_at,
        approved_by=template.approved_by,
        learned_from=list(template.learned_from),
        sections=len(template.sections),
        variables=len(template.variables),
        locked_spans=len(template.locked_spans()),
        generated_spans=len(template.generated_spans()),
    )
