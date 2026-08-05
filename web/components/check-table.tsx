"use client";

import { AlertTriangle, Check, X } from "lucide-react";
import { type Column, DataGrid } from "@/components/data-grid";
import { Metric, MetricRow } from "@/components/metric";
import type { CheckResult } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The deterministic checks, and whether the document may be filed.
 *
 * A blocker and a warning are drawn differently on purpose: the distinction is the
 * whole point of the invariant severity, and flattening it into one "issues" count
 * would hide the only thing a lawyer needs to decide from this panel.
 */
export function CheckTable({ checks }: { checks: CheckResult[] }) {
  const blockers = checks.filter(
    (check) => !check.passed && check.severity === "blocker",
  );
  const warnings = checks.filter(
    (check) => !check.passed && check.severity === "warning",
  );
  const passed = checks.filter((check) => check.passed);

  const columns: Column<CheckResult>[] = [
    {
      key: "state",
      header: "",
      className: "w-8",
      cell: (check) =>
        check.passed ? (
          <Check className="size-4 text-verified" />
        ) : check.severity === "blocker" ? (
          <X className="size-4 text-blocker" />
        ) : (
          <AlertTriangle className="size-4 text-caution" />
        ),
    },
    {
      key: "check",
      header: "Check",
      className: "font-mono text-xs",
      sortValue: (check) => check.check,
      // A generic check names itself after its invariant, so printing both would
      // repeat the same word twice; only a per-element invariant adds anything.
      cell: (check) => (
        <div>
          <div>{check.check}</div>
          {check.invariant_id && check.invariant_id !== check.check && (
            <div className="text-[11px] text-muted-foreground">
              {check.invariant_id}
            </div>
          )}
        </div>
      ),
    },
    {
      key: "severity",
      header: "Severity",
      className: "w-20",
      sortValue: (check) => check.severity,
      // Coloured only when it failed. A passing check's severity says what would
      // have happened, not what did, and painting it red reads as a problem.
      cell: (check) => (
        <span
          className={cn(
            "text-xs",
            !check.passed && check.severity === "blocker" && "text-blocker",
            !check.passed && check.severity === "warning" && "text-caution",
            check.passed && "text-muted-foreground",
          )}
        >
          {check.severity}
        </span>
      ),
    },
    {
      key: "message",
      header: "What it found",
      cell: (check) => <span className="text-xs">{check.message}</span>,
    },
    {
      key: "elements",
      header: "Where",
      className: "font-mono text-[11px] text-muted-foreground",
      cell: (check) => check.elements.join(", "),
    },
  ];

  return (
    <div className="space-y-4">
      <MetricRow className="lg:grid-cols-3">
        <Metric
          label="Passed"
          value={`${passed.length}/${checks.length}`}
          tone={passed.length === checks.length ? "verified" : "default"}
        />
        <Metric
          label="Blockers"
          value={blockers.length}
          tone={blockers.length ? "blocker" : "verified"}
          hint={
            blockers.length
              ? "Must be resolved before filing"
              : "Nothing stopping a filing"
          }
        />
        <Metric
          label="Warnings"
          value={warnings.length}
          tone={warnings.length ? "caution" : "default"}
          hint="Worth a human's eye"
        />
      </MetricRow>

      <DataGrid
        columns={columns}
        rows={[...blockers, ...warnings, ...passed]}
        getRowId={(check, index) =>
          `${check.check}-${check.invariant_id}-${index}`
        }
        empty="This document was rendered without any checks running."
      />
    </div>
  );
}
