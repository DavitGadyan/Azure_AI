"""Grounding and relevance: is the answer supported, and is it even about the question?

The failure this prevents is the expensive one. An assistant that says "you may carry
over 15 days" when the policy says 10 is worse than one that says "I don't know",
because the user acts on it and only finds out when their leave lapses.

Two checks, because they fail differently and both were observed failing:

* **support** — the substantive words in the answer appear in the passages it cites.
  Catches fluent text the corpus does not back.
* **relevance** — the distinctive words in the *question* appear in the retrieved
  passages at all. Without this, a question about cryptocurrency payroll retrieves the
  leave policy, the answer is drawn faithfully from it, and support scores perfectly
  while the user is told something about annual leave. Supported and wrong is the
  worst combination, because it is the one that survives review.

Both are mechanical rather than another model call: cheap, deterministic, and legible
to an auditor. A model-based judge runs in the evaluation harness, where latency does
not matter, rather than on the request path.
"""

from __future__ import annotations

import re

from app.guardrails.protocol import Action, Verdict
from app.textutils import content_tokens

_CITATION = re.compile(r"\[(\d+)\]")

# Words that appear in every corporate question and therefore prove nothing about
# whether the retrieved passages are on topic.
_GENERIC = frozenset(
    {
        "document",
        "documents",
        "does",
        "guidance",
        "help",
        "information",
        "institute",
        "institution",
        "know",
        "mean",
        "policies",
        "policy",
        "procedure",
        "procedures",
        "process",
        "processes",
        "question",
        "rule",
        "rules",
        "staff",
        "tell",
        "what",
        "when",
        "where",
        "which",
    }
)

_HEDGES = (
    "i could not find",
    "i cannot find",
    "i do not have",
    "no information",
    "not in the material",
    "i have not guessed",
)


def _content_words(text: str) -> set[str]:
    return set(content_tokens(text, min_length=4))


def support_ratio(answer: str, context: str) -> float:
    """Share of the answer's content words that appear in the retrieved passages."""
    answer_words = _content_words(answer)
    if not answer_words:
        return 1.0
    context_words = _content_words(context)
    return len(answer_words & context_words) / len(answer_words)


def distinctive_terms(question: str) -> set[str]:
    """Question words specific enough that their absence means "not about this"."""
    return {t for t in _content_words(question) if t not in _GENERIC}


class GroundingGuardrail:
    """Blocks an answer that is unsupported by, or unrelated to, the passages."""

    name = "grounding"

    def __init__(self, *, minimum_support: float = 0.55) -> None:
        self._minimum = minimum_support

    async def check(
        self, answer: str, *, context: str, citations: int, question: str = ""
    ) -> Verdict:
        lowered = answer.lower()
        if any(hedge in lowered for hedge in _HEDGES):
            # An honest refusal is the correct output when nothing was retrieved.
            return Verdict(action=Action.ALLOW, guardrail=self.name, reason="explicit refusal")

        if citations == 0 or not context.strip():
            return Verdict(
                action=Action.BLOCK,
                guardrail=self.name,
                reason=(
                    "I could not find anything in the material you have access to that "
                    "supports an answer to that, so I am not going to give you one."
                ),
                detail={"citations": citations},
            )

        terms = distinctive_terms(question)
        if terms and not (terms & _content_words(context)):
            return Verdict(
                action=Action.BLOCK,
                guardrail=self.name,
                reason=(
                    "I found documents, but none of them are actually about what you "
                    "asked, so I am not going to answer from them. Nothing in the "
                    "material you can see covers this."
                ),
                detail={"unmatched_terms": sorted(terms)[:8]},
            )

        if not _CITATION.search(answer):
            return Verdict(
                action=Action.BLOCK,
                guardrail=self.name,
                reason="answer did not cite its sources",
                detail={"citations": citations},
            )

        ratio = support_ratio(answer, context)
        if ratio < self._minimum:
            return Verdict(
                action=Action.BLOCK,
                guardrail=self.name,
                reason=(
                    "I drafted an answer that went beyond what the documents actually "
                    "say, so I have withheld it. Ask me a narrower question, or check "
                    "the policy directly."
                ),
                detail={"support_ratio": round(ratio, 3), "minimum": self._minimum},
            )

        return Verdict(
            action=Action.ALLOW,
            guardrail=self.name,
            detail={"support_ratio": round(ratio, 3)},
        )
