import { defineConfig } from "vitest/config";
import path from "node:path";

/**
 * The architecture data tests run with nothing else running — no backend, no network,
 * no browser. That is deliberate: the architecture page is shown live to people making
 * decisions, and a demo that fails because a service is cold is a demo that failed for
 * no reason.
 */
export default defineConfig({
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
  resolve: {
    alias: { "@": path.resolve(__dirname, ".") },
  },
});
