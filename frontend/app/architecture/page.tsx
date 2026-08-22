import { ExplorerClient } from "@/components/architecture/explorer-client";

export const metadata = {
  title: "Architecture · ILRI Corporate AI",
  description:
    "The system as a pipeline you can explore: what each component does, why it is there, what it saves the institute and what staff feel.",
};

/**
 * The page has no data dependency on the backend at all — every node, link and tour
 * stop is a static import. That is deliberate: this page gets shown live to people
 * making decisions, and a demonstration that fails because a service is cold is a
 * demonstration that failed for no reason.
 */
export default function ArchitecturePage() {
  return <ExplorerClient />;
}
