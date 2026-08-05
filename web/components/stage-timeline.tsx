"use client";

import { AlertTriangle, Check, Loader2, MinusCircle, X } from "lucide-react";
import type { JobStatus } from "@/hooks/use-job";
import { humanize, stageKind } from "@/lib/labels";
import type { StageRow } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * What the pipeline is doing, or did.
 *
 * Each stage is labelled agent / code / human so the timeline matches the
 * architecture: LLMs only where judgement is required; pattern detection and
 * validators stay deterministic.
 */

const ICONS = {
  done: { icon: Check, className: "text-verified" },
  degraded: { icon: AlertTriangle, className: "text-caution" },
  failed: { icon: X, className: "text-blocker" },
  skipped: { icon: MinusCircle, className: "text-muted-foreground" },
  running: { icon: Loader2, className: "text-primary animate-spin" },
} as const;

const KIND_STYLE: Record<string, string> = {
  agent: "bg-primary/10 text-primary",
  code: "bg-muted text-muted-foreground",
  human: "bg-caution/15 text-caution",
};

export function StageTimeline({
  stages,
  status = "idle",
  error = "",
  className,
}: {
  stages: StageRow[];
  status?: JobStatus;
  error?: string;
  className?: string;
}) {
  const running = status === "running";

  if (!stages.length && !running && !error) return null;

  return (
    <div className={cn("rounded-lg border bg-card", className)}>
      <ol className="divide-y">
        {stages.map((stage) => {
          const { icon: Icon, className: tone } =
            ICONS[stage.status] ?? ICONS.skipped;
          const kind = stageKind(stage.stage);
          return (
            <li
              key={`${stage.position}-${stage.stage}-${stage.at}`}
              className="flex items-start gap-2.5 px-3.5 py-2"
            >
              <Icon className={cn("mt-0.5 size-3.5 shrink-0", tone)} />
              <span className="w-36 shrink-0 font-medium text-xs">
                {humanize(stage.stage)}
              </span>
              <span
                className={cn(
                  "mt-0.5 shrink-0 rounded px-1.5 py-0.5 font-medium text-[10px] uppercase tracking-wide",
                  KIND_STYLE[kind],
                )}
              >
                {kind}
              </span>
              <span className="min-w-0 flex-1 text-muted-foreground text-xs">
                {stage.detail}
              </span>
            </li>
          );
        })}

        {running && (
          <li className="flex items-center gap-2.5 px-3.5 py-2">
            <Loader2 className="size-3.5 shrink-0 animate-spin text-primary" />
            <span className="text-muted-foreground text-xs">
              {stages.length ? "working on the next stage" : "starting the run"}
            </span>
          </li>
        )}

        {error && (
          <li className="flex items-start gap-2.5 px-3.5 py-2">
            <X className="mt-0.5 size-3.5 shrink-0 text-blocker" />
            <span className="min-w-0 flex-1 text-blocker text-xs">{error}</span>
          </li>
        )}
      </ol>
    </div>
  );
}
