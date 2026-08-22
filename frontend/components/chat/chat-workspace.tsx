"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { streamChat, type Approval, type Citation, type StreamEvent } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CitationList } from "@/components/chat/citation-list";
import { RoutingTrace, type TraceStep } from "@/components/chat/routing-trace";
import { formatMs, formatUsd } from "@/lib/utils";

interface Turn {
  question: string;
  answer: string;
  agent: string;
  citations: Citation[];
  trace: TraceStep[];
  approval: Approval | null;
  costUsd: number;
  latencyMs: number;
  error: string | null;
  streaming: boolean;
}

const SUGGESTIONS = [
  "How many days of annual leave can I carry over?",
  "How many quotations do I need for a USD 12,000 purchase?",
  "My MFA prompt keeps looping — how do I fix it?",
  "Email my manager the travel approval rules.",
];

export function ChatWorkspace() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string>();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  const ask = useCallback(
    async (question: string) => {
      if (!question.trim() || busy) return;
      setBusy(true);
      setInput("");

      const index = turns.length;
      setTurns((previous) => [
        ...previous,
        {
          question,
          answer: "",
          agent: "",
          citations: [],
          trace: [],
          approval: null,
          costUsd: 0,
          latencyMs: 0,
          error: null,
          streaming: true,
        },
      ]);

      const started = performance.now();
      const update = (patch: (turn: Turn) => Turn) =>
        setTurns((previous) =>
          previous.map((turn, i) => (i === index ? patch(turn) : turn)),
        );

      try {
        for await (const event of streamChat(question, conversationId)) {
          applyEvent(event, update, setConversationId);
        }
      } catch (error) {
        update((turn) => ({
          ...turn,
          error:
            error instanceof Error
              ? error.message
              : "The assistant could not be reached.",
        }));
      } finally {
        update((turn) => ({
          ...turn,
          streaming: false,
          latencyMs: turn.latencyMs || Math.round(performance.now() - started),
        }));
        setBusy(false);
      }
    },
    [busy, conversationId, turns.length],
  );

  return (
    <div className="mx-auto flex h-[calc(100vh-3.5rem)] max-w-4xl flex-col px-6">
      <div className="flex-1 space-y-8 overflow-y-auto py-8">
        {turns.length === 0 && <EmptyState onPick={ask} />}

        {turns.map((turn, index) => (
          <article key={index} className="space-y-3">
            <p className="text-right text-sm">
              <span className="inline-block rounded-2xl rounded-br-sm bg-surface-raised px-4 py-2 text-left">
                {turn.question}
              </span>
            </p>

            {turn.trace.length > 0 && <RoutingTrace steps={turn.trace} />}

            {turn.error ? (
              <p className="rounded-card border border-critical/30 bg-critical/5 p-4 text-sm text-critical">
                {turn.error}
              </p>
            ) : (
              <div className="rounded-card border border-border bg-surface p-4">
                <p className="whitespace-pre-wrap text-[15px] leading-relaxed">
                  {turn.answer}
                  {turn.streaming && <span className="animate-pulse">▌</span>}
                </p>

                {turn.citations.length > 0 && (
                  <CitationList citations={turn.citations} />
                )}

                {turn.approval && <ApprovalNotice approval={turn.approval} />}

                {!turn.streaming && (
                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border pt-3 text-[11px] text-tertiary">
                    {turn.agent && <Badge variant="accent">{turn.agent}</Badge>}
                    <span>{formatMs(turn.latencyMs)}</span>
                    <span>·</span>
                    <span>{formatUsd(turn.costUsd)}</span>
                  </div>
                )}
              </div>
            )}
          </article>
        ))}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          void ask(input);
        }}
        className="sticky bottom-0 border-t border-border bg-canvas py-4"
      >
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Ask about leave, procurement, grants or IT…"
            className="flex-1 rounded-md border border-border bg-surface px-4 py-2.5 text-sm outline-none focus:border-accent"
            disabled={busy}
          />
          <Button type="submit" disabled={busy || !input.trim()}>
            {busy ? "Thinking…" : "Ask"}
          </Button>
        </div>
        <p className="mt-2 text-[11px] text-tertiary">
          Answers come only from documents you are permitted to open. Anything the
          assistant would send waits for your approval.
        </p>
      </form>
    </div>
  );
}

function applyEvent(
  event: StreamEvent,
  update: (patch: (turn: Turn) => Turn) => void,
  setConversationId: (id: string) => void,
): void {
  switch (event.type) {
    case "routed":
      update((turn) => ({
        ...turn,
        agent: event.agent,
        trace: [
          ...turn.trace,
          {
            kind: "routed",
            label: `Routed to ${event.agent}`,
            detail: `${event.method} · confidence ${event.confidence.toFixed(2)} — ${event.reason}`,
          },
        ],
      }));
      break;
    case "tool_call":
      update((turn) => ({
        ...turn,
        trace: [
          ...turn.trace,
          {
            kind: "tool",
            label: event.tool,
            detail: JSON.stringify(event.arguments).slice(0, 120),
          },
        ],
      }));
      break;
    case "tool_result":
      update((turn) => ({
        ...turn,
        trace: [
          ...turn.trace,
          {
            kind: "tool",
            label: `${event.tool} returned`,
            detail: `${event.resources.length} document(s)`,
          },
        ],
      }));
      break;
    case "citations":
      update((turn) => ({ ...turn, citations: event.citations }));
      break;
    case "guardrail":
      if (event.action !== "allow") {
        update((turn) => ({
          ...turn,
          trace: [
            ...turn.trace,
            { kind: "guardrail", label: event.guardrail, detail: event.reason },
          ],
        }));
      }
      break;
    case "token":
      update((turn) => ({ ...turn, answer: turn.answer + event.text }));
      break;
    case "approval_required":
      update((turn) => ({ ...turn, approval: event.approval ?? (event as unknown as Approval) }));
      break;
    case "usage":
      update((turn) => ({ ...turn, costUsd: turn.costUsd + event.cost_usd }));
      break;
    case "error":
      update((turn) => ({ ...turn, error: event.message }));
      break;
    case "persisted":
      setConversationId(event.conversation_id);
      break;
    default:
      break;
  }
}

function ApprovalNotice({ approval }: { approval: Approval }) {
  return (
    <div className="mt-4 rounded-md border border-caution/40 bg-caution/5 p-3">
      <p className="text-xs font-medium text-caution">Waiting for your approval</p>
      <p className="mt-1 text-sm">{approval.summary}</p>
      <a
        href="/review"
        className="mt-2 inline-block text-xs text-accent underline underline-offset-2"
      >
        Open the review queue →
      </a>
    </div>
  );
}

function EmptyState({ onPick }: { onPick: (question: string) => void }) {
  return (
    <div className="pt-10">
      <h1 className="text-xl font-semibold">What do you need?</h1>
      <p className="mt-2 max-w-xl text-sm text-secondary">
        Ask in your own words. The question is routed to the function that owns it, and
        the answer comes with the document it came from.
      </p>
      <div className="mt-6 grid gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((suggestion) => (
          <button
            key={suggestion}
            onClick={() => onPick(suggestion)}
            className="rounded-md border border-border bg-surface px-4 py-3 text-left text-sm text-secondary transition-colors hover:border-accent/50 hover:text-primary"
          >
            {suggestion}
          </button>
        ))}
      </div>
    </div>
  );
}
