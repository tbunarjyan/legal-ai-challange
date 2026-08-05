"use client";

import { type Column, DataGrid } from "@/components/data-grid";
import { humanize } from "@/lib/labels";
import type { ConflictEvent } from "@/lib/types";

/**
 * Ranked resolutions when evidence, validators, or a human overruled a model.
 * Not peer-agent negotiation — the pipeline's conflict rules made visible.
 */

const columns: Column<ConflictEvent>[] = [
  {
    key: "stage",
    header: "Stage",
    className: "text-xs",
    cell: (row) => humanize(row.stage),
  },
  {
    key: "winner",
    header: "Wins",
    className: "text-xs",
    sortValue: (row) => row.rank,
    cell: (row) => (
      <span className="whitespace-nowrap">
        {humanize(row.winner)}
        <span className="ml-1.5 text-[10px] text-muted-foreground tabular-nums">
          rank {row.rank}
        </span>
      </span>
    ),
  },
  {
    key: "loser",
    header: "Overruled",
    className: "text-xs",
    cell: (row) => humanize(row.loser),
  },
  {
    key: "subject",
    header: "Subject",
    className: "font-mono text-xs",
  },
  { key: "reason", header: "Why", className: "text-xs" },
];

export function ConflictTable({ conflicts }: { conflicts: ConflictEvent[] }) {
  if (conflicts.length === 0) return null;

  return (
    <section>
      <h2 className="mb-2 font-medium text-sm">Conflict resolutions</h2>
      <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
        One fixed order settles every disagreement: lawyer, then corpus, then
        validators, then the pipeline, then critic, drafter, synthesiser. Rank 0
        is the highest authority in the system. Each row is one resolution
        applied by that order, not a debate between agents.
      </p>
      <DataGrid
        columns={columns}
        rows={conflicts}
        getRowId={(row, index) =>
          `${row.stage}-${row.winner}-${row.loser}-${row.subject}-${index}`
        }
        empty="No overrides this run."
      />
    </section>
  );
}
