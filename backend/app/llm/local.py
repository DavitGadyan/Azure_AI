"""A deterministic stand-in for the chat and embedding models.

This is not a toy. It exists so that the entire request path — routing, retrieval,
tool calling, guardrails, the approval gate, cost accounting and the audit trail —
can be exercised in CI and in a live demo with no Azure resources, no keys and no
network, and so that evaluation runs are reproducible rather than noisy.

What it does:

* routing — keyword scoring from :mod:`app.agents.keywords`, returned in the same
  JSON shape the deployed model is constrained to;
* tool use — asks for retrieval first, and proposes a draft when the user's request
  is a write;
* answers — extractive. It selects the passages that actually match the question and
  cites them, so a grounding guardrail that is doing its job still passes here, and a
  broken retrieval path still visibly fails here.

Embeddings are hashed bag-of-content-words vectors: stable across runs, cheap, and
discriminative enough that an unrelated question scores near zero. Hashing every word
including "what is the of" made every sentence resemble every other one, which made
the relevance floor meaningless — so function words are dropped before hashing.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import AsyncIterator, Sequence

import numpy as np

from app.agents.keywords import has_write_intent, score_agents
from app.llm.protocol import Completion, Message, ToolCall, ToolSpec, Usage
from app.textutils import content_tokens

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_PASSAGE_HEADER = re.compile(r"^\[\d+\]\s")

RETRIEVAL_TOOL = "search_corporate_knowledge"


def _estimate_tokens(text: str) -> int:
    """Roughly four characters per token — the ratio the cost model assumes."""
    return max(1, len(text) // 4)


class LocalChatModel:
    """Deterministic chat model. Same interface, no provider."""

    def __init__(self, *, deployment: str = "local-echo") -> None:
        self._deployment = deployment

    # ---- helpers -----------------------------------------------------------
    @staticmethod
    def _last_user(messages: Sequence[Message]) -> str:
        for message in reversed(messages):
            if message.role == "user":
                return message.content
        return ""

    @staticmethod
    def _tool_outputs(messages: Sequence[Message]) -> list[str]:
        return [m.content for m in messages if m.role == "tool"]

    def _routing_json(self, question: str) -> str:
        scores = score_agents(question)
        agent, confidence = max(scores.items(), key=lambda pair: pair[1])
        if confidence == 0.0:
            agent, confidence = "general", 0.0
        return json.dumps(
            {
                "agent": agent,
                "confidence": round(confidence, 3),
                "reason": (
                    f"Keyword profile of the question matches the {agent} function."
                    if confidence
                    else "No function vocabulary matched; handing to the general assistant."
                ),
            }
        )

    @staticmethod
    def _prose(context: str) -> str:
        """Drop the passage headers, which are scaffolding rather than content."""
        return "\n".join(line for line in context.splitlines() if not _PASSAGE_HEADER.match(line))

    def _answer_from_context(self, question: str, contexts: Sequence[str]) -> str:
        """Extractive answer: pick the sentences that carry the question's terms."""
        wanted = set(content_tokens(question, min_length=4))
        scored: list[tuple[float, str, int]] = []
        for index, context in enumerate(contexts, start=1):
            for sentence in _SENTENCE.split(self._prose(context)):
                sentence = sentence.strip()
                if len(sentence) < 40:
                    continue
                overlap = len(wanted & set(content_tokens(sentence)))
                if overlap:
                    scored.append((overlap / (1 + len(sentence) / 400), sentence, index))
        if not scored:
            return (
                "I could not find anything in the material you have access to that answers "
                "that. I have not guessed, because an invented answer to a policy question "
                "is worse than no answer."
            )
        scored.sort(key=lambda triple: triple[0], reverse=True)
        chosen = scored[:3]
        lines = [f"{' '.join(sentence.split())} [{index}]" for _, sentence, index in chosen]
        return " ".join(lines)

    # ---- interface ---------------------------------------------------------
    async def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[ToolSpec] = (),
        temperature: float = 0.2,
        max_tokens: int | None = None,
        deployment: str | None = None,
        response_format: dict[str, object] | None = None,
    ) -> Completion:
        question = self._last_user(messages)
        prompt_tokens = sum(_estimate_tokens(m.content) for m in messages)

        # Structured output — the router constrains the deployed model the same way.
        if response_format and "json" in str(response_format.get("type", "")):
            content = self._routing_json(question)
            return Completion(
                content=content,
                usage=Usage(prompt_tokens, _estimate_tokens(content)),
                model=deployment or self._deployment,
            )

        tool_names = {t.name for t in tools}
        outputs = self._tool_outputs(messages)

        if tool_names and not outputs and RETRIEVAL_TOOL in tool_names:
            call = ToolCall(
                id=f"call-{hashlib.sha256(question.encode()).hexdigest()[:8]}",
                name=RETRIEVAL_TOOL,
                arguments_json=json.dumps({"query": question}),
            )
            return Completion(
                content="",
                tool_calls=(call,),
                usage=Usage(prompt_tokens, 12),
                model=deployment or self._deployment,
                finish_reason="tool_calls",
            )

        write_tools = sorted(n for n in tool_names if n.startswith(("draft_", "propose_")))
        already_drafted = any("proposed" in output.lower() for output in outputs)
        if write_tools and has_write_intent(question) and not already_drafted:
            call = ToolCall(
                id=f"call-{hashlib.sha256((question + 'w').encode()).hexdigest()[:8]}",
                name=write_tools[0],
                arguments_json=json.dumps(
                    {
                        "subject": question[:80],
                        "body": self._answer_from_context(question, outputs),
                        "to": ["manager"],
                    }
                ),
            )
            return Completion(
                content="",
                tool_calls=(call,),
                usage=Usage(prompt_tokens, 20),
                model=deployment or self._deployment,
                finish_reason="tool_calls",
            )

        answer = self._answer_from_context(question, outputs)
        return Completion(
            content=answer,
            usage=Usage(prompt_tokens, _estimate_tokens(answer)),
            model=deployment or self._deployment,
        )

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        deployment: str | None = None,
    ) -> AsyncIterator[str]:
        completion = await self.complete(messages, deployment=deployment)
        for word in completion.content.split(" "):
            yield word + " "


class LocalEmbeddingModel:
    """Hashed bag-of-words embeddings. Deterministic, offline, dependency-free."""

    def __init__(self, dimensions: int = 1024) -> None:
        # 1024 buckets rather than 256: with a small vector, unrelated words collide
        # often enough that "what is the capital of Mongolia" scored 0.30 against the
        # data-protection standard. Collisions are what a hashed embedding trades for
        # having no model, so the trade has to be sized deliberately.
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _vector(self, text: str) -> list[float]:
        vector = np.zeros(self._dimensions, dtype=np.float32)
        for token in content_tokens(text):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            bucket = int.from_bytes(digest, "big") % self._dimensions
            vector[bucket] += 1.0
        norm = float(np.linalg.norm(vector))
        if norm:
            vector /= norm
        return [float(value) for value in vector]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]
