"use client";

import dynamic from "next/dynamic";

/**
 * Client boundary for the explorer.
 *
 * Three.js touches `window` at module load, so the graph must not be server-rendered
 * — and `ssr: false` is only permitted inside a client component, which is what this
 * file exists to be.
 */
export const ExplorerClient = dynamic(
  () =>
    import("@/components/architecture/architecture-explorer").then(
      (module) => module.ArchitectureExplorer,
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center text-sm text-tertiary">
        Loading the architecture…
      </div>
    ),
  },
);
