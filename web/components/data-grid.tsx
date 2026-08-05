"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

/**
 * A sortable table over the shadcn primitive.
 *
 * Deliberately not the AG Grid wrapper this app's components came from: nothing
 * here is longer than a few dozen rows and none of it is edited in place, so the
 * grid's virtualisation, column persistence and cell editing would be weight with
 * no return. If a screen ever needs those, that wrapper is still the answer.
 */

export interface Column<Row> {
  key: string;
  header: string;
  /** What to draw. Falls back to `sortValue`, then to the raw key. */
  cell?: (row: Row) => ReactNode;
  /** What to sort by. Absent means the column cannot be sorted. */
  sortValue?: (row: Row) => string | number;
  className?: string;
  headerClassName?: string;
}

export function DataGrid<Row>({
  columns,
  rows,
  getRowId,
  onRowClick,
  isSelected,
  empty = "Nothing here yet.",
  initialSort,
  className,
}: {
  columns: Column<Row>[];
  rows: Row[];
  getRowId: (row: Row, index: number) => string;
  onRowClick?: (row: Row) => void;
  isSelected?: (row: Row) => boolean;
  empty?: ReactNode;
  initialSort?: { key: string; direction: "asc" | "desc" };
  className?: string;
}) {
  const [sort, setSort] = useState(initialSort);

  const sorted = useMemo(() => {
    if (!sort) return rows;
    const column = columns.find((candidate) => candidate.key === sort.key);
    if (!column?.sortValue) return rows;
    const direction = sort.direction === "asc" ? 1 : -1;
    return [...rows].sort((left, right) => {
      const a = column.sortValue!(left);
      const b = column.sortValue!(right);
      if (a === b) return 0;
      return (a > b ? 1 : -1) * direction;
    });
  }, [rows, sort, columns]);

  const toggle = (key: string) =>
    setSort((current) =>
      current?.key === key
        ? { key, direction: current.direction === "asc" ? "desc" : "asc" }
        : { key, direction: "asc" },
    );

  if (!rows.length) {
    return (
      <div
        className={cn(
          "rounded-lg border bg-card px-4 py-8 text-center",
          className,
        )}
      >
        <p className="text-muted-foreground text-sm">{empty}</p>
      </div>
    );
  }

  return (
    <div className={cn("overflow-hidden rounded-lg border bg-card", className)}>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            {columns.map((column) => (
              <TableHead
                key={column.key}
                className={cn(
                  "h-9 text-[11px] uppercase tracking-wide",
                  column.headerClassName,
                )}
              >
                {column.sortValue ? (
                  <button
                    type="button"
                    onClick={() => toggle(column.key)}
                    // A button does not inherit text-transform, so the header styling
                    // has to be repeated here or sortable columns read differently
                    // from the rest.
                    className="flex items-center gap-1 uppercase tracking-wide hover:text-foreground"
                  >
                    {column.header}
                    {sort?.key === column.key &&
                      (sort.direction === "asc" ? (
                        <ArrowUp className="size-3" />
                      ) : (
                        <ArrowDown className="size-3" />
                      ))}
                  </button>
                ) : (
                  column.header
                )}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.map((row, index) => (
            <TableRow
              key={getRowId(row, index)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              data-state={isSelected?.(row) ? "selected" : undefined}
              className={cn(onRowClick && "cursor-pointer")}
            >
              {columns.map((column) => (
                <TableCell
                  key={column.key}
                  className={cn("py-2 align-top", column.className)}
                >
                  {column.cell
                    ? column.cell(row)
                    : String(
                        (row as Record<string, unknown>)[column.key] ?? "",
                      )}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
