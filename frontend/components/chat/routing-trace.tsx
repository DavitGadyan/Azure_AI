"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";

export interface TraceStep {
  kind: "routed" | "tool" | "guardrail";
  label: string;
  detail: string;
}

const DOT: Record<TraceStep["kind"], string> = {
  routed: "bg-accent",
  tool: "bg-tertiary",
  guardrail: "bg-caution",
};

/**
 * What the system did, while it did it.
 *
 * Worth the screen space because the most common objection to an assistant over
 * corporate data is "how do I know where that came from". Showing the routing
 * decision, the retrieval call and any guardrail that fired answers it before it is
 * asked — and gives IDDT something to point at when a user reports a bad answer.
 */
export function RoutingTrace({ steps }: { steps: TraceStep[] }) {
  const [expanded, setExpanded] = useState(false);
  const summary = steps.find((step) => step.kind === "routed");

  return (
    <div className="rounded-md border border-border/70 bg-surface-raised/50 px-3 py-2 text-xs">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center gap-2 text-left text-tertiary hover:text-secondary"
      >
        <span className={cn("h-1.5 w-1.5 rounded-full", DOT.routed)} />
        <span>{summary?.label ?? "Working"}</span>
        <span className="ml-auto">{expanded ? "hide" : `${steps.length} steps`}</span>
      </button>

      {expanded && (
        <ol className="mt-2 space-y-1.5 border-t border-border pt-2">
          {steps.map((step, index) => (
            <li key={index} className="flex gap-2">
              <span className={cn("mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full", DOT[step.kind])} />
              <span className="text-secondary">
                {step.label}
                {step.detail && <span className="text-tertiary"> — {step.detail}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
