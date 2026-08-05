"use client";

import { Check, FlaskConical, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { type Column, DataGrid } from "@/components/data-grid";
import { Metric, MetricRow, percent } from "@/components/metric";
import { PageHeader } from "@/components/page-header";
import { DocTypePicker } from "@/components/pickers";
import { StageTimeline } from "@/components/stage-timeline";
import { Button } from "@/components/ui/button";
import { useJob } from "@/hooks/use-job";
import { api } from "@/lib/api";
import type {
  CorruptionResult,
  EvaluationOutcome,
  HoldoutResult,
} from "@/lib/types";

export default function EvaluationPage() {
  const { choice, docTypeLabel, settings } = useBackend();
  const [docType, setDocType] = useState("");
  const job = useJob<EvaluationOutcome>();

  useEffect(() => {
    if (!docType && settings?.doc_types.length)
      setDocType(settings.doc_types[0].code);
  }, [settings, docType]);

  const report = job.result;

  const holdoutColumns: Column<HoldoutResult>[] = [
    {
      key: "doc_id",
      header: "Held out",
      className: "font-mono text-xs",
      sortValue: (row) => row.doc_id,
    },
    {
      key: "learned_from",
      header: "Learned from",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      cell: (row) => row.learned_from.length,
    },
    {
      key: "line_recall",
      header: "Line recall",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.line_recall,
      cell: (row) => percent(row.line_recall),
    },
    {
      key: "slot_recall",
      header: "Slot recall",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.slot_recall,
      cell: (row) => percent(row.slot_recall),
    },
    {
      key: "intake_sufficiency",
      header: "Intake sufficiency",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.intake_sufficiency,
      cell: (row) => percent(row.intake_sufficiency),
    },
    {
      key: "type_conformance",
      header: "Types",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      cell: (row) => percent(row.type_conformance),
    },
    {
      key: "citation_recall",
      header: "Citations",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      cell: (row) => percent(row.citation_recall),
    },
    {
      key: "unfilled",
      header: "Could not fill",
      className: "text-muted-foreground text-[11px]",
      cell: (row) => row.unfilled.slice(0, 4).join(", "),
    },
  ];

  const corruptionColumns: Column<CorruptionResult>[] = [
    {
      key: "name",
      header: "Defect introduced",
      className: "text-xs",
      sortValue: (row) => row.name,
    },
    {
      key: "expected_check",
      header: "Check that should catch it",
      className: "font-mono text-xs",
    },
    {
      key: "detected",
      header: "Caught",
      cell: (row) =>
        row.detected ? (
          <Check className="size-4 text-verified" />
        ) : (
          <X className="size-4 text-blocker" />
        ),
    },
    { key: "message", header: "What the check said", className: "text-xs" },
  ];

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Evaluation"
        subtitle="Two questions with numbers: does a template learned without a document still reconstruct it (leave-one-out), and do the deterministic validators catch seeded defects? This measures induction, rendering and checks — not prose quality. Prefer the offline backend for reproducible results."
        actions={<DocTypePicker value={docType} onChange={setDocType} />}
      />

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Button
          onClick={() =>
            job.start(() => api.evaluate({ doc_type: docType, ...choice }))
          }
          disabled={job.status === "running" || !docType}
        >
          {job.status === "running" ? (
            <Loader2 className="animate-spin" />
          ) : (
            <FlaskConical />
          )}
          {job.status === "running"
            ? "Evaluating…"
            : `Run the evaluation for ${docTypeLabel(docType)}`}
        </Button>
        <span className="text-muted-foreground text-xs">
          Learns one template per held-out document, so this is the longest run
          in the system.
        </span>
      </div>

      {(job.status !== "idle" || job.stages.length > 0) && (
        <StageTimeline
          stages={job.stages}
          status={job.status}
          error={job.error}
          className="mb-6"
        />
      )}

      {report && (
        <div className="space-y-6">
          <section>
            <h2 className="mb-2 font-medium text-sm">Does it generalise?</h2>
            <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
              Each document is held out in turn, a template is learned from the
              rest, and the held-out document is reconstructed from it.
              In-sample coverage is what the template reproduces of documents it
              has seen; the holdout means are what it manages on one it has not.
            </p>
            <MetricRow>
              <Metric
                label="In-sample coverage"
                value={percent(report.in_sample_coverage)}
                hint="Documents it learned from"
              />
              <Metric
                label="Line recall"
                value={percent(mean(report.holdouts, "line_recall"))}
                hint="Of a held-out document"
              />
              <Metric
                label="Slot recall"
                value={percent(mean(report.holdouts, "slot_recall"))}
              />
              <Metric
                label="Intake sufficiency"
                value={percent(mean(report.holdouts, "intake_sufficiency"))}
                hint="Slots the intake could fill"
              />
              <Metric
                label="Citations"
                value={percent(mean(report.holdouts, "citation_recall"))}
                hint="Statutes it had seen before"
              />
            </MetricRow>
            <DataGrid
              columns={holdoutColumns}
              rows={report.holdouts}
              getRowId={(row) => row.doc_id}
              initialSort={{ key: "line_recall", direction: "desc" }}
              className="mt-3"
            />
          </section>

          <section>
            <h2 className="mb-2 font-medium text-sm">
              Do the checks catch what they are for?
            </h2>
            <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
              A known defect is introduced into a valid document — a deadline
              moved past the statutory limit, a party removed, a total that no
              longer adds up — and the checks are run. A defect that is not
              caught is the interesting row.
            </p>
            <MetricRow className="lg:grid-cols-3">
              <Metric
                label="Detection rate"
                value={percent(report.detection_rate)}
                tone={report.detection_rate === 1 ? "verified" : "caution"}
              />
              <Metric label="Defects tried" value={report.corruptions.length} />
              <Metric
                label="Missed"
                value={report.corruptions.filter((row) => !row.detected).length}
                tone={
                  report.corruptions.some((row) => !row.detected)
                    ? "blocker"
                    : "verified"
                }
              />
            </MetricRow>
            <DataGrid
              columns={corruptionColumns}
              rows={report.corruptions}
              getRowId={(row) => row.name}
              className="mt-3"
            />
          </section>

          {report.skipped.length > 0 && (
            <div className="rounded-lg border border-caution/30 bg-caution/5 px-4 py-3 text-caution text-sm">
              <div className="font-medium">Some of the suite was skipped</div>
              <ul className="mt-1 space-y-0.5 text-xs">
                {report.skipped.map((reason) => (
                  <li key={reason}>· {reason}</li>
                ))}
              </ul>
            </div>
          )}

          {(report.notes ?? []).length > 0 && (
            <div className="rounded-lg border px-4 py-3 text-muted-foreground text-sm">
              <div className="font-medium text-foreground">
                How these numbers were produced
              </div>
              <ul className="mt-1 space-y-0.5 text-xs">
                {report.notes.map((note) => (
                  <li key={note}>· {note}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function mean(rows: HoldoutResult[], key: keyof HoldoutResult): number {
  if (!rows.length) return 0;
  const total = rows.reduce((sum, row) => sum + (row[key] as number), 0);
  return total / rows.length;
}
