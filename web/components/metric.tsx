import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Metric({
  label,
  value,
  hint,
  tone = "default",
  className,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: "default" | "verified" | "caution" | "blocker";
  className?: string;
}) {
  return (
    <div className={cn("rounded-lg border bg-card px-3.5 py-3", className)}>
      <div className="text-[11px] text-muted-foreground uppercase tracking-wide">
        {label}
      </div>
      <div
        className={cn(
          "mt-1 font-semibold text-xl tabular-nums",
          tone === "verified" && "text-verified",
          tone === "caution" && "text-caution",
          tone === "blocker" && "text-blocker",
        )}
      >
        {value}
      </div>
      {hint && (
        <div className="mt-0.5 text-[11px] text-muted-foreground">{hint}</div>
      )}
    </div>
  );
}

export function MetricRow({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-2 lg:grid-cols-5", className)}>
      {children}
    </div>
  );
}

/** A share of something, as a percentage with one decimal. */
export function percent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}
