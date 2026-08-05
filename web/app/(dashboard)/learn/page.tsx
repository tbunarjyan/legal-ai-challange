"use client";

import {
  AlertTriangle,
  ArrowRight,
  FileText,
  FolderOpen,
  Loader2,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { ConflictTable } from "@/components/conflict-table";
import { type Column, DataGrid } from "@/components/data-grid";
import { Metric, MetricRow, percent } from "@/components/metric";
import { PageHeader } from "@/components/page-header";
import { DocTypePicker } from "@/components/pickers";
import { PipelineMap } from "@/components/pipeline-map";
import { StageTimeline } from "@/components/stage-timeline";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { notify } from "@/components/ui/notification";
import { useJob } from "@/hooks/use-job";
import { api } from "@/lib/api";
import { LEARN_FLOW } from "@/lib/pipeline";
import type {
  IngestedDocument,
  LearnOutcome,
  ParsedSummary,
  QAIssue,
  SourceAnomaly,
} from "@/lib/types";
import { cn } from "@/lib/utils";

type Source = "corpus" | "pdf" | "markdown";

const SOURCES: { id: Source; label: string; hint: string }[] = [
  { id: "corpus", label: "Sample corpus", hint: "The filings already on disk" },
  {
    id: "pdf",
    label: "Upload PDFs",
    hint: "Read by a vision model, page by page",
  },
  {
    id: "markdown",
    label: "Upload markdown",
    hint: "Already-transcribed filings",
  },
];

export default function LearnPage() {
  const { choice, docTypeLabel, settings } = useBackend();
  const [docType, setDocType] = useState("");
  const [source, setSource] = useState<Source>("corpus");
  const [corpus, setCorpus] = useState<ParsedSummary[]>([]);
  const [uploaded, setUploaded] = useState<IngestedDocument[]>([]);
  const [ingesting, setIngesting] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const job = useJob<LearnOutcome>();
  const resetJob = job.reset;

  useEffect(() => {
    if (!docType && settings?.doc_types.length)
      setDocType(settings.doc_types[0].code);
  }, [settings, docType]);

  // Changing document type clears the last result on purpose: a template learned
  // for one kind of filing says nothing about another.
  useEffect(() => {
    if (!docType) return;
    setUploaded([]);
    resetJob();
    api
      .corpus(docType)
      .then(setCorpus)
      .catch(() => setCorpus([]));
  }, [docType, resetJob]);

  const readable =
    source === "corpus"
      ? corpus.length
      : uploaded.filter((doc) => !doc.parse_error).length;
  const enough = readable >= 2;

  const upload = useCallback(
    async (files: FileList | null) => {
      if (!files?.length) return;
      setError("");

      if (source === "markdown") {
        const documents: IngestedDocument[] = [];
        for (const file of Array.from(files)) {
          const markdown = await file.text();
          documents.push({
            filename: file.name,
            doc_id: file.name.replace(/\.(md|markdown|txt)$/i, ""),
            markdown,
            pages: [],
            warnings: [],
            degraded: false,
            unreadable_regions: 0,
            parse_error: "",
          });
        }
        setUploaded((current) => [...current, ...documents]);
        return;
      }

      setIngesting(true);
      try {
        const result = await api.ingest(Array.from(files), docType, choice);
        setUploaded((current) => [...current, ...result.documents]);
        const failed = result.documents.filter(
          (doc) => doc.parse_error || doc.degraded,
        );
        if (failed.length) {
          notify.warning(
            `${failed.length} of ${result.documents.length} came back degraded. Read the transcript before learning from it.`,
          );
        }
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : String(caught));
      } finally {
        setIngesting(false);
      }
    },
    [choice, docType, source],
  );

  const learn = () =>
    job.start(() =>
      api.learn({
        doc_type: docType,
        source: source === "corpus" ? "corpus" : "uploads",
        documents:
          source === "corpus"
            ? undefined
            : uploaded
                .filter((doc) => !doc.parse_error)
                .map((doc) => ({ doc_id: doc.doc_id, markdown: doc.markdown })),
        ...choice,
      }),
    );

  const corpusColumns: Column<ParsedSummary>[] = [
    { key: "doc_id", header: "Document", className: "font-mono text-xs" },
    { key: "title", header: "Title", className: "text-xs" },
    {
      key: "sections",
      header: "Sections",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
    },
    {
      key: "lines",
      header: "Lines",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
    },
    {
      key: "parties",
      header: "Parties",
      className: "text-muted-foreground text-xs",
      cell: (doc) => doc.parties.join(", "),
    },
  ];

  const outcome = job.result;

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Learn"
        subtitle="Four specialized roles run here only where judgement is needed (annotator, synthesizer). Pattern detection across the filings is deterministic code — support counts, not a black-box LLM. Template QA can overrule the synthesizer when evidence disagrees."
        actions={<DocTypePicker value={docType} onChange={setDocType} />}
      />

      <div className="mb-4 flex flex-wrap gap-2">
        {SOURCES.map((option) => (
          <button
            key={option.id}
            type="button"
            onClick={() => setSource(option.id)}
            className={cn(
              "rounded-lg border px-3.5 py-2 text-left transition-colors",
              source === option.id
                ? "border-primary bg-primary/5"
                : "hover:border-primary/40",
            )}
          >
            <div className="flex items-center gap-2 font-medium text-xs">
              {option.id === "corpus" ? (
                <FolderOpen className="size-3.5" />
              ) : (
                <Upload className="size-3.5" />
              )}
              {option.label}
            </div>
            <div className="mt-0.5 text-[11px] text-muted-foreground">
              {option.hint}
            </div>
          </button>
        ))}
      </div>

      {source === "corpus" ? (
        <DataGrid
          columns={corpusColumns}
          rows={corpus}
          getRowId={(doc) => doc.doc_id}
          empty={`No ${docTypeLabel(docType)} filings found in the sample corpus.`}
          className="mb-4"
        />
      ) : (
        <Card className="mb-4 gap-0 py-4">
          <CardContent className="px-4">
            <input
              ref={fileInput}
              type="file"
              multiple
              accept={source === "pdf" ? ".pdf" : ".md,.markdown,.txt"}
              className="hidden"
              onChange={(event) => {
                void upload(event.target.files);
                event.target.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              disabled={ingesting}
              className="flex w-full flex-col items-center gap-2 rounded-lg border border-dashed py-8 transition-colors hover:border-primary/50 hover:bg-primary/[0.02] disabled:opacity-60"
            >
              {ingesting ? (
                <Loader2 className="size-5 animate-spin text-primary" />
              ) : (
                <Upload className="size-5 text-muted-foreground" />
              )}
              <span className="font-medium text-sm">
                {ingesting
                  ? "Reading the pages…"
                  : source === "pdf"
                    ? "Choose PDF filings"
                    : "Choose markdown filings"}
              </span>
              <span className="text-muted-foreground text-xs">
                {source === "pdf"
                  ? `Each page is rendered at ${settings?.ingestion_dpi ?? 96} DPI and read by a vision model`
                  : "Files are read in the browser and sent as text"}
              </span>
            </button>

            {uploaded.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {uploaded.map((doc, index) => (
                  <li
                    key={`${doc.doc_id}-${index}`}
                    className="flex items-start gap-2 rounded border px-3 py-2 text-xs"
                  >
                    <FileText className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{doc.filename}</span>
                        {doc.pages.length > 0 && (
                          <span className="text-muted-foreground">
                            {doc.pages.length} pages ·{" "}
                            {doc.markdown.length.toLocaleString()} characters
                            {doc.pages.some(
                              (page) => page.source === "text_layer",
                            ) && " · some pages read from the text layer"}
                          </span>
                        )}
                      </div>
                      {doc.parse_error && (
                        <div className="mt-1 flex items-start gap-1 text-blocker">
                          <AlertTriangle className="mt-0.5 size-3 shrink-0" />
                          <span>Cannot be learned from: {doc.parse_error}</span>
                        </div>
                      )}
                      {doc.warnings.map((warning) => (
                        <div key={warning} className="mt-1 text-caution">
                          {warning}
                        </div>
                      ))}
                      {doc.markdown && (
                        <details className="mt-1.5">
                          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
                            Read the transcript
                          </summary>
                          <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded bg-muted/50 p-2.5 font-mono text-[11px]">
                            {doc.markdown}
                          </pre>
                        </details>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setUploaded((current) =>
                          current.filter((_, i) => i !== index),
                        )
                      }
                      className="text-muted-foreground hover:text-blocker"
                      aria-label={`Remove ${doc.filename}`}
                    >
                      <X className="size-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}

      {error && (
        <div className="mb-4 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error}
        </div>
      )}

      <div className="mb-6 flex items-center gap-3">
        <Button
          onClick={learn}
          disabled={!enough || job.status === "running" || ingesting}
        >
          {job.status === "running" ? (
            <Loader2 className="animate-spin" />
          ) : (
            <Sparkles />
          )}
          {job.status === "running"
            ? "Learning…"
            : `Learn from ${readable} filing${readable === 1 ? "" : "s"}`}
        </Button>
        {!enough && (
          <span className="text-muted-foreground text-xs">
            Two readable filings are needed. A pattern is what documents agree
            on, so a single document cannot produce one.
          </span>
        )}
      </div>

      <PipelineMap
        flow={LEARN_FLOW}
        stages={job.stages}
        status={job.status}
        className="mb-4"
      />

      {(job.status !== "idle" || job.stages.length > 0) && (
        <StageTimeline
          stages={job.stages}
          status={job.status}
          error={job.error}
          className="mb-6"
        />
      )}

      {outcome && <LearnOutcomePanel outcome={outcome} />}
    </div>
  );
}

function LearnOutcomePanel({ outcome }: { outcome: LearnOutcome }) {
  const coverage: { doc_id: string; reproduced: number; drafted: number }[] =
    Object.entries(outcome.coverage).map(([doc_id, reproduced]) => ({
      doc_id,
      reproduced,
      drafted: outcome.generated_share[doc_id] ?? 0,
    }));

  const coverageColumns: Column<(typeof coverage)[number]>[] = [
    { key: "doc_id", header: "Document", className: "font-mono text-xs" },
    {
      key: "reproduced",
      header: "Reproduced by the template",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.reproduced,
      cell: (row) => percent(row.reproduced),
    },
    {
      key: "drafted",
      header: "Left to drafting",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.drafted,
      cell: (row) => percent(row.drafted),
    },
  ];

  const issueColumns: Column<QAIssue>[] = [
    {
      key: "level",
      header: "Kind",
      className: "text-xs",
      cell: (issue) => (
        <span
          className={
            issue.level === "corrected" ? "text-primary" : "text-caution"
          }
        >
          {issue.level}
        </span>
      ),
    },
    { key: "element_id", header: "Element", className: "font-mono text-xs" },
    { key: "message", header: "Detail", className: "text-xs" },
  ];

  const anomalyColumns: Column<SourceAnomaly>[] = [
    { key: "doc_id", header: "Filing", className: "font-mono text-xs" },
    { key: "section_key", header: "Section", className: "font-mono text-xs" },
    { key: "note", header: "What looked odd", className: "text-xs" },
  ];

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-verified/30 bg-verified/5 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium text-verified">
            Learned {outcome.template.template_id}
          </span>
          <span className="text-muted-foreground">
            from {outcome.template.learned_from.length} filings, using{" "}
            {outcome.calls_used} model calls.
          </span>
          <Link
            href={`/template?template=${outcome.template.template_id}`}
            className="ml-auto flex items-center gap-1 font-medium text-primary hover:underline"
          >
            Read and approve it <ArrowRight className="size-3.5" />
          </Link>
        </div>
      </div>

      <MetricRow>
        <Metric label="Sections" value={outcome.template.sections} />
        <Metric
          label="Variables"
          value={outcome.template.variables}
          hint="Asked for at intake"
        />
        <Metric
          label="Locked spans"
          value={outcome.template.locked_spans}
          hint="May not be reworded"
        />
        <Metric
          label="Gaps"
          value={outcome.template.generated_spans}
          tone="default"
          hint="Drafted per case"
        />
        <Metric
          label="Mean coverage"
          value={percent(outcome.mean_coverage)}
          tone={outcome.mean_coverage > 0.6 ? "verified" : "caution"}
          hint="Of the source filings"
        />
      </MetricRow>

      {outcome.dropped_docs.length > 0 && (
        <div className="rounded-lg border border-caution/30 bg-caution/5 px-4 py-3 text-caution text-sm">
          Dropped before learning: {outcome.dropped_docs.join(", ")}. A document
          that does not parse is excluded rather than allowed to distort the
          pattern.
        </div>
      )}

      <section>
        <h2 className="mb-2 font-medium text-sm">
          How much of each filing the template reproduces
        </h2>
        <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
          Coverage is the share of each source filing the template can put back
          verbatim or through slots. What is left is the share a drafting agent
          has to write, which is the part worth watching: a template that covers
          little is a template that generates a lot.
        </p>
        <DataGrid
          columns={coverageColumns}
          rows={coverage}
          getRowId={(row) => row.doc_id}
          initialSort={{ key: "reproduced", direction: "desc" }}
        />
      </section>

      {outcome.issues.length > 0 && (
        <section>
          <h2 className="mb-2 font-medium text-sm">
            What quality assurance corrected or flagged
          </h2>
          <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
            Corrections were applied to the template automatically. Flags were
            left for a human, which is why the template arrives as a draft.
          </p>
          <DataGrid
            columns={issueColumns}
            rows={outcome.issues}
            getRowId={(issue, index) => `${issue.element_id}-${index}`}
          />
        </section>
      )}

      <ConflictTable conflicts={outcome.conflicts ?? []} />

      {(outcome.source_anomalies ?? []).length > 0 && (
        <section>
          <h2 className="mb-2 font-medium text-sm">
            Oddities in the source filings
          </h2>
          <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
            Noticed by the annotator while reading the firm's own filings. These
            are not defects in the template; they are questions about the
            documents it was learned from, and only a lawyer can answer them.
          </p>
          <DataGrid
            columns={anomalyColumns}
            rows={outcome.source_anomalies}
            getRowId={(anomaly, index) => `${anomaly.doc_id}-${index}`}
          />
        </section>
      )}
    </div>
  );
}
