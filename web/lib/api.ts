/**
 * The one place this app talks to the Python API.
 *
 * Same-origin throughout: `next.config.ts` rewrites `/api/*` to the FastAPI
 * process, so there is no base URL to configure here and no CORS on the hot path.
 *
 * Errors are unwrapped rather than passed through as status codes. FastAPI puts
 * the useful sentence in `detail`, and those sentences are written for a lawyer -
 * "At least two documents are needed: one document is a copy, not a pattern" is
 * the error the UI should show, not "422".
 */

import type {
  AmendmentRow,
  Attribution,
  BackendInfo,
  DocumentDetail,
  DocumentSummary,
  ExampleFacts,
  IngestResult,
  JobHandle,
  JobState,
  ParsedSummary,
  ReviewResult,
  RunDetail,
  RunSummary,
  Settings,
  SlotCorrectionRow,
  Template,
  TemplateSummary,
} from "@/lib/types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      headers:
        init?.body instanceof FormData
          ? init.headers
          : { "Content-Type": "application/json", ...init?.headers },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "The API is not answering. Start it with `make api`, or `make start` to run both.",
      0,
    );
  }

  if (!response.ok) {
    throw new ApiError(await readError(response), response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === "string") return detail;
    // A Pydantic validation error arrives as a list of per-field objects.
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          const field = Array.isArray(item?.loc)
            ? item.loc.slice(1).join(".")
            : "";
          return field ? `${field}: ${item?.msg}` : String(item?.msg ?? item);
        })
        .join("; ");
    }
    return JSON.stringify(body);
  } catch {
    return `The API answered ${response.status} with no explanation.`;
  }
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export interface BackendChoice {
  provider?: string | null;
  use_cache?: boolean;
}

export const api = {
  settings: () => request<Settings>("/settings"),
  providers: (check = false) =>
    request<BackendInfo[]>(`/providers?check=${check}`),

  templates: (docType?: string) =>
    request<TemplateSummary[]>(
      `/templates${docType ? `?doc_type=${docType}` : ""}`,
    ),
  template: (id: string) => request<Template>(`/templates/${id}`),
  approveTemplate: (id: string, approvedBy: string) =>
    post<TemplateSummary>(`/templates/${id}/approve`, {
      approved_by: approvedBy,
    }),
  /** Settle a span the corpus wrote more than one way. Drafts only. */
  chooseWording: (
    id: string,
    elementId: string,
    text: string,
    chosenBy: string,
  ) =>
    post<Template>(`/templates/${id}/wording`, {
      element_id: elementId,
      text,
      chosen_by: chosenBy,
    }),
  amendments: (id: string) =>
    request<AmendmentRow[]>(`/templates/${id}/amendments`),
  slotCorrections: (id: string) =>
    request<SlotCorrectionRow[]>(`/templates/${id}/slot-corrections`),
  promote: (id: string, forceIds: string[]) =>
    post<TemplateSummary | null>(`/templates/${id}/amendments/promote`, {
      force_ids: forceIds,
    }),

  corpus: (docType: string) => request<ParsedSummary[]>(`/corpus/${docType}`),
  examples: (docType: string) =>
    request<ExampleFacts[]>(`/examples/${docType}`),

  /** Transcribe PDFs. Synchronous: pages are read concurrently, so this is seconds. */
  ingest: (files: File[], docType: string, choice: BackendChoice = {}) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    form.append("doc_type", docType);
    if (choice.provider) form.append("provider", choice.provider);
    form.append("use_cache", String(choice.use_cache ?? true));
    return request<IngestResult>("/ingest", { method: "POST", body: form });
  },

  learn: (
    body: {
      doc_type: string;
      source: "corpus" | "uploads";
      documents?: { doc_id: string; markdown: string }[];
    } & BackendChoice,
  ) => post<JobHandle>("/learn", body),

  generate: (
    body: {
      template_id: string;
      values: Record<string, string>;
      narrative: Record<string, string>;
      include_optional: string[];
    } & BackendChoice,
  ) => post<JobHandle>("/generate", body),

  evaluate: (body: { doc_type: string } & BackendChoice) =>
    post<JobHandle>("/evaluate", body),

  job: <T>(id: string) => request<JobState<T>>(`/jobs/${id}`),

  documents: () => request<DocumentSummary[]>("/documents"),
  document: (id: string) => request<DocumentDetail>(`/documents/${id}`),
  previewAttributions: (id: string, finalText: string) =>
    post<Attribution[]>(`/documents/${id}/attributions`, {
      final_text: finalText,
    }),
  saveFinal: (id: string, finalText: string) =>
    request<ReviewResult>(`/documents/${id}/final`, {
      method: "PUT",
      body: JSON.stringify({ final_text: finalText }),
    }),

  runs: () => request<RunSummary[]>("/runs"),
  run: (id: string) => request<RunDetail>(`/runs/${id}`),
};
