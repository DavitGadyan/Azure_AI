/**
 * The typed client for the backend.
 *
 * One place holds the base URL, the bearer token and the correlation header, so no
 * component ever constructs a request by hand — which is how an endpoint quietly ends
 * up being called without authentication.
 */

import { getAccessToken } from "@/lib/auth";
import { takeFrames } from "@/lib/sse";

const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface Citation {
  index: number;
  document_id: string;
  title: string;
  url: string;
  snippet: string;
  heading_path: string;
  score: number;
}

export interface GuardrailVerdict {
  guardrail: string;
  action: "allow" | "redact" | "block" | "review";
  reason: string;
  detail: Record<string, unknown>;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  agent: string;
  citations: Citation[];
  guardrails: GuardrailVerdict[];
  approval_id: string | null;
  stopped_reason: string;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  latency_ms: number;
}

export interface Approval {
  id: string;
  conversation_id: string;
  agent: string;
  tool: string;
  summary: string;
  preview: string;
  status: string;
  requested_by: string;
  created_at: string;
  expires_at: string;
  decided_by: string | null;
  decision_reason: string;
  result: string;
}

export interface AgentSummary {
  name: string;
  label: string;
  description: string;
  tools: string[];
  examples: string[];
}

export interface UsageSummary {
  by_agent: { agent: string; cost_usd: number; tokens: number; calls: number }[];
  by_department: { department: string; cost_usd: number; calls: number }[];
  spent_today_usd: number;
  daily_limit_usd: number;
}

export interface AuditEvent {
  correlation_id: string;
  event: string;
  actor_upn: string;
  agent: string;
  resource_ids: string[];
  detail: Record<string, unknown>;
  created_at: string;
}

export interface DevUser {
  id: string;
  display_name: string;
  mail: string;
  job_title: string;
  department: string;
  groups: string[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly correlationId: string | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const correlationId = response.headers.get("x-correlation-id");
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      detail = body.detail ?? detail;
    } catch {
      // A non-JSON error body is still an error; the status carries the meaning.
    }
    throw new ApiError(detail, response.status, correlationId);
  }

  return (await response.json()) as T;
}

export const api = {
  chat: (message: string, conversationId?: string) =>
    request<ChatResponse>("/v1/chat", {
      method: "POST",
      body: JSON.stringify({ message, conversation_id: conversationId ?? null }),
    }),

  pendingApprovals: () => request<Approval[]>("/v1/review/pending"),

  approve: (id: string, reason: string) =>
    request<Approval>(`/v1/review/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  reject: (id: string, reason: string) =>
    request<Approval>(`/v1/review/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  agents: () => request<AgentSummary[]>("/v1/insights/agents"),
  usage: () => request<UsageSummary>("/v1/insights/usage"),
  audit: (limit = 50) => request<AuditEvent[]>(`/v1/insights/audit?limit=${limit}`),
  devUsers: () => request<DevUser[]>("/v1/dev/users"),
};

/** Typed stream events, matching app/orchestration/events.py. */
export type StreamEvent =
  | { type: "routed"; agent: string; confidence: number; reason: string; method: string; needs_clarification: boolean }
  | { type: "tool_call"; tool: string; arguments: Record<string, unknown> }
  | { type: "tool_result"; tool: string; characters: number; resources: string[] }
  | { type: "citations"; citations: Citation[] }
  | { type: "token"; text: string }
  | { type: "guardrail"; guardrail: string; action: string; reason: string }
  | { type: "approval_required"; approval: Approval }
  | { type: "usage"; prompt_tokens: number; completion_tokens: number; cost_usd: number }
  | { type: "error"; message: string; code: string }
  | { type: "done"; message_id: string; reason: string }
  | { type: "persisted"; conversation_id: string; message_id: string };

/**
 * Reads the SSE stream.
 *
 * Hand-rolled rather than EventSource because EventSource cannot send an
 * Authorization header or a POST body, and putting a token in a query string would
 * write it into every proxy log between here and the service.
 */
export async function* streamChat(
  message: string,
  conversationId?: string,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const token = await getAccessToken();
  const response = await fetch(`${BASE_URL}/v1/chat/stream`, {
    method: "POST",
    signal,
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, conversation_id: conversationId ?? null }),
  });

  if (!response.ok || !response.body) {
    throw new ApiError(
      `stream failed: ${response.status}`,
      response.status,
      response.headers.get("x-correlation-id"),
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const { frames, rest } = takeFrames(buffer);
    buffer = rest;

    for (const frame of frames) {
      try {
        yield { type: frame.event, ...JSON.parse(frame.data) } as StreamEvent;
      } catch {
        // A malformed frame is dropped rather than killing the stream: the user is
        // mid-answer and losing the rest of it helps nobody.
      }
    }
  }
}
