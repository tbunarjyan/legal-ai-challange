"use client";

import { Check, Copy, Download, Eye, EyeOff } from "lucide-react";
import { useMemo, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import type { ProvenanceEntry, RenderedDoc } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * A rendered filing, with the option to see where each line came from.
 *
 * Two views over the same text. Read mode renders the markdown as the document it
 * will become, because that is what a lawyer is judging. Provenance mode drops back
 * to lines so that each one can be tied to the template element that produced it -
 * which is the claim this system has to be able to back up: every line is either
 * reproduced from the firm's own filings, filled from the case file, or drafted
 * under a named instruction.
 */

const KIND_LABEL: Record<string, string> = {
  fixed: "reproduced verbatim",
  slot_line: "filled from the case file",
  generated: "drafted for this case",
  heading: "section heading",
};

const KIND_TONE: Record<string, string> = {
  fixed: "border-l-verified/60 bg-verified/[0.05]",
  slot_line: "border-l-primary/60 bg-primary/[0.05]",
  generated: "border-l-drafted/60 bg-drafted/[0.06]",
  heading: "border-l-border",
};

/** The legend needs a solid block; a left border on a 1px span is invisible. */
const KIND_SWATCH: Record<string, string> = {
  fixed: "bg-verified",
  slot_line: "bg-primary",
  generated: "bg-drafted",
};

export function FilingView({
  rendered,
  filename = "filing.md",
  className,
}: {
  rendered: RenderedDoc;
  filename?: string;
  className?: string;
}) {
  const [showProvenance, setShowProvenance] = useState(false);
  const [copied, setCopied] = useState(false);

  const lines = useMemo(() => rendered.text.split("\n"), [rendered.text]);

  /** Line number (1-based, as provenance records it) to the element that made it. */
  const byLine = useMemo(() => {
    const map = new Map<number, ProvenanceEntry>();
    for (const entry of rendered.provenance) {
      for (let line = entry.start_line; line <= entry.end_line; line += 1) {
        map.set(line, entry);
      }
    }
    return map;
  }, [rendered.provenance]);

  const copy = async () => {
    await navigator.clipboard.writeText(rendered.text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const download = () => {
    const url = URL.createObjectURL(
      new Blob([rendered.text], { type: "text/markdown" }),
    );
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className={cn("space-y-3", className)}>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          onClick={() => setShowProvenance((on) => !on)}
        >
          {showProvenance ? <EyeOff /> : <Eye />}
          {showProvenance
            ? "Read as a document"
            : "Show where each line came from"}
        </Button>
        <Button variant="ghost" size="sm" onClick={copy}>
          {copied ? <Check className="text-verified" /> : <Copy />}
          {copied ? "Copied" : "Copy"}
        </Button>
        <Button variant="ghost" size="sm" onClick={download}>
          <Download /> Markdown
        </Button>
        <span className="ml-auto text-muted-foreground text-xs tabular-nums">
          {lines.length} lines
        </span>
      </div>

      {showProvenance ? (
        <>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            {(["fixed", "slot_line", "generated"] as const).map((kind) => (
              <span key={kind} className="flex items-center gap-1.5">
                <span
                  className={cn(
                    "inline-block h-3 w-[3px] rounded-full",
                    KIND_SWATCH[kind],
                  )}
                />
                <span className="text-muted-foreground">
                  {KIND_LABEL[kind]}
                </span>
              </span>
            ))}
          </div>
          <div className="overflow-hidden rounded-lg border bg-card font-mono text-xs">
            {lines.map((line, index) => {
              const entry = byLine.get(index + 1);
              return (
                <div
                  key={`${index}-${line}`}
                  className="flex gap-3 border-b px-3 py-1 last:border-b-0 hover:bg-muted/40"
                >
                  <span className="w-8 shrink-0 select-none text-right text-muted-foreground/60 tabular-nums">
                    {index + 1}
                  </span>
                  <span
                    className={cn(
                      "min-w-0 flex-1 whitespace-pre-wrap border-l-2 pl-2",
                      entry
                        ? (KIND_TONE[entry.kind] ?? "border-l-border")
                        : "border-l-transparent",
                    )}
                  >
                    {line || "\u00a0"}
                  </span>
                  <span
                    className="w-52 shrink-0 truncate text-[11px] text-muted-foreground"
                    title={
                      entry
                        ? `${entry.element_id} — ${KIND_LABEL[entry.kind] ?? entry.kind}`
                        : ""
                    }
                  >
                    {entry?.element_id ?? ""}
                  </span>
                </div>
              );
            })}
          </div>
        </>
      ) : (
        <div className="rounded-lg border bg-parchment px-10 py-8">
          <article className="filing mx-auto max-w-[70ch]">
            <Markdown remarkPlugins={[remarkGfm]}>{rendered.text}</Markdown>
          </article>
        </div>
      )}
    </div>
  );
}
