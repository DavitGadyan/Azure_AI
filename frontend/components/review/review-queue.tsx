"use client";

import { useEffect, useState } from "react";
import { api, ApiError, type Approval } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { relativeTime } from "@/lib/utils";

/**
 * The approval queue.
 *
 * The design rule here is that the reviewer sees the artefact, not a description of
 * it. A queue that says "send an email to your manager" trains people to click
 * approve; one that shows the message exactly as it will arrive lets them notice that
 * the figure is wrong.
 */
export function ReviewQueue() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // Bumped after a decision to re-run the fetch, rather than calling a loader from an
  // event handler and from an effect — one place issues the request either way.
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api
      .pendingApprovals()
      .then((rows) => {
        if (cancelled) return;
        setApprovals(rows);
        setError(null);
      })
      .catch((exception: unknown) => {
        if (cancelled) return;
        setError(
          exception instanceof ApiError && exception.status === 401
            ? "Sign in to see your review queue."
            : "The review queue could not be loaded.",
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  async function decide(approval: Approval, accept: boolean) {
    setBusy(approval.id);
    setError(null);
    try {
      const reason = reasons[approval.id] ?? "";
      if (accept) await api.approve(approval.id, reason);
      else await api.reject(approval.id, reason);
      setReloadKey((key) => key + 1);
    } catch (exception) {
      setError(
        exception instanceof ApiError
          ? `${exception.message}${exception.correlationId ? ` (ref ${exception.correlationId})` : ""}`
          : "The decision could not be recorded.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-10">
      <header>
        <h1 className="text-xl font-semibold">Review queue</h1>
        <p className="mt-2 text-sm text-secondary">
          The assistant drafts; you decide. Nothing below has been sent, booked or
          filed, and nothing will be until you approve it here.
        </p>
      </header>

      {error && (
        <p className="mt-6 rounded-card border border-critical/30 bg-critical/5 p-4 text-sm text-critical">
          {error}
        </p>
      )}

      {loading ? (
        <p className="mt-8 text-sm text-tertiary">Loading…</p>
      ) : approvals.length === 0 ? (
        <p className="mt-8 rounded-card border border-border bg-surface p-6 text-sm text-secondary">
          Nothing is waiting. When the assistant proposes an action, it appears here
          with the exact message or invitation it would create.
        </p>
      ) : (
        <ul className="mt-8 space-y-4">
          {approvals.map((approval) => (
            <li
              key={approval.id}
              className="rounded-card border border-border bg-surface p-5"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="caution">{approval.tool.replace("draft_", "")}</Badge>
                <Badge>{approval.agent}</Badge>
                <span className="text-xs text-tertiary">
                  requested {relativeTime(approval.created_at)}
                </span>
              </div>

              <p className="mt-3 font-medium">{approval.summary}</p>

              <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap rounded-md bg-surface-raised p-4 font-mono text-xs leading-relaxed text-secondary">
                {approval.preview}
              </pre>

              <input
                value={reasons[approval.id] ?? ""}
                onChange={(event) =>
                  setReasons({ ...reasons, [approval.id]: event.target.value })
                }
                placeholder="Reason (recorded in the audit trail)"
                className="mt-3 w-full rounded-md border border-border bg-canvas px-3 py-2 text-sm outline-none focus:border-accent"
              />

              <div className="mt-3 flex gap-2">
                <Button
                  size="sm"
                  disabled={busy === approval.id}
                  onClick={() => decide(approval, true)}
                >
                  Approve and send
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={busy === approval.id}
                  onClick={() => decide(approval, false)}
                >
                  Reject
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
