import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/**
 * The three vocabularies the system reports in, kept in one file so that "active"
 * means the same colour on every screen.
 */

const TEMPLATE_TONE: Record<string, string> = {
  active: "border-verified/30 bg-verified/10 text-verified",
  draft: "border-caution/30 bg-caution/10 text-caution",
};

const RUN_TONE: Record<string, string> = {
  succeeded: "border-verified/30 bg-verified/10 text-verified",
  ok: "border-verified/30 bg-verified/10 text-verified",
  done: "border-verified/30 bg-verified/10 text-verified",
  running: "border-primary/30 bg-primary/10 text-primary",
  degraded: "border-caution/30 bg-caution/10 text-caution",
  escalated: "border-caution/30 bg-caution/10 text-caution",
  failed: "border-blocker/30 bg-blocker/10 text-blocker",
  skipped: "border-border bg-muted text-muted-foreground",
};

export function TemplateStatus({ status }: { status: string }) {
  return (
    <Badge
      variant="outline"
      className={cn("font-medium", TEMPLATE_TONE[status])}
    >
      {status}
    </Badge>
  );
}

export function RunStatus({ status }: { status: string }) {
  return (
    <Badge
      variant="outline"
      className={cn("font-medium", RUN_TONE[status] ?? RUN_TONE.skipped)}
    >
      {status}
    </Badge>
  );
}

export function Presence({ presence }: { presence: string }) {
  return (
    <Badge
      variant="outline"
      className={cn(
        "font-normal",
        presence === "required"
          ? "border-primary/30 bg-primary/5 text-primary"
          : "text-muted-foreground",
      )}
    >
      {presence}
    </Badge>
  );
}

/** How many of the learned-from documents an element appeared in. */
export function SupportPill({
  count,
  total,
}: {
  count: number;
  total: number;
}) {
  const unanimous = total > 0 && count === total;
  return (
    <span
      className={cn(
        "rounded border px-1.5 py-0.5 font-mono text-[11px] tabular-nums",
        unanimous
          ? "border-verified/30 bg-verified/5 text-verified"
          : "text-muted-foreground",
      )}
      title={`Present in ${count} of the ${total} documents it learned from`}
    >
      {count}/{total}
    </span>
  );
}
