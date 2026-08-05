"use client";

import {
  AlertTriangle,
  Check,
  Loader2,
  Lock,
  PenLine,
  Puzzle,
  ShieldCheck,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { type Column, DataGrid } from "@/components/data-grid";
import { FlaggedReview, flags } from "@/components/flagged-review";
import { Metric, MetricRow } from "@/components/metric";
import { PageHeader } from "@/components/page-header";
import { DocTypePicker, TemplatePicker } from "@/components/pickers";
import {
  Presence,
  SupportPill,
  TemplateStatus,
} from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { notify } from "@/components/ui/notification";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { humanize, humanizeList } from "@/lib/labels";
import type {
  Element,
  Invariant,
  SectionSpec,
  Template,
  TemplateSummary,
  VariableSpec,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export default function TemplatePageWrapper() {
  return (
    <Suspense fallback={null}>
      <TemplatePage />
    </Suspense>
  );
}

function TemplatePage() {
  const params = useSearchParams();
  const { settings } = useBackend();
  const [docType, setDocType] = useState("");
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [templateId, setTemplateId] = useState(params.get("template") ?? "");
  const [template, setTemplate] = useState<Template | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!docType && settings?.doc_types.length)
      setDocType(settings.doc_types[0].code);
  }, [settings, docType]);

  const loadTemplates = useCallback(async (code: string, prefer?: string) => {
    const loaded = await api.templates(code);
    setTemplates(loaded);
    // Default to the newest active version, since drafting from a draft should be
    // a choice rather than what happens when you open the page.
    const active = [...loaded]
      .reverse()
      .find((candidate) => candidate.status === "active");
    const wanted =
      prefer && loaded.some((c) => c.template_id === prefer)
        ? prefer
        : undefined;
    setTemplateId(
      wanted ?? active?.template_id ?? loaded.at(-1)?.template_id ?? "",
    );
  }, []);

  useEffect(() => {
    if (!docType) return;
    void loadTemplates(docType, params.get("template") ?? undefined).catch(
      (caught: Error) => setError(caught.message),
    );
  }, [docType, loadTemplates, params]);

  useEffect(() => {
    if (!templateId) {
      setTemplate(null);
      return;
    }
    api
      .template(templateId)
      .then(setTemplate)
      .catch((caught: Error) => setError(caught.message));
  }, [templateId]);

  const flagged = useMemo(() => flags(template), [template]);

  const reload = useCallback(async () => {
    if (!template) return;
    await loadTemplates(docType, template.template_id);
    setTemplate(await api.template(template.template_id));
  }, [docType, loadTemplates, template]);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Template"
        subtitle="What was learned, element by element. Fixed spans are firm language (code-owned at render time). Slots come from intake. Generated gaps are the only place a drafting agent writes — and template QA may have already overruled the synthesizer on locked wording."
        actions={<DocTypePicker value={docType} onChange={setDocType} />}
      />

      <div className="mb-5">
        <TemplatePicker
          templates={templates}
          value={templateId}
          onChange={setTemplateId}
        />
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error}
        </div>
      )}

      {!template ? (
        <div className="rounded-lg border bg-card px-4 py-8 text-center text-muted-foreground text-sm">
          Nothing learned for this document type yet.
        </div>
      ) : (
        <>
          <MetricRow className="mb-5">
            <Metric
              label="Status"
              value={<TemplateStatus status={template.status} />}
              hint={
                template.approved_by
                  ? `Approved by ${template.approved_by}`
                  : "Awaiting approval"
              }
            />
            <Metric
              label="Learned from"
              value={template.learned_from.length}
              hint="Documents, together"
            />
            <Metric label="Sections" value={template.sections.length} />
            <Metric
              label="Variables"
              value={Object.keys(template.variables).length}
            />
            <Metric
              label="Invariants"
              value={template.invariants.length}
              hint="Checked on every draft"
            />
          </MetricRow>

          <Tabs defaultValue="structure">
            <TabsList>
              <TabsTrigger value="structure">Structure</TabsTrigger>
              <TabsTrigger value="variables">Intake variables</TabsTrigger>
              <TabsTrigger value="invariants">Invariants</TabsTrigger>
              <TabsTrigger value="approval">
                Approval
                {flagged.length > 0 && (
                  <span className="ml-1.5 rounded bg-caution/15 px-1.5 text-[10px] text-caution">
                    {flagged.length}
                  </span>
                )}
              </TabsTrigger>
            </TabsList>

            <TabsContent value="structure" className="mt-4 space-y-3">
              {template.sections.map((section, index) => (
                <SectionCard
                  key={section.section_id}
                  section={section}
                  position={index + 1}
                />
              ))}
            </TabsContent>

            <TabsContent value="variables" className="mt-4">
              <VariablesTab variables={template.variables} />
            </TabsContent>

            <TabsContent value="invariants" className="mt-4">
              <InvariantsTab invariants={template.invariants} />
            </TabsContent>

            <TabsContent value="approval" className="mt-4">
              <ApprovalTab template={template} onChanged={reload} />
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}

const KINDS = {
  fixed: { icon: Lock, label: "reproduced verbatim", tone: "text-verified" },
  slot_line: {
    icon: Puzzle,
    label: "filled from the case file",
    tone: "text-primary",
  },
  generated: { icon: PenLine, label: "drafted per case", tone: "text-drafted" },
} as const;

function SectionCard({
  section,
  position,
}: {
  section: SectionSpec;
  position: number;
}) {
  const [open, setOpen] = useState(false);
  const counts = section.content.reduce<Record<string, number>>(
    (tally, element) => {
      tally[element.kind] = (tally[element.kind] ?? 0) + 1;
      return tally;
    },
    {},
  );

  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-muted/40"
      >
        <span className="w-5 shrink-0 font-mono text-muted-foreground text-xs tabular-nums">
          {position}
        </span>
        <span className="font-medium text-sm">{section.canonical_title}</span>
        <Presence presence={section.presence} />
        <SupportPill
          count={section.support.count}
          total={section.support.total}
        />
        {section.needs_review && (
          <AlertTriangle className="size-3.5 text-caution" />
        )}
        <span className="ml-auto flex items-center gap-2.5 text-[11px] text-muted-foreground">
          {(Object.keys(KINDS) as (keyof typeof KINDS)[]).map((kind) =>
            counts[kind] ? (
              <span key={kind} className="flex items-center gap-1">
                {(() => {
                  const Icon = KINDS[kind].icon;
                  return <Icon className={cn("size-3", KINDS[kind].tone)} />;
                })()}
                {counts[kind]}
              </span>
            ) : null,
          )}
        </span>
      </button>

      {open && (
        <div className="divide-y border-t">
          {section.content.map((element) => (
            <ElementRow key={element.element_id} element={element} />
          ))}
          {section.title_variants.length > 1 && (
            <div className="px-4 py-2 text-[11px] text-muted-foreground">
              Also titled:{" "}
              {section.title_variants
                .filter((variant) => variant.text !== section.canonical_title)
                .map((variant) => `${variant.text} (${variant.support.count})`)
                .join(" · ")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ElementRow({ element }: { element: Element }) {
  const meta = KINDS[element.kind];
  const Icon = meta.icon;

  return (
    <div className="flex gap-3 px-4 py-2.5">
      <Icon className={cn("mt-0.5 size-3.5 shrink-0", meta.tone)} />
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="font-mono text-muted-foreground">
            {element.element_id}
          </span>
          <span className={meta.tone}>{meta.label}</span>
          {element.kind === "fixed" && element.protection === "locked" && (
            <span className="rounded bg-verified/10 px-1.5 py-0.5 text-verified">
              locked
            </span>
          )}
          <SupportPill
            count={element.support.count}
            total={element.support.total}
          />
        </div>

        {element.kind === "fixed" && (
          <>
            <p className="whitespace-pre-wrap font-serif text-[13px] leading-relaxed">
              {element.text}
            </p>
            {element.variants.length > 1 && (
              <details className="text-[11px]">
                <summary className="cursor-pointer text-caution">
                  {element.variants.length} wordings appear in the corpus
                </summary>
                <ul className="mt-1 space-y-1 border-l pl-3">
                  {element.variants.map((variant) => (
                    <li key={variant} className="text-muted-foreground">
                      {variant}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {element.chosen_by && (
              <p className="text-[11px] text-muted-foreground">
                Wording settled by {element.chosen_by} during review.
              </p>
            )}
          </>
        )}

        {element.kind === "slot_line" && (
          <>
            <p className="font-mono text-[12px] leading-relaxed">
              {element.pattern}
            </p>
            <p className="text-[11px] text-muted-foreground">
              fills {humanizeList(element.variables) || "nothing"}
              {element.computes
                ? ` · the renderer computes this ${element.computes}`
                : null}
            </p>
          </>
        )}

        {element.kind === "generated" && (
          <>
            <p className="text-[13px] italic leading-relaxed">
              {element.instruction}
            </p>
            <p className="text-[11px] text-muted-foreground">
              needs {humanizeList(element.required_inputs) || "no named input"}
            </p>
            {element.constraints.length > 0 && (
              <ul className="space-y-0.5 text-[11px] text-muted-foreground">
                {element.constraints.map((constraint) => (
                  <li key={constraint}>· {constraint}</li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function VariablesTab({
  variables,
}: {
  variables: Record<string, VariableSpec>;
}) {
  const rows = Object.values(variables);
  const columns: Column<VariableSpec>[] = [
    {
      key: "name",
      header: "Variable",
      sortValue: (v) => v.name,
      // Both forms: the readable one to work with, the slot name to match against
      // the `{{...}}` in the section patterns.
      cell: (variable) => (
        <div>
          <div className="text-xs">{humanize(variable.name)}</div>
          <div className="font-mono text-[11px] text-muted-foreground">
            {variable.name}
          </div>
        </div>
      ),
    },
    {
      key: "type",
      header: "Type",
      className: "text-xs",
      sortValue: (v) => v.type,
    },
    {
      key: "asked",
      header: "Asked for",
      className: "text-xs",
      sortValue: (v) =>
        v.computed ? "computed" : v.required ? "required" : "optional",
      cell: (variable) =>
        variable.computed ? (
          <span className="text-muted-foreground">computed</span>
        ) : variable.required ? (
          <span className="text-primary">required</span>
        ) : (
          <span className="text-muted-foreground">optional</span>
        ),
    },
    {
      key: "derivation",
      header: "How it is derived",
      className: "text-muted-foreground text-xs",
      cell: (variable) =>
        variable.split_from ? (
          <span className="text-amber-600 dark:text-amber-500">
            kept apart from {humanize(variable.split_from)}, which the source
            documents fill differently
          </span>
        ) : (
          variable.derivation || variable.note || "entered at intake"
        ),
    },
    {
      key: "examples",
      header: "Examples from the corpus",
      className: "text-muted-foreground text-xs",
      cell: (variable) => (
        <span className="line-clamp-2">
          {variable.examples
            .slice(0, 3)
            .map((example) => example.value)
            .join(" · ")}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-3">
      <p className="max-w-3xl text-muted-foreground text-xs">
        A computed variable is never asked for: it is derived from the others,
        so a subtotal cannot disagree with the items above it.
      </p>
      <DataGrid
        columns={columns}
        rows={rows}
        getRowId={(variable) => variable.name}
        initialSort={{ key: "asked", direction: "asc" }}
      />
    </div>
  );
}

function InvariantsTab({ invariants }: { invariants: Invariant[] }) {
  const columns: Column<Invariant>[] = [
    {
      key: "id",
      header: "Invariant",
      className: "font-mono text-xs",
      sortValue: (i) => i.id,
    },
    {
      key: "check",
      header: "Check",
      className: "font-mono text-xs",
      sortValue: (i) => i.check,
    },
    {
      key: "severity",
      header: "Severity",
      sortValue: (i) => i.severity,
      cell: (invariant) => (
        <span
          className={cn(
            "text-xs",
            invariant.severity === "blocker" ? "text-blocker" : "text-caution",
          )}
        >
          {invariant.severity}
        </span>
      ),
    },
    {
      key: "support",
      header: "Support",
      cell: (invariant) =>
        invariant.support ? (
          <SupportPill
            count={invariant.support.count}
            total={invariant.support.total}
          />
        ) : (
          <span className="text-muted-foreground text-xs">—</span>
        ),
    },
    { key: "description", header: "What it asserts", className: "text-xs" },
  ];

  return (
    <div className="space-y-3">
      <p className="max-w-3xl text-muted-foreground text-xs">
        These are the deterministic checks run on every draft. A blocker stops a
        filing; a warning is surfaced for a human. They are induced from the
        corpus, not written by hand, which is why each one carries a support
        count.
      </p>
      <DataGrid
        columns={columns}
        rows={invariants}
        getRowId={(invariant) => invariant.id}
        initialSort={{ key: "severity", direction: "asc" }}
        empty="No invariants were induced for this template."
      />
    </div>
  );
}

function ApprovalTab({
  template,
  onChanged,
}: {
  template: Template;
  onChanged: () => Promise<void>;
}) {
  const [approver, setApprover] = useState("");
  const [saving, setSaving] = useState(false);
  const draft = template.status !== "active";

  const approve = async () => {
    setSaving(true);
    try {
      await api.approveTemplate(template.template_id, approver.trim());
      notify.success(`${template.template_id} is now active.`);
      await onChanged();
    } catch (caught) {
      notify.error(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      {draft && (
        <div className="rounded-lg border bg-card px-4 py-4">
          <h3 className="font-medium text-sm">Reviewing as</h3>
          <p className="mt-1 max-w-2xl text-muted-foreground text-xs">
            A name is needed before anything is settled or approved: both the
            wording choices below and the approval itself are recorded against
            the person who made them, and the system does not approve its own
            work.
          </p>
          <Input
            value={approver}
            onChange={(event) => setApprover(event.target.value)}
            placeholder="Your name"
            className="mt-3 h-9 max-w-xs"
          />
        </div>
      )}

      {draft && (
        <FlaggedReview
          template={template}
          reviewer={approver.trim()}
          onSettled={onChanged}
        />
      )}

      {template.status === "active" ? (
        <div className="flex items-center gap-2 rounded-lg border border-verified/30 bg-verified/5 px-4 py-3 text-sm">
          <ShieldCheck className="size-4 text-verified" />
          <span>
            Active, approved by <strong>{template.approved_by}</strong>. Drafts
            generated from this version cite it by id, so a filing can always be
            traced to the template that produced it.
          </span>
        </div>
      ) : (
        <div className="rounded-lg border bg-card px-4 py-4">
          <h3 className="font-medium text-sm">Approve this version</h3>
          <p className="mt-1 max-w-2xl text-muted-foreground text-xs">
            A learned template stays a draft until a named person accepts it.
            Approving fixes the wording shown above and makes this the version
            new documents are drafted from and cite by id. After that it is not
            edited in place: later changes arrive as edits on a document, which
            are attributed and promoted into a new version.
          </p>
          <Button
            className="mt-3"
            onClick={approve}
            disabled={!approver.trim() || saving}
          >
            {saving ? <Loader2 className="animate-spin" /> : <Check />}
            Approve as {approver.trim() || "…"}
          </Button>
        </div>
      )}
    </div>
  );
}
