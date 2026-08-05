"use client";

import {
  Bot,
  Boxes,
  Database,
  Layers,
  Sparkles,
  User,
  Workflow,
} from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Visual multi-agent architecture in the same spirit as orchestration diagrams:
 * one main agent/orchestrator box, explicit ports, sub-agents and tools below,
 * dashed connectors. Mapped to what this system actually does — agents do not
 * chat with each other; the pipeline routes through a contract layer.
 */

type FocusId =
  | "chat"
  | "orchestrator"
  | "memory"
  | "model"
  | "contract"
  | "annotator"
  | "synthesizer"
  | "drafter"
  | "critic"
  | "pattern"
  | "validators"
  | "human";

interface FocusInfo {
  title: string;
  kind: string;
  body: string;
}

const FOCUS: Record<FocusId, FocusInfo> = {
  chat: {
    title: "Lawyer / operator",
    kind: "human",
    body: "Starts a learn or generate job from the UI or CLI. Not a chat with a single mega-agent — a named flow with a recorded stage timeline.",
  },
  orchestrator: {
    title: "Pipeline orchestrator",
    kind: "main",
    body: "Owns stage order for learn and generate. Decides fan-out, degradation, redraft, and escalation. Agents never choose the next hop.",
  },
  memory: {
    title: "Shared memory (not agent memory)",
    kind: "state",
    body: "SQLite: template versions, documents + provenance, run stages, call traces. Agents do not keep their own memory between calls — the orchestrator reads and writes this store. What looks like a ‘memory’ box is system state, not a chat history inside each agent.",
  },
  model: {
    title: "Model backends",
    kind: "provider",
    body: "One complete() interface: Cursor, OpenAI, Anthropic, Gemini, or offline fake. Chosen in config / the header. Cache keys include the backend name.",
  },
  contract: {
    title: "Contract layer (the port)",
    kind: "layer",
    body: "Every agent call: prompt → cache → complete → extract JSON → Pydantic schema → repair → retry. This is the only door models go through.",
  },
  annotator: {
    title: "Annotator sub-agent",
    kind: "agent",
    body: "Learn · one call per filing in parallel. Labels section roles so Pattern detect can merge differently titled sections.",
  },
  synthesizer: {
    title: "Synthesizer sub-agent",
    kind: "agent",
    body: "Learn · once per run. Names variables and writes gap instructions from induction. Failure aborts learn.",
  },
  drafter: {
    title: "Drafter sub-agent",
    kind: "agent",
    body: "Generate · one call per gap. Writes only reserved prose. May redraft once when a check names the span.",
  },
  critic: {
    title: "Critic sub-agent",
    kind: "agent",
    body: "Generate · reports soft issues. Cannot clear a validator blocker. Does not rewrite.",
  },
  pattern: {
    title: "Pattern detect (tool)",
    kind: "tool",
    body: "Deterministic learning: align, mask, count support, coreference, merge clause variants. Not an LLM — bookkeeping on purpose.",
  },
  validators: {
    title: "Validators / Template QA (tools)",
    kind: "tool",
    body: "Locked text, slots, dates, math, citations; evidence can overrule the synthesizer. Outranks every agent.",
  },
  human: {
    title: "Named lawyer (final gate)",
    kind: "human",
    body: "Approves templates and every document. Edits feed attributed amendments. Always last.",
  },
};

export function MultiAgentDiagram() {
  const [focus, setFocus] = useState<FocusId>("orchestrator");
  const info = FOCUS[focus];

  return (
    <div className="space-y-4">
      <div
        className={cn(
          "relative overflow-hidden rounded-xl border bg-card",
          "bg-[radial-gradient(circle_at_1px_1px,color-mix(in_oklab,var(--color-border)_70%,transparent)_1px,transparent_0)]",
          "bg-size-[18px_18px]",
        )}
      >
        <div className="relative space-y-0 p-4 sm:p-6">
          {/* Entry */}
          <div className="mb-4 flex justify-center">
            <NodeChip
              id="chat"
              focus={focus}
              onFocus={setFocus}
              icon={User}
              label="Start a run"
              hint="Learn or Generate"
              tone="human"
            />
          </div>

          <Connector down />

          {/* Main orchestrator enclosure — like "Main AI Agent" */}
          <div className="rounded-xl border-2 border-foreground/15 bg-background/90 p-4 shadow-sm sm:p-5">
            <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1 text-center sm:text-left">
                <h3 className="font-semibold text-sm">Main orchestrator</h3>
                <p className="mx-auto mt-0.5 max-w-xl text-[11px] text-muted-foreground sm:mx-0">
                  Routes the job through stages, tools, and sub-agents. Holds
                  the timeline. Does not invent legal text itself.
                </p>
              </div>
              <span className="rounded bg-muted px-2 py-0.5 font-medium text-[10px] text-muted-foreground uppercase tracking-wide">
                pipeline
              </span>
            </div>

            <div className="mx-auto grid max-w-4xl gap-3 sm:grid-cols-3 sm:items-start">
              <NodeCard
                id="memory"
                focus={focus}
                onFocus={setFocus}
                icon={Database}
                title="Memory"
                subtitle="Templates · runs · provenance"
                tone="state"
              />

              <div className="flex flex-col items-center gap-2">
                <NodeCard
                  id="orchestrator"
                  focus={focus}
                  onFocus={setFocus}
                  icon={Workflow}
                  title="Answer the job"
                  subtitle="Stage machine for learn / generate"
                  tone="main"
                  primary
                />
                <div className="flex flex-wrap justify-center gap-3 pt-1">
                  <Port label="Model" active={focus === "model"} />
                  <Port label="Memory" active={focus === "memory"} />
                  <Port label="Contract" active={focus === "contract"} />
                </div>
              </div>

              <NodeCard
                id="model"
                focus={focus}
                onFocus={setFocus}
                icon={Sparkles}
                title="Model"
                subtitle="OpenAI · Anthropic · … · offline"
                tone="provider"
              />
            </div>

            <Connector down label="through the contract port" />

            <div className="flex justify-center">
              <NodeCard
                id="contract"
                focus={focus}
                onFocus={setFocus}
                icon={Layers}
                title="Contract layer"
                subtitle="prompt → cache → complete → JSON → schema → repair"
                tone="layer"
                wide
              />
            </div>
          </div>

          <Connector down label="delegates to specialized workers" />

          {/* Sub-agents row */}
          <div>
            <p className="mb-2 text-center font-medium text-[11px] text-muted-foreground uppercase tracking-wide">
              Sub-agents
            </p>
            <div className="mx-auto grid max-w-4xl gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <SubAgent
                id="annotator"
                focus={focus}
                onFocus={setFocus}
                title="Annotator"
                when="Learn · × filings"
              />
              <SubAgent
                id="synthesizer"
                focus={focus}
                onFocus={setFocus}
                title="Synthesizer"
                when="Learn · ×1"
              />
              <SubAgent
                id="drafter"
                focus={focus}
                onFocus={setFocus}
                title="Drafter"
                when="Generate · × gaps"
              />
              <SubAgent
                id="critic"
                focus={focus}
                onFocus={setFocus}
                title="Critic"
                when="Generate · report"
              />
            </div>
          </div>

          <Connector down label="and deterministic tools (not models)" />

          {/* Tools */}
          <div>
            <p className="mb-2 text-center font-medium text-[11px] text-muted-foreground uppercase tracking-wide">
              Tools
            </p>
            <div className="mx-auto grid max-w-3xl gap-3 sm:grid-cols-2">
              <ToolNode
                id="pattern"
                focus={focus}
                onFocus={setFocus}
                title="Pattern detect"
                meta="align · mask · support · coreference"
              />
              <ToolNode
                id="validators"
                focus={focus}
                onFocus={setFocus}
                title="Validators / Template QA"
                meta="locked text · slots · dates · math · citations"
              />
            </div>
          </div>

          <Connector down label="always ends with a person" />

          <div className="flex justify-center">
            <NodeChip
              id="human"
              focus={focus}
              onFocus={setFocus}
              icon={User}
              label="Named lawyer"
              hint="Approve · review · edit"
              tone="human"
            />
          </div>
        </div>

        {/* Detail dock */}
        <div className="border-t bg-background/95 px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-sm">{info.title}</span>
            <span className="rounded bg-muted px-1.5 py-0.5 font-medium text-[10px] text-muted-foreground uppercase tracking-wide">
              {info.kind}
            </span>
          </div>
          <p className="mt-1.5 max-w-3xl text-muted-foreground text-xs leading-relaxed">
            {info.body}
          </p>
        </div>
      </div>

      {/* Compact principle callout */}
      <div className="grid gap-3 md:grid-cols-3">
        <Principle
          title="Not a chat swarm"
          body="Sub-agents never message each other. The orchestrator calls them in stage order and stores typed results."
        />
        <Principle
          title="One port to the models"
          body="The contract layer is the diamond port: schema, repair, budget, cache. Backends are swappable underneath."
        />
        <Principle
          title="Tools outrank agents"
          body="Pattern detect and validators are tools on purpose. Counting and checks stay reproducible."
        />
      </div>
    </div>
  );
}

function Connector({ down, label }: { down?: boolean; label?: string }) {
  return (
    <div
      className={cn(
        "flex flex-col items-center py-2 text-primary/50",
        !down && "hidden",
      )}
    >
      <div className="h-4 w-px border-primary/40 border-l border-dashed" />
      <div className="size-1.5 rotate-45 border border-primary/50 bg-background" />
      {label && (
        <span className="mt-1 max-w-[16rem] text-center text-[10px] text-muted-foreground">
          {label}
        </span>
      )}
      <div className="mt-1 h-3 w-px border-primary/40 border-l border-dashed" />
    </div>
  );
}

function Port({ label, active }: { label: string; active?: boolean }) {
  return (
    <div className="flex flex-col items-center gap-1">
      <div
        className={cn(
          "size-2.5 rotate-45 border-2 bg-background",
          active ? "border-primary bg-primary/20" : "border-primary/40",
        )}
      />
      <span className="text-[9px] text-muted-foreground">{label}</span>
    </div>
  );
}

function NodeCard({
  id,
  focus,
  onFocus,
  icon: Icon,
  title,
  subtitle,
  tone,
  primary,
  wide,
}: {
  id: FocusId;
  focus: FocusId;
  onFocus: (id: FocusId) => void;
  icon: typeof Bot;
  title: string;
  subtitle: string;
  tone: string;
  primary?: boolean;
  wide?: boolean;
}) {
  const selected = focus === id;
  return (
    <button
      type="button"
      onClick={() => onFocus(id)}
      aria-pressed={selected}
      className={cn(
        "rounded-lg border bg-card px-3 py-3 text-left shadow-sm transition-all",
        wide ? "w-full max-w-2xl" : "w-full",
        primary && "border-primary/40 ring-1 ring-primary/20",
        selected && "border-primary ring-2 ring-primary/30",
        tone === "layer" && "border-dashed",
      )}
    >
      <div className="flex items-start gap-2.5">
        <span
          className={cn(
            "flex size-8 shrink-0 items-center justify-center rounded-md",
            primary ? "bg-primary text-primary-foreground" : "bg-muted",
          )}
        >
          <Icon className="size-4" />
        </span>
        <div className="min-w-0">
          <div className="font-medium text-xs">{title}</div>
          <div className="mt-0.5 text-[11px] text-muted-foreground leading-snug">
            {subtitle}
          </div>
        </div>
      </div>
    </button>
  );
}

function NodeChip({
  id,
  focus,
  onFocus,
  icon: Icon,
  label,
  hint,
  tone,
}: {
  id: FocusId;
  focus: FocusId;
  onFocus: (id: FocusId) => void;
  icon: typeof Bot;
  label: string;
  hint: string;
  tone: "human" | "main";
}) {
  const selected = focus === id;
  return (
    <button
      type="button"
      onClick={() => onFocus(id)}
      aria-pressed={selected}
      className={cn(
        "inline-flex items-center gap-2.5 rounded-full border bg-card px-3.5 py-2 shadow-sm transition-all",
        tone === "human" && "border-caution/40",
        selected && "ring-2 ring-primary/30",
      )}
    >
      <span
        className={cn(
          "flex size-7 items-center justify-center rounded-full",
          tone === "human" ? "bg-caution/15 text-caution" : "bg-muted",
        )}
      >
        <Icon className="size-3.5" />
      </span>
      <span className="text-left">
        <span className="block font-medium text-xs">{label}</span>
        <span className="block text-[10px] text-muted-foreground">{hint}</span>
      </span>
    </button>
  );
}

function SubAgent({
  id,
  focus,
  onFocus,
  title,
  when,
}: {
  id: FocusId;
  focus: FocusId;
  onFocus: (id: FocusId) => void;
  title: string;
  when: string;
}) {
  const selected = focus === id;
  return (
    <button
      type="button"
      onClick={() => onFocus(id)}
      aria-pressed={selected}
      className={cn(
        "rounded-2xl border bg-card px-3 py-3 text-left shadow-sm transition-all",
        selected && "border-primary ring-2 ring-primary/30",
      )}
    >
      <div className="flex items-center gap-2">
        <span className="flex size-8 items-center justify-center rounded-full bg-primary/10 text-primary">
          <Bot className="size-4" />
        </span>
        <div>
          <div className="font-medium text-xs">{title}</div>
          <div className="text-[10px] text-muted-foreground">{when}</div>
        </div>
      </div>
      <div className="mt-3 flex justify-center gap-4 border-t border-dashed pt-2">
        <Port label="Model" />
        <Port label="Contract" />
      </div>
    </button>
  );
}

function ToolNode({
  id,
  focus,
  onFocus,
  title,
  meta,
}: {
  id: FocusId;
  focus: FocusId;
  onFocus: (id: FocusId) => void;
  title: string;
  meta: string;
}) {
  const selected = focus === id;
  return (
    <button
      type="button"
      onClick={() => onFocus(id)}
      aria-pressed={selected}
      className={cn(
        "flex items-start gap-3 rounded-full border bg-card px-4 py-3 text-left shadow-sm transition-all sm:rounded-xl",
        selected && "border-primary ring-2 ring-primary/30",
      )}
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-full border bg-muted">
        <Boxes className="size-4 text-muted-foreground" />
      </span>
      <div className="min-w-0">
        <div className="font-medium text-xs">{title}</div>
        <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
          {meta}
        </div>
      </div>
    </button>
  );
}

function Principle({ title, body }: { title: string; body: string }) {
  return (
    <div className="rounded-lg border bg-card px-3.5 py-3">
      <div className="font-medium text-xs">{title}</div>
      <p className="mt-1 text-[11px] text-muted-foreground leading-relaxed">
        {body}
      </p>
    </div>
  );
}
