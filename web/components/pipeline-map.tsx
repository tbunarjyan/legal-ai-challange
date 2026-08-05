"use client";

import {
  AlertTriangle,
  Check,
  ChevronRight,
  Circle,
  Loader2,
  MinusCircle,
  X,
} from "lucide-react";
import { useState } from "react";
import type { JobStatus } from "@/hooks/use-job";
import type { StageKind } from "@/lib/labels";
import type { FlowNode } from "@/lib/pipeline";
import type { StageRow } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Where a run is in the pipeline, and what each step is for.
 *
 * The stage list underneath is the log: what happened, in order. This is the map:
 * which specialised role owns each step, which of them are deterministic code
 * rather than a model, and where the run is standing right now. Click a step to
 * read what it does and what it reported this run — including the steps not
 * reached yet, so the architecture is legible before the first run.
 */

type NodeState =
  | "pending"
  | "running"
  | "done"
  | "degraded"
  | "failed"
  | "skipped";

const STATE_ICON = {
  pending: { icon: Circle, tone: "text-muted-foreground/40" },
  running: { icon: Loader2, tone: "text-primary animate-spin" },
  done: { icon: Check, tone: "text-verified" },
  degraded: { icon: AlertTriangle, tone: "text-caution" },
  failed: { icon: X, tone: "text-blocker" },
  skipped: { icon: MinusCircle, tone: "text-muted-foreground" },
} as const;

const KIND_STYLE: Record<StageKind, string> = {
  agent: "bg-primary/10 text-primary",
  code: "bg-muted text-muted-foreground",
  human: "bg-caution/15 text-caution",
};

const KIND_HINT: Record<StageKind, string> = {
  agent: "an LLM agent, because the step needs judgement",
  code: "deterministic code, so it is reproducible and cheap",
  human: "a person, because nobody else may decide it",
};

const NODE_STATE: Record<NodeState, string> = {
  pending: "border-dashed text-muted-foreground",
  running: "border-primary bg-primary/5",
  done: "border-verified/40 bg-verified/[0.04]",
  degraded: "border-caution/40 bg-caution/[0.04]",
  failed: "border-blocker/40 bg-blocker/[0.04]",
  skipped: "bg-muted/30 text-muted-foreground",
};

export function PipelineMap({
  flow,
  stages,
  status = "idle",
  className,
}: {
  flow: FlowNode[];
  stages: StageRow[];
  status?: JobStatus;
  className?: string;
}) {
  const [picked, setPicked] = useState("");

  const rowsFor = (stage: string) =>
    stages.filter((row) => row.stage === stage);
  const states = new Map<string, NodeState>(
    flow.map((node) => [node.stage, resolve(rowsFor(node.stage))]),
  );

  // The step being worked on: the first one that has reported nothing yet.
  const current =
    status === "running"
      ? (flow.find((node) => states.get(node.stage) === "pending")?.stage ?? "")
      : "";
  if (current) states.set(current, "running");

  const reached = flow.filter(
    (node) => states.get(node.stage) !== "pending",
  ).length;
  const active =
    flow.find((node) => node.stage === picked) ??
    flow.find((node) => node.stage === current) ??
    [...flow].reverse().find((node) => states.get(node.stage) !== "pending") ??
    flow[0];

  return (
    <div className={cn("rounded-lg border bg-card", className)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-3.5 py-2 text-[11px] text-muted-foreground">
        <span className="font-medium text-foreground text-xs">
          {reached} of {flow.length} steps
        </span>
        {(Object.keys(KIND_STYLE) as StageKind[]).map((kind) => (
          <span key={kind} className="flex items-center gap-1">
            <span className={cn("rounded px-1.5 py-0.5", KIND_STYLE[kind])}>
              {kind}
            </span>
            {KIND_HINT[kind]}
          </span>
        ))}
      </div>

      <div className="space-y-2 px-3 py-3">
        {chunk(flow, rowSize(flow.length)).map((row, rowIndex, rows) => (
          <div key={row.map((node) => node.stage).join("-")}>
            {rowIndex > 0 && (
              <div className="flex justify-center py-1">
                <ChevronRight className="size-3.5 rotate-90 text-muted-foreground/40" />
              </div>
            )}
            <div className="flex flex-wrap items-stretch justify-center gap-1.5">
              {row.map((node, index) => {
                const state = states.get(node.stage) ?? "pending";
                const { icon: Icon, tone } = STATE_ICON[state];
                const globalIndex =
                  rows.slice(0, rowIndex).reduce((n, r) => n + r.length, 0) +
                  index;
                return (
                  <div key={node.stage} className="flex items-center gap-1.5">
                    {index > 0 && (
                      <ChevronRight className="size-3.5 shrink-0 text-muted-foreground/40" />
                    )}
                    {rowIndex > 0 && index === 0 && (
                      <span className="sr-only">
                        continues from step {globalIndex}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setPicked(picked === node.stage ? "" : node.stage)
                      }
                      aria-pressed={active.stage === node.stage}
                      className={cn(
                        "min-w-[7.5rem] rounded-lg border px-2.5 py-2 text-left transition-colors hover:border-primary/50",
                        NODE_STATE[state],
                        active.stage === node.stage && "ring-2 ring-primary/30",
                      )}
                    >
                      <span className="flex items-center gap-1.5">
                        <Icon className={cn("size-3.5 shrink-0", tone)} />
                        <span className="font-medium text-xs">
                          {node.label}
                        </span>
                      </span>
                      <span
                        className={cn(
                          "mt-1 inline-block rounded px-1.5 py-0.5 font-medium text-[10px] uppercase tracking-wide",
                          KIND_STYLE[node.kind],
                        )}
                      >
                        {node.kind}
                      </span>
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <StepDetail
        node={active}
        state={states.get(active.stage) ?? "pending"}
        rows={rowsFor(active.stage)}
      />
    </div>
  );
}

function StepDetail({
  node,
  state,
  rows,
}: {
  node: FlowNode;
  state: NodeState;
  rows: StageRow[];
}) {
  return (
    <div className="border-t bg-muted/20 px-3.5 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-sm">{node.label}</span>
        <span
          className={cn(
            "rounded px-1.5 py-0.5 font-medium text-[10px] uppercase tracking-wide",
            KIND_STYLE[node.kind],
          )}
        >
          {node.kind}
        </span>
        <span className="text-muted-foreground text-xs">
          {node.actor}
          {node.fanout ? ` · ${node.fanout}` : ""}
        </span>
      </div>

      <p className="mt-1.5 max-w-3xl text-xs leading-relaxed">{node.does}</p>

      <div className="mt-2.5">
        {rows.length === 0 ? (
          <p className="text-[11px] text-muted-foreground">
            {state === "running"
              ? "Working on it now."
              : "Nothing reported for this step yet."}
          </p>
        ) : (
          <ul className="space-y-1">
            {rows.map((row, index) => {
              const { icon: Icon, tone } =
                STATE_ICON[row.status as NodeState] ?? STATE_ICON.skipped;
              return (
                <li
                  key={`${row.stage}-${index}-${row.detail}`}
                  className="flex items-start gap-2 text-[11px]"
                >
                  <Icon className={cn("mt-0.5 size-3 shrink-0", tone)} />
                  <span className="text-muted-foreground">{row.detail}</span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

/**
 * One stage can report several times: the annotator records a line per dropped
 * filing before its summary, so the worst outcome wins rather than the last one.
 */
function resolve(rows: StageRow[]): NodeState {
  if (rows.length === 0) return "pending";
  if (rows.some((row) => row.status === "failed")) return "failed";
  if (rows.some((row) => row.status === "degraded")) return "degraded";
  if (rows.some((row) => row.status === "done")) return "done";
  if (rows.every((row) => row.status === "skipped")) return "skipped";
  return "running";
}

/** Prefer balanced rows (4+4 for eight steps) over a single orphan on the next line. */
function rowSize(count: number): number {
  if (count <= 4) return count;
  if (count <= 6) return 3;
  if (count <= 8) return 4;
  return Math.ceil(count / 2);
}

function chunk<T>(items: T[], size: number): T[][] {
  const rows: T[][] = [];
  for (let i = 0; i < items.length; i += size) {
    rows.push(items.slice(i, i + size));
  }
  return rows;
}
