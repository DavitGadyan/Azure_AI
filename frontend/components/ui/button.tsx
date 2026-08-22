"use client";

import { cn } from "@/lib/utils";
import type { ButtonHTMLAttributes } from "react";

/**
 * Variant names match what the architecture explorer components expect, so those
 * files stay as delivered and this one carries the styling.
 */
type Variant = "primary" | "secondary" | "outline" | "ghost" | "danger";
type Size = "sm" | "md" | "icon";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-white hover:bg-accent/90",
  secondary: "border border-border bg-surface-raised text-primary hover:bg-surface",
  outline: "border border-border bg-surface text-primary hover:bg-surface-raised",
  ghost: "text-secondary hover:bg-surface-raised hover:text-primary",
  danger: "border border-critical/40 text-critical hover:bg-critical/10",
};

const SIZES: Record<Size, string> = {
  sm: "h-8 px-3 text-xs",
  md: "h-10 px-4 text-sm",
  icon: "h-8 w-8",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

export function Button({
  className,
  variant = "primary",
  size = "md",
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        "disabled:pointer-events-none disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
      {...props}
    />
  );
}
