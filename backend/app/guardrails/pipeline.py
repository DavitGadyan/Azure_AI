"""The guardrail pipeline, assembled once and applied consistently.

Order matters and is fixed here rather than at each call site: injection first
(cheapest, and a blocked request should not be embedded or retrieved), then PII, then
— after generation — grounding. Every verdict is returned so the orchestrator can
record it, which is what makes "how often do the guardrails trip, and on what" a
question the operations dashboard can answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.guardrails.grounding import GroundingGuardrail
from app.guardrails.injection import InjectionGuardrail, RetrievedContentGuardrail
from app.guardrails.pii import PiiGuardrail
from app.guardrails.protocol import Action, Verdict
from app.observability.logging import get_logger
from app.rag.protocol import RetrievedChunk

logger = get_logger(__name__)


@dataclass(slots=True)
class GuardrailOutcome:
    text: str
    verdicts: list[Verdict] = field(default_factory=list)
    blocked_by: Verdict | None = None

    @property
    def blocked(self) -> bool:
        return self.blocked_by is not None


class GuardrailPipeline:
    def __init__(
        self,
        *,
        minimum_support: float = 0.55,
        content_safety: object | None = None,
    ) -> None:
        self._injection = InjectionGuardrail()
        self._pii = PiiGuardrail()
        self._retrieved = RetrievedContentGuardrail()
        self._grounding = GroundingGuardrail(minimum_support=minimum_support)
        self._content_safety = content_safety

    async def check_input(self, text: str) -> GuardrailOutcome:
        outcome = GuardrailOutcome(text=text)
        for guardrail in (self._injection, self._pii):
            verdict = await guardrail.check(outcome.text)
            outcome.verdicts.append(verdict)
            if verdict.action is Action.BLOCK:
                outcome.blocked_by = verdict
                logger.warning("guardrail.blocked", guardrail=verdict.guardrail)
                return outcome
            if verdict.action is Action.REDACT and verdict.text is not None:
                # The redacted form is what gets logged; the model still sees the
                # original, because redacting the user's own question would make the
                # answer wrong.
                outcome.verdicts[-1] = verdict
        if self._content_safety is not None:  # pragma: no cover - azure-only path
            verdict = await self._content_safety.check(outcome.text)  # type: ignore[attr-defined]
            outcome.verdicts.append(verdict)
            if verdict.action is Action.BLOCK:
                outcome.blocked_by = verdict
        return outcome

    async def filter_retrieved(
        self, chunks: list[RetrievedChunk]
    ) -> tuple[list[RetrievedChunk], list[Verdict]]:
        kept: list[RetrievedChunk] = []
        verdicts: list[Verdict] = []
        for retrieved in chunks:
            verdict = await self._retrieved.check(retrieved.chunk.text)
            if verdict.action is Action.BLOCK:
                verdicts.append(verdict)
                logger.warning(
                    "guardrail.quarantined_passage",
                    document_id=retrieved.chunk.document_id,
                    patterns=verdict.detail.get("patterns"),
                )
                continue
            kept.append(retrieved)
        return kept, verdicts

    async def check_output(
        self, answer: str, *, context: str, citations: int, question: str = ""
    ) -> GuardrailOutcome:
        outcome = GuardrailOutcome(text=answer)
        verdict = await self._grounding.check(
            answer, context=context, citations=citations, question=question
        )
        outcome.verdicts.append(verdict)
        if verdict.action is Action.BLOCK:
            outcome.blocked_by = verdict
            outcome.text = verdict.reason
        return outcome
