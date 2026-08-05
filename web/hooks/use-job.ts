"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { StageRow } from "@/lib/types";

/**
 * Start a pipeline run and watch its stages arrive.
 *
 * The backend runs learn or generate on a thread and publishes each stage boundary
 * over SSE; this hook turns that into the stage list and the final result.
 *
 * A status poll runs alongside the stream. It is not redundant - the stream can be
 * dropped by a proxy or a sleeping laptop, and a run that finished while the
 * connection was down should still resolve rather than spin forever.
 */

const POLL_INTERVAL_MS = 2500;

export type JobStatus = "idle" | "running" | "done" | "failed";

export interface JobRun<T> {
  status: JobStatus;
  stages: StageRow[];
  result: T | null;
  error: string;
  runId: string;
  /** Start a run. Resolves with the job id, not the outcome - watch `status` for that. */
  start: (begin: () => Promise<{ job_id: string }>) => Promise<void>;
  reset: () => void;
}

export function useJob<T>(): JobRun<T> {
  const [status, setStatus] = useState<JobStatus>("idle");
  const [stages, setStages] = useState<StageRow[]>([]);
  const [result, setResult] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [runId, setRunId] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const stop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  useEffect(() => stop, [stop]);

  const reset = useCallback(() => {
    stop();
    setStatus("idle");
    setStages([]);
    setResult(null);
    setError("");
    setRunId("");
  }, [stop]);

  const settle = useCallback(async (jobId: string) => {
    // The stream says a job is over; the job record says what it produced.
    try {
      const state = await api.job<T>(jobId);
      setRunId(state.run_id);
      if (state.status === "failed") {
        setStatus("failed");
        setError(state.error || "The run failed without saying why.");
        return;
      }
      setResult(state.result);
      setStatus("done");
    } catch (caught) {
      setStatus("failed");
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, []);

  const start = useCallback(
    async (begin: () => Promise<{ job_id: string }>) => {
      stop();
      setStatus("running");
      setStages([]);
      setResult(null);
      setError("");
      setRunId("");

      let jobId: string;
      try {
        jobId = (await begin()).job_id;
      } catch (caught) {
        setStatus("failed");
        setError(
          caught instanceof ApiError
            ? caught.message
            : caught instanceof Error
              ? caught.message
              : String(caught),
        );
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;
      let settled = false;

      const finish = async () => {
        if (settled) return;
        settled = true;
        controller.abort();
        await settle(jobId);
      };

      // Poll as a safety net for a stream that dies quietly.
      const poll = async () => {
        while (!settled && !controller.signal.aborted) {
          await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
          if (settled || controller.signal.aborted) return;
          try {
            const state = await api.job<T>(jobId);
            if (state.run_id) setRunId(state.run_id);
            if (state.status !== "running") {
              await finish();
              return;
            }
          } catch {
            // A failed poll is not a failed run; the next one may answer.
          }
        }
      };

      const stream = async () => {
        try {
          const response = await fetch(`/api/jobs/${jobId}/events`, {
            signal: controller.signal,
            headers: { Accept: "text/event-stream" },
          });
          if (!response.ok || !response.body) return;

          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";
          let event = "message";

          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n");
            buffer = lines.pop() ?? "";

            for (const raw of lines) {
              const line = raw.replace(/\r$/, "");
              if (line === "") {
                event = "message";
                continue;
              }
              if (line.startsWith("event: ")) {
                event = line.slice(7).trim();
                continue;
              }
              if (!line.startsWith("data: ")) continue;

              const data = line.slice(6);
              if (event === "stage") {
                try {
                  const stage = JSON.parse(data) as StageRow & {
                    run_id: string;
                  };
                  setRunId((current) => current || stage.run_id);
                  setStages((current) => [...current, stage]);
                } catch {
                  // A frame we cannot read is not worth failing the run over.
                }
                continue;
              }
              if (event === "done" || event === "failed") {
                await finish();
                return;
              }
            }
          }
          // The stream ended without a terminal event: ask outright.
          await finish();
        } catch {
          if (!controller.signal.aborted) await finish();
        }
      };

      void poll();
      void stream();
    },
    [settle, stop],
  );

  return { status, stages, result, error, runId, start, reset };
}
