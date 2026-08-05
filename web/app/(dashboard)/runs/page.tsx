"use client";

import { RefreshCw } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { type Column, DataGrid } from "@/components/data-grid";
import { Metric, MetricRow } from "@/components/metric";
import { PageHeader } from "@/components/page-header";
import { StageTimeline } from "@/components/stage-timeline";
import { RunStatus } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { CallRow, RunDetail, RunSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function RunsPageWrapper() {
  return (
    <Suspense fallback={null}>
      <RunsPage />
    </Suspense>
  );
}

function RunsPage() {
  const params = useSearchParams();
  const { docTypeLabel } = useBackend();
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [runId, setRunId] = useState(params.get("run") ?? "");
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const loaded = await api.runs();
    setRuns(loaded);
    setRunId((current) => current || loaded[0]?.run_id || "");
  }, []);

  useEffect(() => {
    void load().catch((caught: Error) => setError(caught.message));
  }, [load]);

  useEffect(() => {
    if (!runId) return;
    api
      .run(runId)
      .then(setDetail)
      .catch((caught: Error) => setError(caught.message));
  }, [runId]);

  const runColumns: Column<RunSummary>[] = [
    {
      key: "run_id",
      header: "Run",
      className: "font-mono text-xs",
      sortValue: (run) => run.run_id,
    },
    {
      key: "kind",
      header: "Kind",
      className: "text-xs",
      sortValue: (run) => run.kind,
    },
    {
      key: "doc_type",
      header: "Type",
      className: "text-xs",
      cell: (run) => docTypeLabel(run.doc_type),
    },
    {
      key: "status",
      header: "Status",
      sortValue: (run) => run.status,
      cell: (run) => <RunStatus status={run.status} />,
    },
    {
      key: "calls_used",
      header: "Calls",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (run) => run.calls_used,
    },
    {
      key: "started_at",
      header: "Started",
      className: "text-muted-foreground text-xs",
      sortValue: (run) => run.started_at,
    },
    {
      key: "summary",
      header: "Summary",
      className: "text-muted-foreground text-xs",
    },
  ];

  const callColumns: Column<CallRow>[] = [
    {
      key: "role",
      header: "Role",
      className: "text-xs",
      sortValue: (call) => call.role,
    },
    {
      key: "model",
      header: "Model",
      className: "font-mono text-[11px]",
      sortValue: (call) => call.model,
    },
    {
      key: "prompt",
      header: "Prompt",
      className: "font-mono text-[11px] text-muted-foreground",
      cell: (call) => `${call.prompt_version} ${call.prompt_hash.slice(0, 8)}`,
    },
    {
      key: "cache_hit",
      header: "Cached",
      cell: (call) =>
        call.cache_hit ? (
          <span className="text-verified text-xs">cached</span>
        ) : (
          <span className="text-muted-foreground text-xs">live</span>
        ),
    },
    {
      key: "attempts",
      header: "Attempts",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (call) => call.attempts,
      cell: (call) => (
        <span className={call.attempts > 1 ? "text-caution" : undefined}>
          {call.attempts}
        </span>
      ),
    },
    {
      key: "latency_ms",
      header: "ms",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (call) => call.latency_ms,
    },
    {
      key: "ok",
      header: "Result",
      cell: (call) =>
        call.ok ? (
          <span className="text-verified text-xs">ok</span>
        ) : (
          <span className="text-blocker text-xs">{call.error || "failed"}</span>
        ),
    },
  ];

  const calls = detail?.calls ?? [];
  const failed = calls.filter((call) => !call.ok);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Runs"
        subtitle="Every run the system has done, with the stage it reached and each model call it made. A failed run leaves a readable history rather than only an exception."
        actions={
          <Button variant="outline" size="sm" onClick={() => void load()}>
            <RefreshCw /> Refresh
          </Button>
        }
      />

      {error && (
        <div className="mb-4 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error}
        </div>
      )}

      <DataGrid
        columns={runColumns}
        rows={runs}
        getRowId={(run) => run.run_id}
        onRowClick={(run) => setRunId(run.run_id)}
        isSelected={(run) => run.run_id === runId}
        empty="No runs recorded yet."
        className="mb-6"
      />

      {detail && (
        <div className="space-y-5">
          <section>
            <h2 className="mb-2 font-medium text-sm">
              Stages of{" "}
              <span className="font-mono text-xs">{detail.run.run_id}</span>
            </h2>
            <StageTimeline stages={detail.stages} />
          </section>

          <section>
            <h2 className="mb-2 font-medium text-sm">Model calls</h2>
            <MetricRow className="mb-3 lg:grid-cols-4">
              <Metric label="Calls" value={calls.length} />
              <Metric
                label="Served from cache"
                value={calls.filter((call) => call.cache_hit).length}
                hint="Cost nothing"
              />
              <Metric
                label="Retried"
                value={calls.filter((call) => call.attempts > 1).length}
                tone={
                  calls.some((call) => call.attempts > 1)
                    ? "caution"
                    : "default"
                }
              />
              <Metric
                label="Failed"
                value={failed.length}
                tone={failed.length ? "blocker" : "verified"}
              />
            </MetricRow>
            <DataGrid
              columns={callColumns}
              rows={calls}
              getRowId={(call, index) => `${call.role}-${call.at}-${index}`}
              empty="This run made no model calls, which is what an entirely cached run looks like."
            />
          </section>

          {failed.length > 0 && (
            <section>
              <h2 className="mb-2 font-medium text-sm">
                What the failed calls returned
              </h2>
              <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
                The raw response is kept so that a contract failure can be read
                rather than guessed at — a model that returned prose where JSON
                was required is a different problem from one that timed out.
              </p>
              <div className="space-y-2">
                {failed.map((call, index) => (
                  <details
                    key={`${call.role}-${index}`}
                    className={cn(
                      "rounded-lg border border-blocker/30 bg-blocker/[0.03] px-3.5 py-2.5",
                    )}
                  >
                    <summary className="cursor-pointer text-xs">
                      <span className="font-medium">{call.role}</span>
                      <span className="ml-2 text-muted-foreground">
                        {call.model}
                      </span>
                      <span className="ml-2 text-blocker">{call.error}</span>
                    </summary>
                    <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded bg-muted/60 p-2.5 font-mono text-[11px]">
                      {call.raw || "(nothing was returned)"}
                    </pre>
                  </details>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
