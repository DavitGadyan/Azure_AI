"use client";

import { useEffect, useState } from "react";
import {
  api,
  type AgentSummary,
  type AuditEvent,
  type UsageSummary,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { formatUsd, relativeTime } from "@/lib/utils";

/**
 * What IDDT needs to run this rather than watch it: what it costs, which function is
 * spending it, what the assistant has been doing, and which guardrails have fired.
 *
 * Everything here comes from the same audit and usage stores the monthly transparency
 * report is produced from, so the number on this page and the number in the report
 * cannot disagree.
 */
export function InsightsDashboard() {
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.usage(), api.audit(40), api.agents()])
      .then(([usageResult, auditResult, agentResult]) => {
        setUsage(usageResult);
        setAudit(auditResult);
        setAgents(agentResult);
      })
      .catch(() => setError("The operations data could not be loaded."));
  }, []);

  const spendShare = usage
    ? Math.min(100, Math.round((usage.spent_today_usd / usage.daily_limit_usd) * 100))
    : 0;

  return (
    <div className="mx-auto max-w-5xl space-y-10 px-6 py-10">
      <header>
        <h1 className="text-xl font-semibold">Operate</h1>
        <p className="mt-2 max-w-2xl text-sm text-secondary">
          Cost, activity and the access trail. The same records the monthly
          transparency report is generated from.
        </p>
      </header>

      {error && (
        <p className="rounded-card border border-critical/30 bg-critical/5 p-4 text-sm text-critical">
          {error}
        </p>
      )}

      <section>
        <h2 className="text-sm font-medium text-secondary">Your spend today</h2>
        <div className="mt-3 rounded-card border border-border bg-surface p-5">
          <div className="flex items-baseline justify-between">
            <span className="text-2xl font-semibold">
              {formatUsd(usage?.spent_today_usd ?? 0)}
            </span>
            <span className="text-xs text-tertiary">
              of {formatUsd(usage?.daily_limit_usd ?? 0)} daily allowance
            </span>
          </div>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-surface-raised">
            <div
              className="h-full rounded-full bg-accent transition-all"
              style={{ width: `${spendShare}%` }}
            />
          </div>
          <p className="mt-2 text-xs text-tertiary">
            At 75 percent the assistant switches to the cheaper model deployment before
            it refuses — a slower answer beats no answer.
          </p>
        </div>
      </section>

      <section className="grid gap-6 md:grid-cols-2">
        <div>
          <h2 className="text-sm font-medium text-secondary">Cost by function</h2>
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-tertiary">
                <th className="pb-2 font-normal">Function</th>
                <th className="pb-2 text-right font-normal">Calls</th>
                <th className="pb-2 text-right font-normal">Tokens</th>
                <th className="pb-2 text-right font-normal">Cost</th>
              </tr>
            </thead>
            <tbody>
              {(usage?.by_agent ?? []).map((row) => (
                <tr key={row.agent} className="border-b border-border/50">
                  <td className="py-2">{row.agent}</td>
                  <td className="py-2 text-right text-secondary">{row.calls}</td>
                  <td className="py-2 text-right text-secondary">
                    {row.tokens.toLocaleString()}
                  </td>
                  <td className="py-2 text-right">{formatUsd(row.cost_usd)}</td>
                </tr>
              ))}
              {(usage?.by_agent ?? []).length === 0 && (
                <tr>
                  <td colSpan={4} className="py-4 text-sm text-tertiary">
                    Nothing recorded yet — ask a question first.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div>
          <h2 className="text-sm font-medium text-secondary">Agents in service</h2>
          <ul className="mt-3 space-y-2">
            {agents.map((agent) => (
              <li
                key={agent.name}
                className="rounded-md border border-border bg-surface p-3"
              >
                <div className="flex items-center gap-2">
                  <Badge variant="accent">{agent.name}</Badge>
                  <span className="text-sm">{agent.label}</span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-tertiary">
                  {agent.description}
                </p>
                <p className="mt-1 text-[11px] text-tertiary">
                  tools: {agent.tools.join(", ")}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section>
        <h2 className="text-sm font-medium text-secondary">Your access trail</h2>
        <p className="mt-1 text-xs text-tertiary">
          Document identifiers, never document content — an access log should not become
          a second copy of the corpus. Reading another user&apos;s trail needs the
          auditor role.
        </p>
        <ul className="mt-3 divide-y divide-border rounded-card border border-border bg-surface">
          {audit.map((event, index) => (
            <li key={index} className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-sm">
              <Badge
                variant={
                  event.event.startsWith("approval")
                    ? "caution"
                    : event.event.includes("denied")
                      ? "critical"
                      : "neutral"
                }
              >
                {event.event}
              </Badge>
              {event.agent && <span className="text-xs text-tertiary">{event.agent}</span>}
              {event.resource_ids.length > 0 && (
                <span className="font-mono text-[11px] text-tertiary">
                  {event.resource_ids.slice(0, 3).join(", ")}
                  {event.resource_ids.length > 3 && ` +${event.resource_ids.length - 3}`}
                </span>
              )}
              <span className="ml-auto text-xs text-tertiary">
                {relativeTime(event.created_at)}
              </span>
            </li>
          ))}
          {audit.length === 0 && (
            <li className="px-4 py-4 text-sm text-tertiary">Nothing recorded yet.</li>
          )}
        </ul>
      </section>
    </div>
  );
}
