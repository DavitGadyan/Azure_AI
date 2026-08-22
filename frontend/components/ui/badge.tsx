import { cn } from "@/lib/utils";
import type { HTMLAttributes } from "react";

/** `variant` rather than `tone`, to match the explorer components as delivered. */
type Variant = "neutral" | "outline" | "accent" | "positive" | "caution" | "critical";

const VARIANTS: Record<Variant, string> = {
  neutral: "border-border bg-surface-raised text-secondary",
  outline: "border-border bg-transparent text-tertiary",
  accent: "border-accent/30 bg-accent/10 text-accent",
  positive: "border-positive/30 bg-positive/10 text-positive",
  caution: "border-caution/30 bg-caution/10 text-caution",
  critical: "border-critical/30 bg-critical/10 text-critical",
};

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: Variant;
}

export function Badge({ className, variant = "neutral", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}
