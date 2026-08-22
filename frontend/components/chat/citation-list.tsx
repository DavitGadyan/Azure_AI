"use client";

import { useState } from "react";
import type { Citation } from "@/lib/api";

/**
 * Citations as openable cards.
 *
 * The link matters more than the snippet: an answer a user can verify in one click is
 * an answer they will act on, and one they cannot check is one they will re-ask a
 * colleague about anyway.
 */
export function CitationList({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState<number | null>(null);

  return (
    <div className="mt-4 space-y-1.5 border-t border-border pt-3">
      <p className="text-[11px] uppercase tracking-wide text-tertiary">Sources</p>
      {citations.map((citation) => (
        <div key={citation.document_id} className="text-sm">
          <div className="flex items-baseline gap-2">
            <span className="text-xs text-tertiary">[{citation.index}]</span>
            <button
              onClick={() => setOpen(open === citation.index ? null : citation.index)}
              className="text-left text-secondary underline decoration-dotted underline-offset-2 hover:text-primary"
            >
              {citation.title}
            </button>
            <a
              href={citation.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-accent"
            >
              open ↗
            </a>
          </div>
          {open === citation.index && (
            <p className="ml-6 mt-1 whitespace-pre-wrap rounded-md bg-surface-raised p-3 text-xs leading-relaxed text-secondary">
              {citation.heading_path && (
                <span className="mb-1 block text-tertiary">{citation.heading_path}</span>
              )}
              {citation.snippet}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}
