"use client";

import { ArrowUpCircle, Loader2, Save } from "lucide-react";
import { useSearchParams } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useBackend } from "@/components/backend-context";
import { type Column, DataGrid } from "@/components/data-grid";
import { FilingView } from "@/components/filing-view";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { notify } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type {
  AmendmentRow,
  Attribution,
  DocumentDetail,
  DocumentSummary,
  SlotCorrectionRow,
} from "@/lib/types";
import { cn } from "@/lib/utils";

/** How long to wait after typing stops before asking the server what an edit means. */
const ATTRIBUTION_DEBOUNCE_MS = 600;

// Keyed by EditAttribution.kind on the server. Keep the two in step.
const EDIT_MEANING: Record<string, string> = {
  slot_value: "A value changed. The case file was wrong, not the template.",
  fixed_span:
    "The firm's standing language was reworded. Repeated, this amends the template.",
  generated_span:
    "A drafted passage was rewritten. Feeds the style the drafter imitates.",
  unattributed:
    "This lands outside every element the template wrote, so nothing learns from it.",
};

export default function ReviewPageWrapper() {
  return (
    <Suspense fallback={null}>
      <ReviewPage />
    </Suspense>
  );
}

function ReviewPage() {
  const params = useSearchParams();
  const { settings } = useBackend();
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [documentId, setDocumentId] = useState(params.get("document") ?? "");
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [finalText, setFinalText] = useState("");
  const [attributions, setAttributions] = useState<Attribution[]>([]);
  const [amendments, setAmendments] = useState<AmendmentRow[]>([]);
  const [corrections, setCorrections] = useState<SlotCorrectionRow[]>([]);
  const [saving, setSaving] = useState(false);
  const [promoting, setPromoting] = useState(false);
  const [error, setError] = useState("");
  const debounce = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    api
      .documents()
      .then((loaded) => {
        setDocuments(loaded);
        setDocumentId((current) => current || loaded[0]?.document_id || "");
      })
      .catch((caught: Error) => setError(caught.message));
  }, []);

  const loadAmendments = useCallback(async (templateId: string) => {
    const [proposed, corrected] = await Promise.all([
      api.amendments(templateId),
      api.slotCorrections(templateId),
    ]);
    setAmendments(proposed);
    setCorrections(corrected);
  }, []);

  useEffect(() => {
    if (!documentId) return;
    setAttributions([]);
    api
      .document(documentId)
      .then((loaded) => {
        setDetail(loaded);
        // The filed text if there is one, otherwise the draft to edit.
        setFinalText(loaded.final_text || loaded.rendered.text);
        if (loaded.template) void loadAmendments(loaded.template.template_id);
      })
      .catch((caught: Error) => setError(caught.message));
  }, [documentId, loadAmendments]);

  /**
   * Ask the server what the current edits attribute to.
   *
   * Debounced rather than sent on every keystroke: each call is a diff on the
   * server, so it should follow the lawyer's pauses rather than their typing.
   */
  useEffect(() => {
    if (!detail || finalText === detail.rendered.text) {
      setAttributions([]);
      return;
    }
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(() => {
      api
        .previewAttributions(detail.document.document_id, finalText)
        .then(setAttributions)
        .catch(() => setAttributions([]));
    }, ATTRIBUTION_DEBOUNCE_MS);
    return () => {
      if (debounce.current) clearTimeout(debounce.current);
    };
  }, [finalText, detail]);

  const save = async () => {
    if (!detail) return;
    setSaving(true);
    try {
      const result = await api.saveFinal(
        detail.document.document_id,
        finalText,
      );
      setAttributions(result.attributions);
      setAmendments(result.amendments);
      setCorrections(result.slot_corrections);
      notify.success(
        result.attributions.length
          ? `Recorded ${result.attributions.length} edit(s) against the template.`
          : "Recorded. Nothing differed from the generated text.",
      );
    } catch (caught) {
      notify.error(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  };

  const promote = async (forceIds: string[]) => {
    if (!detail?.template) return;
    setPromoting(true);
    try {
      const promoted = await api.promote(detail.template.template_id, forceIds);
      if (promoted) {
        notify.success(
          `Amendments folded into ${promoted.template_id}, as a draft awaiting approval.`,
        );
        await loadAmendments(detail.template.template_id);
      } else {
        notify.info(
          `Nothing met the threshold of ${settings?.promotion_threshold ?? 2} agreeing documents.`,
        );
      }
    } catch (caught) {
      notify.error(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setPromoting(false);
    }
  };

  const threshold = settings?.promotion_threshold ?? 2;
  const ready = useMemo(
    () =>
      amendments.filter(
        (amendment) =>
          amendment.support >= threshold && amendment.status === "pending",
      ),
    [amendments, threshold],
  );

  const attributionColumns: Column<Attribution>[] = [
    { key: "element_id", header: "Element", className: "font-mono text-xs" },
    { key: "kind", header: "Kind", className: "text-xs" },
    {
      key: "meaning",
      header: "What that means",
      className: "text-muted-foreground text-xs",
      cell: (edit) => EDIT_MEANING[edit.kind] ?? edit.note,
    },
    {
      key: "before",
      header: "Before",
      className: "max-w-[220px] text-xs",
      cell: (edit) => <span className="line-clamp-3">{edit.before}</span>,
    },
    {
      key: "after",
      header: "After",
      className: "max-w-[220px] text-xs",
      cell: (edit) => <span className="line-clamp-3">{edit.after}</span>,
    },
  ];

  const amendmentColumns: Column<AmendmentRow>[] = [
    {
      key: "amendment_id",
      header: "Amendment",
      className: "font-mono text-[11px]",
    },
    { key: "element_id", header: "Element", className: "font-mono text-xs" },
    {
      key: "support",
      header: "Documents agreeing",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (amendment) => amendment.support,
      cell: (amendment) => (
        <span
          className={
            amendment.support >= threshold
              ? "text-verified"
              : "text-muted-foreground"
          }
        >
          {amendment.support}/{threshold}
        </span>
      ),
    },
    { key: "status", header: "Status", className: "text-xs" },
    {
      key: "after",
      header: "Proposed wording",
      className: "max-w-[320px] text-xs",
      cell: (amendment) => (
        <span className="line-clamp-3">{amendment.after}</span>
      ),
    },
  ];

  const correctionColumns: Column<SlotCorrectionRow>[] = [
    { key: "element_id", header: "Element", className: "font-mono text-xs" },
    {
      key: "corrections",
      header: "Times corrected",
      className: "text-right tabular-nums",
      headerClassName: "text-right",
      sortValue: (row) => row.corrections,
    },
    {
      key: "before",
      header: "Last generated",
      className: "max-w-[240px] text-xs",
      cell: (row) => <span className="line-clamp-2">{row.before}</span>,
    },
    {
      key: "after",
      header: "Last corrected to",
      className: "max-w-[240px] text-xs",
      cell: (row) => <span className="line-clamp-2">{row.after}</span>,
    },
  ];

  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader
        title="Review"
        subtitle="Edit the draft as you would before filing. Each change is attributed to the template element it lands on, and a change made the same way across enough cases becomes a proposed amendment."
        actions={
          <div className="flex items-center gap-2">
            <Label htmlFor="document" className="text-muted-foreground text-xs">
              document
            </Label>
            <Select value={documentId} onValueChange={setDocumentId}>
              <SelectTrigger id="document" size="sm" className="w-[280px]">
                <SelectValue placeholder="No documents generated yet" />
              </SelectTrigger>
              <SelectContent>
                {documents.map((document) => (
                  <SelectItem
                    key={document.document_id}
                    value={document.document_id}
                  >
                    <span className="font-mono text-xs">
                      {document.document_id}
                    </span>
                    {document.has_final_text && (
                      <span className="ml-2 text-verified text-xs">
                        reviewed
                      </span>
                    )}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        }
      />

      {error && (
        <div className="mb-4 rounded-lg border border-blocker/30 bg-blocker/5 px-4 py-3 text-blocker text-sm">
          {error}
        </div>
      )}

      {!detail ? (
        <div className="rounded-lg border bg-card px-4 py-8 text-center text-muted-foreground text-sm">
          No generated documents yet.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-5 lg:grid-cols-2">
            <section className="min-w-0">
              <h2 className="mb-2 font-medium text-sm">As generated</h2>
              <FilingView
                rendered={detail.rendered}
                filename={`${detail.document.document_id}.md`}
              />
            </section>

            <section className="flex min-w-0 flex-col">
              <div className="mb-2 flex items-center gap-3">
                <h2 className="font-medium text-sm">What you would file</h2>
                <span className="text-muted-foreground text-xs">
                  {finalText === detail.rendered.text
                    ? "unchanged"
                    : `${attributions.length} edit(s) attributed`}
                </span>
                <Button
                  size="sm"
                  onClick={save}
                  disabled={saving || finalText === detail.rendered.text}
                  className="ml-auto"
                >
                  {saving ? <Loader2 className="animate-spin" /> : <Save />}
                  Record these edits
                </Button>
              </div>
              <Textarea
                value={finalText}
                onChange={(event) => setFinalText(event.target.value)}
                className="min-h-[560px] flex-1 font-mono text-xs leading-relaxed"
                spellCheck={false}
              />
            </section>
          </div>

          <section>
            <h2 className="mb-2 font-medium text-sm">Where your edits land</h2>
            <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
              Attribution is what makes the feedback loop safe. An edit to a
              value corrects this case; an edit to the firm's standing language
              is a claim about the template, and only becomes one after enough
              cases agree.
            </p>
            <DataGrid
              columns={attributionColumns}
              rows={attributions}
              getRowId={(edit, index) => `${edit.element_id}-${index}`}
              empty="No differences from the generated text yet."
            />
          </section>

          <section>
            <div className="mb-2 flex flex-wrap items-center gap-3">
              <h2 className="font-medium text-sm">Proposed amendments</h2>
              <span className="text-muted-foreground text-xs">
                {ready.length} of {amendments.length} have reached {threshold}{" "}
                agreeing documents
              </span>
              <Button
                size="sm"
                variant="outline"
                onClick={() => promote([])}
                disabled={promoting || !ready.length}
                className="ml-auto"
              >
                {promoting ? (
                  <Loader2 className="animate-spin" />
                ) : (
                  <ArrowUpCircle />
                )}
                Promote what is ready
              </Button>
              {amendments.some((amendment) => amendment.status === "pending") &&
                !ready.length && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      promote(
                        amendments
                          .filter((amendment) => amendment.status === "pending")
                          .map((amendment) => amendment.amendment_id),
                      )
                    }
                    disabled={promoting}
                  >
                    Promote anyway
                  </Button>
                )}
            </div>
            <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
              Promotion produces a new template version as a draft, never as the
              active one. A change to the firm's language always waits for a
              person to approve it.
            </p>
            <DataGrid
              columns={amendmentColumns}
              rows={amendments}
              getRowId={(amendment) => amendment.amendment_id}
              initialSort={{ key: "support", direction: "desc" }}
              empty="No amendments proposed for this template yet."
              className={cn(ready.length && "border-verified/30")}
            />
          </section>

          {corrections.length > 0 && (
            <section>
              <h2 className="mb-2 font-medium text-sm">Corrected values</h2>
              <p className="mb-3 max-w-3xl text-muted-foreground text-xs">
                Values a lawyer had to fix. These never change the template —
                the wording was right and the input was wrong. A slot corrected
                on document after document is pointing at the intake field, not
                at the firm's language.
              </p>
              <DataGrid
                columns={correctionColumns}
                rows={corrections}
                getRowId={(row) => row.element_id}
                initialSort={{ key: "corrections", direction: "desc" }}
                empty="No values corrected for this template yet."
              />
            </section>
          )}
        </div>
      )}
    </div>
  );
}
