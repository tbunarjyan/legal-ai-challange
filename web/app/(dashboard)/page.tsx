"use client";

import {
  ArrowRight,
  ClipboardCheck,
  FileSignature,
  ListTree,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { type Column, DataGrid } from "@/components/data-grid";
import { PageHeader } from "@/components/page-header";
import { RunStatus, TemplateStatus } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { RunSummary, TemplateSummary } from "@/lib/types";

const STEPS = [
  {
    href: "/learn",
    icon: Sparkles,
    title: "Learn",
    body: "Annotator + synthesizer agents, with pattern detection in code across every filing — never from one alone.",
  },
  {
    href: "/template",
    icon: ListTree,
    title: "Read and approve",
    body: "Fixed, slot, and generated lines. Evidence can overrule the synthesizer before you approve.",
  },
  {
    href: "/generate",
    icon: FileSignature,
    title: "Generate",
    body: "Slots filled by code; drafter writes gaps; validators beat the critic when they disagree.",
  },
  {
    href: "/review",
    icon: ClipboardCheck,
    title: "Review",
    body: "Lawyer edits win. Repeated fixed-span edits become proposed template amendments.",
  },
];

export default function OverviewPage() {
  const { docTypeLabel, settings, settingsError } = useBackend();
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.templates(), api.runs()])
      .then(([loadedTemplates, loadedRuns]) => {
        setTemplates(loadedTemplates);
        setRuns(loadedRuns.slice(0, 8));
      })
      .catch((caught: Error) => setError(caught.message));
  }, []);

  const runColumns: Column<RunSummary>[] = [
    {
      key: "run_id",
      header: "Run",
      className: "font-mono text-xs",
      cell: (run) => (
        <Link href={`/runs?run=${run.run_id}`} className="hover:underline">
          {run.run_id}
        </Link>
      ),
    },
    { key: "kind", header: "Kind", className: "text-xs" },
    {
      key: "doc_type",
      header: "Type",
      className: "text-xs",
      cell: (run) => docTypeLabel(run.doc_type),
    },
    {
      key: "status",
      header: "Status",
      cell: (run) => <RunStatus status={run.status} />,
    },
    {
      key: "calls_used",
      header: "Calls",
      className: "text-right text-xs tabular-nums",
      headerClassName: "text-right",
    },
    {
      key: "summary",
      header: "Summary",
      className: "text-muted-foreground text-xs",
    },
  ];

  const newest = (docType: string) =>
    templates.filter((template) => template.doc_type === docType).at(-1);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Legal document pattern learning"
        subtitle="Specialized agents (annotator, synthesizer, drafter, critic) only where judgement is required. Pattern detection and most QA are deterministic code. Evidence and validators beat models; a lawyer beats both."
        actions={
          <Link
            href="/documentation"
            className="flex items-center gap-1 text-primary text-xs hover:underline"
          >
            Architecture docs <ArrowRight className="size-3.5" />
          </Link>
        }
      />

      {(error || settingsError) && (
        <div className="mb-6 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error || settingsError}
        </div>
      )}

      <div className="mb-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((step, index) => (
          <Link key={step.href} href={step.href}>
            <Card className="h-full gap-0 py-4 transition-colors hover:border-primary/40">
              <CardContent className="px-4">
                <div className="flex items-center gap-2">
                  <step.icon className="size-4 text-primary" />
                  <span className="font-medium text-sm">
                    {index + 1}. {step.title}
                  </span>
                  <ArrowRight className="ml-auto size-3.5 text-muted-foreground" />
                </div>
                <p className="mt-2 text-muted-foreground text-xs leading-relaxed">
                  {step.body}
                </p>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>

      <h2 className="mb-3 font-medium text-sm">What has been learned</h2>
      <div className="mb-8 grid gap-3 sm:grid-cols-2">
        {(settings?.doc_types ?? []).map((type) => {
          const latest = newest(type.code);
          const versions = templates.filter(
            (template) => template.doc_type === type.code,
          ).length;
          return (
            <Card key={type.code} className="gap-0 py-4">
              <CardContent className="px-4">
                <div className="flex items-baseline justify-between">
                  <span className="font-medium text-sm">{type.label}</span>
                  <span className="font-semibold text-xl tabular-nums">
                    {versions}
                  </span>
                </div>
                <div className="mt-1 text-muted-foreground text-xs">
                  {latest ? (
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-mono">{latest.template_id}</span>
                      <TemplateStatus status={latest.status} />
                      <span>
                        learned from {latest.learned_from.length},{" "}
                        {latest.locked_spans} locked spans,{" "}
                        {latest.generated_spans} gaps
                      </span>
                    </span>
                  ) : (
                    <span>
                      Nothing learned yet.{" "}
                      <Link
                        href="/learn"
                        className="text-primary hover:underline"
                      >
                        Learn a template
                      </Link>
                      .
                    </span>
                  )}
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <h2 className="mb-3 font-medium text-sm">Recent runs</h2>
      <DataGrid
        columns={runColumns}
        rows={runs}
        getRowId={(run) => run.run_id}
        empty="No runs yet. Every learn, generate and ingest run is recorded here with its stages and model calls."
      />

      <details className="mt-8 rounded-lg border bg-muted/30 px-4 py-3">
        <summary className="cursor-pointer font-medium text-sm">
          What this system deliberately does not do
        </summary>
        <ul className="mt-3 space-y-1.5 text-muted-foreground text-xs leading-relaxed">
          <li>
            It does not invent legal language. A span is either reproduced from
            the firm's own filings, filled from the case file, or drafted under
            an instruction learned from the corpus — and the drafted spans are
            the smallest part.
          </li>
          <li>
            It does not do legal research. Statutes are only cited if they
            appear in the corpus; a citation it has never seen is reported, not
            guessed.
          </li>
          <li>
            It does not approve its own work. A template stays a draft until a
            named person approves it, and a document with a failing blocker is
            escalated rather than filed.
          </li>
          <li>
            It does not learn from one document. Two is the minimum, and an
            element's support count says how many documents agreed on it.
          </li>
        </ul>
      </details>
    </div>
  );
}
