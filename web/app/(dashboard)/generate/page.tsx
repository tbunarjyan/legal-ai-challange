"use client";

import {
  AlertTriangle,
  ArrowRight,
  FileSignature,
  Loader2,
  PenLine,
  Wand2,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useBackend } from "@/components/backend-context";
import { CheckTable } from "@/components/check-table";
import { ConflictTable } from "@/components/conflict-table";
import { type Column, DataGrid } from "@/components/data-grid";
import { FilingView } from "@/components/filing-view";
import { PageHeader } from "@/components/page-header";
import { DocTypePicker, TemplatePicker } from "@/components/pickers";
import { PipelineMap } from "@/components/pipeline-map";
import { StageTimeline } from "@/components/stage-timeline";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useJob } from "@/hooks/use-job";
import { api } from "@/lib/api";
import { humanize, humanizeList } from "@/lib/labels";
import { GENERATE_FLOW } from "@/lib/pipeline";
import type {
  ExampleFacts,
  Finding,
  GeneratedSpan,
  GenerateOutcome,
  Template,
  TemplateSummary,
  VariableSpec,
} from "@/lib/types";
import { cn } from "@/lib/utils";

/** What to do with a gap the template left for drafting. */
type GapMode = "draft" | "pin" | "omit";

/**
 * Where the page keeps its work while the lawyer is elsewhere.
 *
 * A filled intake form and a drafted document are both expensive - the form in the
 * lawyer's time, the document in model calls - so neither is discarded because they
 * navigated to the template to check a clause. Session storage rather than local: it
 * is scoped to the tab and goes when the tab does, so a draft cannot resurface days
 * later looking like current work.
 */
interface StoredForm {
  values: Record<string, string>;
  prose: Record<string, string>;
  modes: Record<string, GapMode>;
  pinned: Record<string, string>;
  optional: Record<string, boolean>;
}

const formKey = (templateId: string) => `lps.generate.form.${templateId}`;
const outcomeKey = (templateId: string) => `lps.generate.outcome.${templateId}`;

function readStored<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function writeStored(key: string, value: unknown): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // A store that is full or blocked is not worth an error in the lawyer's face.
  }
}

function clearStored(key: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    // Same.
  }
}

export default function GeneratePageWrapper() {
  return (
    <Suspense fallback={null}>
      <GeneratePage />
    </Suspense>
  );
}

function GeneratePage() {
  const params = useSearchParams();
  const { choice, settings } = useBackend();
  const [docType, setDocType] = useState("");
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [templateId, setTemplateId] = useState(params.get("template") ?? "");
  const [template, setTemplate] = useState<Template | null>(null);
  const [examples, setExamples] = useState<ExampleFacts[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [prose, setProse] = useState<Record<string, string>>({});
  const [modes, setModes] = useState<Record<string, GapMode>>({});
  const [pinned, setPinned] = useState<Record<string, string>>({});
  const [optional, setOptional] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  const [earlier, setEarlier] = useState<GenerateOutcome | null>(null);
  const job = useJob<GenerateOutcome>();
  const resetJob = job.reset;

  useEffect(() => {
    if (!docType && settings?.doc_types.length)
      setDocType(settings.doc_types[0].code);
  }, [settings, docType]);

  useEffect(() => {
    if (!docType) return;
    api
      .templates(docType)
      .then((loaded) => {
        setTemplates(loaded);
        const active = [...loaded]
          .reverse()
          .find((candidate) => candidate.status === "active");
        setTemplateId((current) =>
          current && loaded.some((c) => c.template_id === current)
            ? current
            : (active?.template_id ?? loaded.at(-1)?.template_id ?? ""),
        );
      })
      .catch((caught: Error) => setError(caught.message));
    api
      .examples(docType)
      .then(setExamples)
      .catch(() => setExamples([]));
  }, [docType]);

  // A different template version asks different questions and leaves different gaps,
  // so the form is restored per template rather than carried across: answers to
  // questions this version no longer asks would be worse than an empty form.
  useEffect(() => {
    if (!templateId) {
      setTemplate(null);
      return;
    }
    api
      .template(templateId)
      .then((loaded) => {
        const form = readStored<StoredForm>(formKey(templateId));
        setTemplate(loaded);
        setValues(form?.values ?? {});
        setProse(form?.prose ?? {});
        setModes(form?.modes ?? {});
        setPinned(form?.pinned ?? {});
        setOptional(form?.optional ?? {});
        setEarlier(readStored<GenerateOutcome>(outcomeKey(templateId)));
        resetJob();
      })
      .catch((caught: Error) => setError(caught.message));
  }, [templateId, resetJob]);

  useEffect(() => {
    if (!template) return;
    writeStored(formKey(template.template_id), {
      values,
      prose,
      modes,
      pinned,
      optional,
    });
  }, [template, values, prose, modes, pinned, optional]);

  useEffect(() => {
    if (job.status !== "done" || !job.result || !template) return;
    writeStored(outcomeKey(template.template_id), job.result);
  }, [job.status, job.result, template]);

  /**
   * The variables to ask for, required first.
   *
   * Computed variables are excluded outright: they are derived while rendering, and
   * asking a lawyer to type a subtotal is how a subtotal comes to disagree with the
   * items above it.
   */
  const asked = useMemo<VariableSpec[]>(() => {
    if (!template) return [];
    const variables = Object.values(template.variables).filter(
      (variable) => !variable.computed,
    );
    return [
      ...variables.filter((variable) => variable.required),
      ...variables.filter((variable) => !variable.required),
    ];
  }, [template]);

  /** The gaps, kept with their section so the form reads in document order. */
  const gapSections = useMemo(() => {
    if (!template) return [];
    return template.sections
      .map((section) => ({
        title: section.canonical_title,
        gaps: section.content.filter(
          (element): element is GeneratedSpan => element.kind === "generated",
        ),
      }))
      .filter((section) => section.gaps.length > 0);
  }, [template]);

  const optionalBlocks = useMemo(() => {
    if (!template) return [];
    return template.sections.flatMap((section) =>
      section.content
        .filter(
          (element) => "presence" in element && element.presence === "optional",
        )
        .map((element) => ({
          element_id: element.element_id,
          section: section.canonical_title,
          preview:
            element.kind === "fixed"
              ? element.text
              : element.kind === "slot_line"
                ? element.pattern
                : element.instruction,
        })),
    );
  }, [template]);

  const prefill = useCallback(
    (name: string) => {
      const example = examples.find((candidate) => candidate.name === name);
      if (!example) return;
      setValues(example.values);
      const proseEntries: Record<string, string> = {};
      const pinnedEntries: Record<string, string> = {};
      const modeEntries: Record<string, GapMode> = {};
      for (const [key, value] of Object.entries(example.narrative)) {
        if (key.startsWith("block:")) {
          const elementId = key.slice("block:".length);
          if (value === "omit") {
            modeEntries[elementId] = "omit";
          } else {
            modeEntries[elementId] = "pin";
            pinnedEntries[elementId] = value;
          }
        } else {
          proseEntries[key] = value;
        }
      }
      setProse(proseEntries);
      setModes(modeEntries);
      setPinned(pinnedEntries);
      setOptional(
        Object.fromEntries(example.include_optional.map((id) => [id, true])),
      );
    },
    [examples],
  );

  const missing = asked.filter(
    (variable) => variable.required && !values[variable.name]?.trim(),
  );

  /**
   * The narrative dictionary the renderer reads.
   *
   * Two conventions, both the pipeline's: a bare element id is guidance for the
   * drafting agent, while `block:<id>` bypasses the agent entirely - either with the
   * lawyer's exact words or with "omit" to leave the passage out. Pinning means no
   * model call is made for that span at all.
   */
  const generate = () => {
    if (!template) return;

    // The previous document is stale the moment a new run starts, and showing it
    // beside a running one invites reading the old draft as the new one.
    clearStored(outcomeKey(template.template_id));
    setEarlier(null);

    const narrative: Record<string, string> = {};

    for (const section of gapSections) {
      for (const gap of section.gaps) {
        const mode = modes[gap.element_id] ?? "draft";
        if (mode === "omit") {
          narrative[`block:${gap.element_id}`] = "omit";
        } else if (mode === "pin") {
          const text = pinned[gap.element_id]?.trim();
          if (text) narrative[`block:${gap.element_id}`] = text;
        } else {
          const guidance = prose[gap.element_id]?.trim();
          if (guidance) narrative[gap.element_id] = guidance;
        }
      }
    }

    void job.start(() =>
      api.generate({
        template_id: template.template_id,
        values: Object.fromEntries(
          Object.entries(values)
            .map(([name, value]) => [name, value.trim()])
            .filter(([, value]) => value),
        ),
        narrative,
        include_optional: Object.entries(optional)
          .filter(([, included]) => included)
          .map(([elementId]) => elementId),
        ...choice,
      }),
    );
  };

  const outcome = job.result ?? earlier;
  const fromEarlier = !job.result && earlier !== null;

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Generate"
        subtitle="Case facts fill slots by code; only drafting gaps call the drafter agent. Deterministic validators run before the critic, and can overrule it. Fixed firm language is never rewritten by a model."
        actions={<DocTypePicker value={docType} onChange={setDocType} />}
      />

      <div className="mb-5 flex flex-wrap items-center gap-4">
        <TemplatePicker
          templates={templates}
          value={templateId}
          onChange={setTemplateId}
        />
        {examples.length > 0 && (
          <div className="flex items-center gap-2">
            <Label className="text-muted-foreground text-xs">prefill</Label>
            <Select onValueChange={prefill}>
              <SelectTrigger size="sm" className="w-[200px]">
                <SelectValue placeholder="From an example case" />
              </SelectTrigger>
              <SelectContent>
                {examples.map((example) => (
                  <SelectItem key={example.name} value={example.name}>
                    {example.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error}
        </div>
      )}

      {!template ? (
        <div className="rounded-lg border bg-card px-4 py-8 text-center text-muted-foreground text-sm">
          Nothing learned for this document type yet.{" "}
          <Link href="/learn" className="text-primary hover:underline">
            Learn a template first
          </Link>
          .
        </div>
      ) : (
        <div className="space-y-6">
          <section className="rounded-lg border bg-card px-4 py-4">
            <h2 className="font-medium text-sm">Case facts</h2>
            <p className="mt-0.5 max-w-3xl text-muted-foreground text-xs">
              The variables this template needs, all of them required unless
              marked optional. Anything derived from them — subtotals, deadlines
              — is computed rather than asked for.
            </p>
            <div className="mt-5 grid gap-x-6 gap-y-4 sm:grid-cols-2">
              {asked.map((variable) => {
                // A value from the corpus makes a better placeholder than a
                // derivation: "e.g. Petra Neumann" reads as an answer, "e.g. 6 *
                // monthly_salary" reads as homework.
                const hint =
                  variable.examples[0]?.value || variable.derivation || "";
                return (
                  <div key={variable.name}>
                    <div className="mb-1.5 flex items-baseline justify-between gap-3">
                      <Label
                        htmlFor={variable.name}
                        className="text-[13px] text-foreground"
                      >
                        {humanize(variable.name)}
                      </Label>
                      {/* Almost every field is required, so marking the exceptions
                          says more than an asterisk on all but two of them. */}
                      <span className="shrink-0 text-[10px] text-muted-foreground">
                        <span className="uppercase tracking-wider">
                          {variable.type}
                        </span>
                        {!variable.required && " · optional"}
                      </span>
                    </div>
                    <Input
                      id={variable.name}
                      required={variable.required}
                      value={values[variable.name] ?? ""}
                      onChange={(event) =>
                        setValues((current) => ({
                          ...current,
                          [variable.name]: event.target.value,
                        }))
                      }
                      placeholder={hint ? `e.g. ${hint}` : ""}
                      className="h-9"
                    />
                    {variable.derivation && (
                      <p className="mt-1.5 text-[11px] text-muted-foreground leading-snug">
                        In the corpus this was{" "}
                        <code className="font-mono">{variable.derivation}</code>
                        . Yours to override.
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          {gapSections.length > 0 && (
            <section className="rounded-lg border bg-card px-4 py-4">
              <h2 className="font-medium text-sm">
                Gaps the template leaves for drafting
              </h2>
              <p className="mt-0.5 max-w-3xl text-muted-foreground text-xs">
                Each of these can be drafted, pinned to wording you supply, or
                left out. Exhibit lists and itemised figures come out of the
                case file, so pinning them is usually better than asking a model
                to invent them — a pinned passage is used verbatim and no model
                call is made for it.
              </p>
              <div className="mt-4 space-y-4">
                {gapSections.map((section) => (
                  <div key={section.title}>
                    <h3 className="mb-2 text-[11px] text-muted-foreground uppercase tracking-wide">
                      {section.title}
                    </h3>
                    <div className="space-y-2">
                      {section.gaps.map((gap) => {
                        const mode = modes[gap.element_id] ?? "draft";
                        return (
                          <div
                            key={gap.element_id}
                            className="rounded-lg border px-3.5 py-3"
                          >
                            <div className="flex flex-wrap items-start gap-3">
                              <PenLine className="mt-0.5 size-3.5 shrink-0 text-drafted" />
                              <div className="min-w-0 flex-1">
                                <p className="text-[13px] leading-snug">
                                  {gap.instruction}
                                </p>
                                <div className="mt-1.5 flex flex-wrap items-center gap-x-2 text-[11px] text-muted-foreground">
                                  <span className="font-mono">
                                    {gap.element_id}
                                  </span>
                                  {gap.required_inputs.length > 0 && (
                                    <span>
                                      · needs{" "}
                                      {humanizeList(gap.required_inputs)}
                                    </span>
                                  )}
                                </div>
                              </div>
                              <div className="flex shrink-0 rounded-md border p-0.5">
                                {(["draft", "pin", "omit"] as GapMode[]).map(
                                  (option) => (
                                    <button
                                      key={option}
                                      type="button"
                                      onClick={() =>
                                        setModes((current) => ({
                                          ...current,
                                          [gap.element_id]: option,
                                        }))
                                      }
                                      className={cn(
                                        "rounded px-2.5 py-1 text-[11px] transition-colors",
                                        mode === option
                                          ? "bg-primary text-primary-foreground"
                                          : "text-muted-foreground hover:text-foreground",
                                      )}
                                    >
                                      {option}
                                    </button>
                                  ),
                                )}
                              </div>
                            </div>

                            {mode === "pin" && (
                              <Textarea
                                value={pinned[gap.element_id] ?? ""}
                                onChange={(event) =>
                                  setPinned((current) => ({
                                    ...current,
                                    [gap.element_id]: event.target.value,
                                  }))
                                }
                                rows={3}
                                placeholder="The exact wording to use for this passage"
                                className="mt-2.5"
                              />
                            )}

                            {mode === "draft" && (
                              <Textarea
                                value={prose[gap.element_id] ?? ""}
                                onChange={(event) =>
                                  setProse((current) => ({
                                    ...current,
                                    [gap.element_id]: event.target.value,
                                  }))
                                }
                                rows={2}
                                placeholder="Optional: what this passage should say, in your words"
                                className="mt-2.5"
                              />
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {optionalBlocks.length > 0 && (
            <section className="rounded-lg border bg-card px-4 py-4">
              <h2 className="font-medium text-sm">Optional passages</h2>
              <p className="mt-0.5 text-muted-foreground text-xs">
                These appeared in only some of the filings learned from, so they
                are included only if this case calls for them.
              </p>
              <ul className="mt-3 space-y-1.5">
                {optionalBlocks.map((block) => (
                  <li
                    key={block.element_id}
                    className="flex items-start gap-2.5 text-xs"
                  >
                    <input
                      type="checkbox"
                      id={`optional-${block.element_id}`}
                      checked={optional[block.element_id] ?? false}
                      onChange={(event) =>
                        setOptional((current) => ({
                          ...current,
                          [block.element_id]: event.target.checked,
                        }))
                      }
                      className="mt-0.5 size-3.5 accent-primary"
                    />
                    <label
                      htmlFor={`optional-${block.element_id}`}
                      className="cursor-pointer"
                    >
                      <span className="text-muted-foreground">
                        {block.section} ·{" "}
                      </span>
                      <span className="line-clamp-2">{block.preview}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button
              onClick={generate}
              disabled={job.status === "running" || missing.length > 0}
            >
              {job.status === "running" ? (
                <Loader2 className="animate-spin" />
              ) : (
                <Wand2 />
              )}
              {job.status === "running" ? "Drafting…" : "Generate the document"}
            </Button>
            {missing.length > 0 && (
              <span className="text-muted-foreground text-xs">
                Still needed:{" "}
                {humanizeList(missing.map((variable) => variable.name))}
              </span>
            )}
          </div>

          <PipelineMap
            flow={GENERATE_FLOW}
            stages={job.stages}
            status={job.status}
          />

          {(job.status !== "idle" || job.stages.length > 0) && (
            <StageTimeline
              stages={job.stages}
              status={job.status}
              error={job.error}
            />
          )}

          {outcome && (
            <GenerateOutcomePanel outcome={outcome} earlier={fromEarlier} />
          )}
        </div>
      )}
    </div>
  );
}

function GenerateOutcomePanel({
  outcome,
  earlier,
}: {
  outcome: GenerateOutcome;
  earlier: boolean;
}) {
  const findings = outcome.critique.findings ?? [];
  const computed = Object.entries(outcome.rendered.computed);

  const findingColumns: Column<Finding>[] = [
    { key: "element_id", header: "Element", className: "font-mono text-xs" },
    { key: "kind", header: "Kind", className: "text-xs" },
    {
      key: "severity",
      header: "Severity",
      cell: (finding) => (
        <span
          className={cn(
            "text-xs",
            finding.severity === "blocker" ? "text-blocker" : "text-caution",
          )}
        >
          {finding.severity}
        </span>
      ),
    },
    { key: "evidence", header: "What the critic said", className: "text-xs" },
  ];

  return (
    <div className="space-y-4">
      <div
        className={cn(
          "rounded-lg border px-4 py-3 text-sm",
          outcome.escalated
            ? "border-caution/30 bg-caution/5"
            : "border-verified/30 bg-verified/5",
        )}
      >
        <div className="flex flex-wrap items-center gap-2">
          {outcome.escalated ? (
            <AlertTriangle className="size-4 text-caution" />
          ) : (
            <FileSignature className="size-4 text-verified" />
          )}
          <span className="font-medium">
            {outcome.escalated
              ? "Drafted, but escalated for a human"
              : "Drafted and passed every check"}
          </span>
          <span className="text-muted-foreground">
            {outcome.calls_used} model calls
            {outcome.redrafted.length > 0 &&
              ` · ${outcome.redrafted.length} span(s) redrafted`}
            {earlier && " · drafted earlier in this session"}
          </span>
          <Link
            href={`/review?document=${outcome.document_id}`}
            className="ml-auto flex items-center gap-1 font-medium text-primary hover:underline"
          >
            Review and edit <ArrowRight className="size-3.5" />
          </Link>
        </div>
        {outcome.escalation_reasons.length > 0 && (
          <ul className="mt-2 space-y-0.5 text-caution text-xs">
            {outcome.escalation_reasons.map((reason) => (
              <li key={reason}>· {reason}</li>
            ))}
          </ul>
        )}
      </div>

      <ConflictTable conflicts={outcome.conflicts ?? []} />

      <Tabs defaultValue="document">
        <TabsList>
          <TabsTrigger value="document">Document</TabsTrigger>
          <TabsTrigger value="checks">
            Checks
            {outcome.validation.results.some((check) => !check.passed) && (
              <span className="ml-1.5 rounded bg-caution/15 px-1.5 text-[10px] text-caution">
                {
                  outcome.validation.results.filter((check) => !check.passed)
                    .length
                }
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="critique">Gaps and critique</TabsTrigger>
        </TabsList>

        <TabsContent value="document" className="mt-4">
          <FilingView
            rendered={outcome.rendered}
            filename={`${outcome.document_id}.md`}
          />
        </TabsContent>

        <TabsContent value="checks" className="mt-4 space-y-5">
          <CheckTable checks={outcome.validation.results} />
          {computed.length > 0 && (
            <section>
              <h3 className="mb-2 font-medium text-sm">
                Values the system computed
              </h3>
              <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
                Derived rather than entered, so a subtotal cannot contradict the
                items above it.
              </p>
              <DataGrid
                columns={[
                  {
                    key: "name",
                    header: "Variable",
                    cell: (row) => (
                      <span className="text-xs">{humanize(row.name)}</span>
                    ),
                  },
                  { key: "value", header: "Value", className: "text-xs" },
                ]}
                rows={computed.map(([name, value]) => ({ name, value }))}
                getRowId={(row) => row.name}
              />
            </section>
          )}
        </TabsContent>

        <TabsContent value="critique" className="mt-4 space-y-5">
          <section>
            <h3 className="mb-2 font-medium text-sm">
              What was drafted for this case
            </h3>
            <div className="space-y-2">
              {Object.values(outcome.drafts).map((draft) => (
                <div
                  key={draft.element_id}
                  className="rounded-lg border bg-card px-3.5 py-3"
                >
                  <div className="text-[11px] text-muted-foreground">
                    <span className="font-mono">{draft.element_id}</span>
                    {draft.facts_used.length > 0 &&
                      ` · from ${humanizeList(draft.facts_used)}`}
                    {outcome.redrafted.includes(draft.element_id) && (
                      <span className="ml-2 text-caution">
                        redrafted after critique
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 whitespace-pre-wrap font-serif text-[13px] leading-relaxed">
                    {draft.text}
                  </p>
                </div>
              ))}
              {Object.keys(outcome.drafts).length === 0 && (
                <p className="text-muted-foreground text-xs">
                  Nothing was drafted: every passage came from the template or
                  from the case file.
                </p>
              )}
            </div>
          </section>

          <section>
            <h3 className="mb-2 font-medium text-sm">What the critic found</h3>
            <DataGrid
              columns={findingColumns}
              rows={findings}
              getRowId={(finding, index) => `${finding.element_id}-${index}`}
              empty="The critic found nothing to raise."
            />
          </section>
        </TabsContent>
      </Tabs>
    </div>
  );
}
