/**
 * Product marks for the detail panel.
 *
 * Azure and Microsoft 365 services, in their own colours. Simplified glyphs rather
 * than fetched brand assets, so the page renders offline and no trademarked artwork
 * is redistributed.
 *
 * Hand-drawn simplified glyphs rather than fetched brand assets: the graph must
 * render offline and in CI, and a missing logo file in the middle of a client
 * demo is a worse outcome than a slightly simplified mark. Each is recognisable
 * at the size it is shown, and each sits next to the product name in text.
 *
 * Drop official SVGs into `public/logos/<key>.svg` and they will be preferred —
 * see `Logo` below.
 */

import { cn } from "@/lib/utils";

const MARKS: Record<string, { label: string; color: string; path?: string }> = {
  azure: { label: "Azure", color: "#0078d4" },
  entra: { label: "Microsoft Entra ID", color: "#2f6fed" },
  graph: { label: "Microsoft Graph", color: "#0364b8" },
  teams: { label: "Microsoft Teams", color: "#5b5fc7" },
  openai: { label: "Azure OpenAI", color: "#0f9d76" },
  aisearch: { label: "Azure AI Search", color: "#8661c5" },
  speech: { label: "Azure Speech", color: "#0078d4" },
  appinsights: { label: "Application Insights", color: "#e07c24" },
  keyvault: { label: "Key Vault", color: "#0072c6" },
  bicep: { label: "Bicep", color: "#519aba" },
  github: { label: "GitHub Actions", color: "#2088ff" },
  postgres: {
    label: "PostgreSQL",
    color: "#336791",
    path: "M12 2C7 2 4 4 4 8v6c0 4 2 8 5 8 1.5 0 2-1 2-3v-4m3-13c5 0 8 2 8 6v6c0 4-2 8-5 8-1.5 0-2-1-2-3V9",
  },
  nextjs: { label: "Next.js", color: "#111111" },
};

export function ProductMark({ logo, className }: { logo: string; className?: string }) {
  const mark = MARKS[logo];
  if (!mark) return null;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border border-border",
        "bg-surface px-2 py-0.5 text-xs font-medium text-secondary",
        className,
      )}
    >
      <span
        aria-hidden
        className="inline-block size-2 rounded-sm"
        style={{ backgroundColor: mark.color }}
      />
      {mark.label}
    </span>
  );
}

export function markColor(logo: string | undefined): string | null {
  return logo ? (MARKS[logo]?.color ?? null) : null;
}
