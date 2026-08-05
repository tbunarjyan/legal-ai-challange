"use client";

import { useBackend } from "@/components/backend-context";
import { TemplateStatus } from "@/components/status-badge";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { TemplateSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Which kind of filing. The document types come from config.yaml, not from here. */
export function DocTypePicker({
  value,
  onChange,
  className,
}: {
  value: string;
  onChange: (code: string) => void;
  className?: string;
}) {
  const { settings } = useBackend();
  const types = settings?.doc_types ?? [];

  return (
    <div
      className={cn("inline-flex rounded-lg border bg-card p-0.5", className)}
    >
      {types.map((type) => (
        <button
          key={type.code}
          type="button"
          onClick={() => onChange(type.code)}
          className={cn(
            "rounded-[6px] px-3 py-1.5 font-medium text-xs transition-colors",
            value === type.code
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {type.label}
        </button>
      ))}
    </div>
  );
}

/**
 * Which learned version to work from.
 *
 * Versions are listed newest first and labelled with their status, because drafting
 * from a draft template is allowed but should never be accidental.
 */
export function TemplatePicker({
  templates,
  value,
  onChange,
  className,
}: {
  templates: TemplateSummary[];
  value: string;
  onChange: (templateId: string) => void;
  className?: string;
}) {
  const chosen = templates.find((template) => template.template_id === value);

  return (
    <div className={cn("flex items-center gap-2", className)}>
      <Label htmlFor="template" className="text-muted-foreground text-xs">
        template
      </Label>
      <Select
        value={value}
        onValueChange={onChange}
        disabled={!templates.length}
      >
        <SelectTrigger id="template" size="sm" className="w-[240px]">
          <SelectValue
            placeholder={
              templates.length ? "Choose a version" : "Nothing learned yet"
            }
          />
        </SelectTrigger>
        <SelectContent>
          {templates.map((template) => (
            <SelectItem key={template.template_id} value={template.template_id}>
              <span className="font-mono text-xs">{template.template_id}</span>
              <span className="ml-2 text-muted-foreground text-xs">
                {template.status} · learned from {template.learned_from.length}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {chosen && <TemplateStatus status={chosen.status} />}
    </div>
  );
}
