"""Azure OpenAI, authenticated with Entra ID rather than an API key.

The managed identity is granted "Cognitive Services OpenAI User" on the resource, so
there is no key to store, rotate or leak — which is what the Terms of Reference mean
by secrets not being embedded in code or configuration.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from app.config import Settings
from app.llm.protocol import (
    ChatModel,
    Completion,
    Message,
    ModelError,
    ToolCall,
    ToolSpec,
    Usage,
)
from app.observability.logging import get_logger

logger = get_logger(__name__)


def _build_client(settings: Settings) -> Any:
    from azure.identity import DefaultAzureCredential, get_bearer_token_provider
    from openai import AsyncAzureOpenAI

    token_provider = get_bearer_token_provider(
        DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
    )
    return AsyncAzureOpenAI(
        azure_endpoint=str(settings.azure_openai_endpoint),
        api_version=settings.azure_openai_api_version,
        azure_ad_token_provider=token_provider,
        max_retries=3,
    )


class AzureOpenAIChatModel(ChatModel):
    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client or _build_client(settings)

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[ToolSpec] = (),
        temperature: float = 0.2,
        max_tokens: int | None = None,
        deployment: str | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> Completion:
        model = deployment or self._settings.chat_deployment
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": [m.as_payload() for m in messages],
            "temperature": temperature,
        }
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = [t.as_payload() for t in tools]
            kwargs["tool_choice"] = "auto"
        if response_format:
            kwargs["response_format"] = response_format

        try:
            response = await self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            logger.error("llm.call_failed", model=model, error=type(exc).__name__)
            raise ModelError(f"Azure OpenAI call failed: {type(exc).__name__}") from exc

        choice = response.choices[0]
        calls = tuple(
            ToolCall(id=c.id, name=c.function.name, arguments_json=c.function.arguments)
            for c in (choice.message.tool_calls or [])
        )
        usage = response.usage
        return Completion(
            content=choice.message.content or "",
            tool_calls=calls,
            usage=Usage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            ),
            model=model,
            finish_reason=choice.finish_reason or "stop",
        )

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        deployment: str | None = None,
    ) -> AsyncIterator[str]:
        model = deployment or self._settings.chat_deployment
        try:
            stream = await self._client.chat.completions.create(
                model=model,
                messages=[m.as_payload() for m in messages],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
        except Exception as exc:
            raise ModelError(f"Azure OpenAI stream failed: {type(exc).__name__}") from exc

        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield str(delta.content)


class AzureOpenAIEmbeddingModel:
    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client or _build_client(settings)

    @property
    def dimensions(self) -> int:
        return self._settings.embedding_dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = await self._client.embeddings.create(
                model=self._settings.embedding_deployment,
                input=list(texts),
                dimensions=self._settings.embedding_dimensions,
            )
        except Exception as exc:
            raise ModelError(f"Azure OpenAI embedding failed: {type(exc).__name__}") from exc
        return [list(item.embedding) for item in response.data]
