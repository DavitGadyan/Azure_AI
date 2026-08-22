import Link from "next/link";
import { Badge } from "@/components/ui/badge";

const ENTRY_POINTS = [
  {
    href: "/chat",
    title: "Ask",
    description:
      "Put a question to the assistant. It routes to the right function, retrieves only what you are permitted to see, and cites the document.",
  },
  {
    href: "/review",
    title: "Review",
    description:
      "Anything the assistant would send, book or file waits here for a person to approve it. Nothing reaches Microsoft 365 without a decision.",
  },
  {
    href: "/insights",
    title: "Operate",
    description:
      "Cost by function, guardrail activity and the access trail — what IDDT needs to run this rather than watch it.",
  },
  {
    href: "/architecture",
    title: "Architecture",
    description:
      "The system as a pipeline you can fly through: what each component does, why it is there, and what it costs.",
  },
];

export default function HomePage() {
  return (
    <div className="mx-auto max-w-3xl px-6 py-16">
      <Badge variant="accent">Reference implementation</Badge>
      <h1 className="mt-4 text-3xl font-semibold tracking-tight">
        Corporate AI architecture
      </h1>
      <p className="mt-3 max-w-2xl text-secondary">
        A multi-agent assistant over Microsoft 365 and Azure OpenAI. Every answer is
        retrieved in the signed-in user&apos;s own permission context, cited to a document
        they can open, and checked for grounding before it is shown. Nothing is written
        to a system of record without a person approving the specific action.
      </p>

      <div className="mt-10 grid gap-3 sm:grid-cols-2">
        {ENTRY_POINTS.map((entry) => (
          <Link
            key={entry.href}
            href={entry.href}
            className="group rounded-card border border-border bg-surface p-5 transition-colors hover:border-accent/50"
          >
            <div className="flex items-center justify-between">
              <span className="font-medium">{entry.title}</span>
              <span className="text-tertiary transition-transform group-hover:translate-x-0.5">
                →
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-secondary">
              {entry.description}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
