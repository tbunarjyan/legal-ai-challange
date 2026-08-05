"use client";

import { AlertTriangle, Check, Loader2 } from "lucide-react";
import { useState } from "react";
import { SupportPill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { notify } from "@/components/ui/notification";
import { api } from "@/lib/api";
import { type DiffToken, diffWords } from "@/lib/diff";
import type { FixedSpan, SectionSpec, Template } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * What a reviewer has to decide before approving a template.
 *
 * A flag that says "2 variants" and nothing else is not a review: the wording is
 * the thing being approved, so each alternative is shown against the one in the
 * template, differences marked, with the filings that wrote it each way. Choosing
 * is restricted to wordings the corpus used - settling a disagreement between
 * filings, not authoring new legal language.
 */

export interface Flag {
  kind: "wording" | "section";
  sectionTitle: string;
  elementId: string;
  span?: FixedSpan;
  section?: SectionSpec;
}

export function flags(template: Template | null): Flag[] {
  if (!template) return [];
  const found: Flag[] = [];
  for (const section of template.sections) {
    if (section.needs_review) {
      found.push({
        kind: "section",
        sectionTitle: section.canonical_title,
        elementId: section.section_id,
        section,
      });
    }
    for (const element of section.content) {
      if (element.kind === "fixed" && element.needs_review) {
        found.push({
          kind: "wording",
          sectionTitle: section.canonical_title,
          elementId: element.element_id,
          span: element,
        });
      }
    }
  }
  return found;
}

export function FlaggedReview({
  template,
  reviewer,
  onSettled,
}: {
  template: Template;
  reviewer: string;
  onSettled: () => Promise<void>;
}) {
  const items = flags(template);
  if (items.length === 0) {
    return (
      <div className="flex items-center gap-2 rounded-lg border px-4 py-3 text-muted-foreground text-sm">
        <Check className="size-4 text-verified" />
        Nothing is unsettled: every section had full support and every fixed
        span was written the same way in each filing.
      </div>
    );
  }

  return (
    <section className="space-y-3">
      <div>
        <h3 className="font-medium text-sm">
          {items.length} thing{items.length === 1 ? "" : "s"} to settle before
          approving
        </h3>
        <p className="mt-1 max-w-3xl text-muted-foreground text-xs">
          These are the places the filings disagreed with each other, so no
          amount of counting decides them. Everything else in the template had
          full support and is not shown here.
        </p>
      </div>
      {items.map((flag) =>
        flag.kind === "wording" && flag.span ? (
          <WordingCard
            key={flag.elementId}
            flag={flag}
            span={flag.span}
            template={template}
            reviewer={reviewer}
            onSettled={onSettled}
          />
        ) : (
          <SectionCard key={flag.elementId} flag={flag} />
        ),
      )}
    </section>
  );
}

function WordingCard({
  flag,
  span,
  template,
  reviewer,
  onSettled,
}: {
  flag: Flag;
  span: FixedSpan;
  template: Template;
  reviewer: string;
  onSettled: () => Promise<void>;
}) {
  const [saving, setSaving] = useState("");
  const alternatives = span.variants.filter((variant) => variant !== span.text);

  const choose = async (text: string) => {
    setSaving(text);
    try {
      await api.chooseWording(
        template.template_id,
        span.element_id,
        text,
        reviewer,
      );
      notify.success(
        `${span.element_id} settled, recorded against ${reviewer}.`,
      );
      await onSettled();
    } catch (caught) {
      notify.error(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving("");
    }
  };

  return (
    <div className="rounded-lg border bg-card">
      <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5">
        <AlertTriangle className="size-3.5 text-caution" />
        <span className="font-medium text-xs">{flag.sectionTitle}</span>
        <span className="font-mono text-[11px] text-muted-foreground">
          {span.element_id}
        </span>
        <SupportPill count={span.support.count} total={span.support.total} />
        <span className="text-[11px] text-caution">
          written {span.variants.length} ways across the corpus
        </span>
        {span.protection === "locked" && (
          <span className="rounded bg-verified/10 px-1.5 py-0.5 text-[11px] text-verified">
            locked once settled
          </span>
        )}
      </div>

      <div className="space-y-3 px-4 py-3">
        <Wording
          label="In the template"
          text={span.text}
          docs={docsFor(span, span.text)}
          tone="chosen"
        />
        {alternatives.map((variant) => (
          <Wording
            key={variant}
            label="Also written as"
            text={variant}
            docs={docsFor(span, variant)}
            diff={diffWords(span.text, variant)}
            action={
              <Button
                size="sm"
                variant="outline"
                disabled={!reviewer.trim() || saving !== ""}
                onClick={() => choose(variant)}
              >
                {saving === variant ? (
                  <Loader2 className="animate-spin" />
                ) : null}
                Use this wording
              </Button>
            }
          />
        ))}
        <p className="text-[11px] text-muted-foreground">
          Approving as it stands keeps the first wording. Whichever is chosen,
          the others are kept on the element as evidence of what varied.
        </p>
      </div>
    </div>
  );
}

function Wording({
  label,
  text,
  docs,
  diff,
  tone = "alternative",
  action,
}: {
  label: string;
  text: string;
  docs: string[];
  diff?: DiffToken[];
  tone?: "chosen" | "alternative";
  action?: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded border px-3 py-2.5",
        tone === "chosen"
          ? "border-primary/30 bg-primary/[0.03]"
          : "bg-muted/20",
      )}
    >
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <span
          className={cn(
            "font-medium text-[11px] uppercase tracking-wide",
            tone === "chosen" ? "text-primary" : "text-muted-foreground",
          )}
        >
          {label}
        </span>
        <span className="text-[11px] text-muted-foreground">
          {docs.length
            ? `${docs.join(", ")} wrote it this way`
            : "no filing matched this line exactly"}
        </span>
        {action && <span className="ml-auto">{action}</span>}
      </div>
      <p className="whitespace-pre-wrap font-serif text-[13px] leading-relaxed">
        {diff
          ? diff.map((token, index) => (
              <span
                key={`${index}-${token.text}`}
                className={cn(
                  token.op === "added" &&
                    "rounded bg-verified/15 text-verified",
                  token.op === "removed" &&
                    "rounded bg-blocker/10 text-blocker line-through",
                )}
              >
                {token.text}
              </span>
            ))
          : text}
      </p>
    </div>
  );
}

function SectionCard({ flag }: { flag: Flag }) {
  const section = flag.section;
  if (!section) return null;
  const missing = section.support.total - section.support.count;

  return (
    <div className="rounded-lg border bg-card px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <AlertTriangle className="size-3.5 text-caution" />
        <span className="font-medium text-xs">{section.canonical_title}</span>
        <span className="font-mono text-[11px] text-muted-foreground">
          {section.section_id}
        </span>
        <SupportPill
          count={section.support.count}
          total={section.support.total}
        />
      </div>
      <p className="mt-1.5 text-muted-foreground text-xs">
        {missing} of the {section.support.total} filings had no such section, so
        the template keeps it as <strong>{section.presence}</strong>: it is
        included only when a lawyer switches it on for a case. Approving accepts
        that. If it belongs in every filing of this kind, the corpus is what has
        to say so — learn again from a batch that includes it.
      </p>
      {section.title_variants.length > 1 && (
        <p className="mt-1 text-[11px] text-muted-foreground">
          Titled{" "}
          {section.title_variants
            .map((variant) => `"${variant.text}" (${variant.support.count})`)
            .join(", ")}
        </p>
      )}
    </div>
  );
}

/** Which filings wrote this exact line, read off the element's own sources. */
function docsFor(span: FixedSpan, text: string): string[] {
  return span.sources
    .filter((source) => source.text.trim() === text.trim())
    .map((source) => source.doc_id);
}
