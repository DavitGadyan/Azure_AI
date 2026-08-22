"""Azure AI Search index with an ACL pre-filter.

The filter is an OData expression evaluated by the search service, so forbidden
documents are excluded before scoring — they are never ranked, never paged, never
returned to this process. That ordering is the whole point: post-filtering means the
service has already seen and shipped the content.

Index definition lives in ``infra/modules/search.bicep`` and is created by
``scripts/create_index.py`` so the schema is versioned rather than hand-made in the
portal.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.config import Settings
from app.rag.protocol import Chunk, RetrievedChunk


def acl_filter(allowed_group_ids: frozenset[str]) -> str:
    """OData filter restricting results to the caller's Entra groups."""
    if not allowed_group_ids:
        # Fail closed. An empty filter would match everything.
        return "acl_group_ids/any(g: g eq '__none__')"
    quoted = ",".join(sorted(gid.replace("'", "''") for gid in allowed_group_ids))
    return f"acl_group_ids/any(g: search.in(g, '{quoted}', ','))"


class AzureSearchIndex:
    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client or self._build_client(settings)

    @staticmethod
    def _build_client(settings: Settings) -> Any:
        from azure.identity.aio import DefaultAzureCredential
        from azure.search.documents.aio import SearchClient

        return SearchClient(
            endpoint=str(settings.search_endpoint),
            index_name=settings.search_index_name,
            credential=DefaultAzureCredential(),
        )

    async def upsert(self, chunks: list[Chunk]) -> int:
        documents = [
            {
                "id": chunk.id,
                "document_id": chunk.document_id,
                "document_name": chunk.document_name,
                "web_url": chunk.web_url,
                "site_id": chunk.site_id,
                "text": chunk.text,
                "heading_path": chunk.heading_path,
                "ordinal": chunk.ordinal,
                "last_modified": (chunk.last_modified.isoformat() if chunk.last_modified else None),
                "acl_group_ids": list(chunk.acl_group_ids),
                "sensitivity": chunk.sensitivity,
                "embedding": chunk.embedding,
            }
            for chunk in chunks
        ]
        if not documents:
            return 0
        await self._client.merge_or_upload_documents(documents=documents)
        return len(documents)

    async def search(
        self,
        *,
        query: str,
        embedding: list[float],
        allowed_group_ids: frozenset[str],
        top_k: int,
        candidate_k: int,
    ) -> list[RetrievedChunk]:
        from azure.search.documents.models import VectorizedQuery

        vector_query = VectorizedQuery(
            vector=embedding, k_nearest_neighbors=candidate_k, fields="embedding"
        )
        results = await self._client.search(
            search_text=query,
            vector_queries=[vector_query],
            filter=acl_filter(allowed_group_ids),
            query_type="semantic",
            semantic_configuration_name="default",
            top=top_k,
            select=[
                "id",
                "document_id",
                "document_name",
                "web_url",
                "site_id",
                "text",
                "heading_path",
                "ordinal",
                "last_modified",
                "acl_group_ids",
                "sensitivity",
            ],
        )

        retrieved: list[RetrievedChunk] = []
        async for result in results:
            retrieved.append(
                RetrievedChunk(
                    chunk=Chunk(
                        id=result["id"],
                        document_id=result["document_id"],
                        document_name=result["document_name"],
                        web_url=result["web_url"],
                        site_id=result["site_id"],
                        text=result["text"],
                        heading_path=result.get("heading_path", ""),
                        ordinal=result.get("ordinal", 0),
                        last_modified=(
                            datetime.fromisoformat(result["last_modified"])
                            if result.get("last_modified")
                            else None
                        ),
                        acl_group_ids=tuple(result.get("acl_group_ids") or ()),
                        sensitivity=result.get("sensitivity", "internal"),
                    ),
                    score=float(result.get("@search.reranker_score") or result["@search.score"]),
                    vector_score=float(result["@search.score"]),
                )
            )
        return retrieved

    async def delete_document(self, document_id: str) -> int:
        results = await self._client.search(
            search_text="*", filter=f"document_id eq '{document_id}'", select=["id"]
        )
        ids = [{"id": r["id"]} async for r in results]
        if ids:
            await self._client.delete_documents(documents=ids)
        return len(ids)

    async def count(self) -> int:
        return int(await self._client.get_document_count())

    async def close(self) -> None:
        await self._client.close()
