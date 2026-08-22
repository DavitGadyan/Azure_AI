"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { cn } from "@/lib/utils";
import {
  getResolvedServerSnapshot,
  getResolvedSnapshot,
  initTheme,
  setThemePreference,
  subscribeResolved,
} from "@/lib/theme-store";
import { DevUserSwitcher } from "@/components/dev-user-switcher";

const NAV = [
  { href: "/chat", label: "Ask" },
  { href: "/review", label: "Review" },
  { href: "/insights", label: "Operate" },
  { href: "/architecture", label: "Architecture" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  // Subscribed rather than copied into component state: the theme is external state
  // (the OS preference, localStorage, and a canvas that reads it outside React), and
  // useSyncExternalStore is what that shape is for.
  const resolved = useSyncExternalStore(
    subscribeResolved,
    getResolvedSnapshot,
    getResolvedServerSnapshot,
  );
  const dark = resolved === "dark";

  useEffect(initTheme, []);

  function toggleTheme() {
    setThemePreference(dark ? "light" : "dark");
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-border bg-canvas/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-6">
          <Link href="/" className="flex items-center gap-2 font-medium">
            <span
              aria-hidden
              className="inline-block h-5 w-5 rounded-[5px] bg-accent"
              style={{ clipPath: "polygon(0 0, 100% 0, 100% 62%, 62% 100%, 0 100%)" }}
            />
            <span className="hidden sm:inline">Corporate AI</span>
          </Link>

          <nav className="flex items-center gap-1">
            {NAV.map((item) => {
              const active = pathname?.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-sm transition-colors",
                    active
                      ? "bg-surface-raised text-primary"
                      : "text-secondary hover:text-primary",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="ml-auto flex items-center gap-3">
            <DevUserSwitcher />
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-md border border-border px-2 py-1 text-xs text-secondary hover:text-primary"
            >
              {dark ? "Light" : "Dark"}
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">{children}</main>
    </div>
  );
}
