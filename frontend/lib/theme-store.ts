/**
 * Theme, in a store rather than a context.
 *
 * The architecture explorer draws to a WebGL canvas and has to know the resolved
 * theme outside React's render cycle to pick node and label colours. A
 * `useSyncExternalStore` source serves both: React components subscribe, and the
 * canvas reads the snapshot directly.
 */

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const STORAGE_KEY = "ilri-theme";
const listeners = new Set<() => void>();

let preference: ThemePreference = "system";
let resolved: ResolvedTheme = "light";

function systemTheme(): ResolvedTheme {
  if (typeof window === "undefined") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function apply(): void {
  const next = preference === "system" ? systemTheme() : preference;
  if (next === resolved) return;
  resolved = next;
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = resolved;
  }
  listeners.forEach((listener) => listener());
}

export function initTheme(): void {
  if (typeof window === "undefined") return;
  const stored = window.localStorage.getItem(STORAGE_KEY) as ThemePreference | null;
  preference = stored ?? "system";
  resolved = preference === "system" ? systemTheme() : preference;
  document.documentElement.dataset.theme = resolved;
  window
    .matchMedia("(prefers-color-scheme: dark)")
    .addEventListener("change", () => preference === "system" && apply());
}

export function setThemePreference(next: ThemePreference): void {
  preference = next;
  if (typeof window !== "undefined") window.localStorage.setItem(STORAGE_KEY, next);
  apply();
}

export function getThemePreference(): ThemePreference {
  return preference;
}

export function subscribeResolved(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getResolvedSnapshot(): ResolvedTheme {
  return resolved;
}

export function getResolvedServerSnapshot(): ResolvedTheme {
  return "light";
}
