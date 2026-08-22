"""Permission-aware retrieval.

Three independent layers, because the confidentiality guarantee is the one thing in
this system that must not depend on a single piece of code being right:

1. **Pre-filter.** The index is asked only for chunks whose ACL intersects the
   caller's Entra groups. Forbidden content is never scored or returned.
2. **Post-check.** Whatever comes back is re-checked in this process. A violation
   raises :class:`PermissionLeak`, is logged as a security event and fails the
   request — it is never quietly dropped, because a silent drop hides a broken filter
   until the day it matters.
3. **Late bind.** Before a passage is shown, the source item is re-resolved through
   Microsoft Graph as the user. If their access was revoked after indexing, Graph
   returns nothing and the passage is dropped. This is what keeps a stale index from
   outliving a permission change.

The cost of layer 3 is one Graph call per cited document. That is paid only for
documents that survive ranking, and it is the difference between "we filter" and
"Microsoft 365 confirms, per request, per document".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.auth.principal import CallerPrincipal
from app.config import Settings
from app.integrations.graph.protocol import GraphClient, GraphError
from app.llm.protocol import EmbeddingModel
from app.observability.logging import get_logger
from app.rag.citations import Citation, build_citations, format_context
from app.rag.protocol import RetrievedChunk, VectorIndex

logger = get_logger(__name__)


class PermissionLeak(Exception):
    """The index returned something the caller is not entitled to. Always fatal."""


@dataclass(slots=True)
class RetrievalResult:
    chunks: list[RetrievedChunk] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    context: str = ""
    dropped_by_late_bind: int = 0
    considered: int = 0

    @property
    def empty(self) -> bool:
        return not self.chunks


class PermissionAwareRetriever:
    def __init__(
        self,
        settings: Settings,
        index: VectorIndex,
        embeddings: EmbeddingModel,
        graph: GraphClient,
        *,
        late_bind: bool = True,
    ) -> None:
        self._settings = settings
        self._index = index
        self._embeddings = embeddings
        self._graph = graph
        self._late_bind = late_bind

    async def retrieve(
        self, principal: CallerPrincipal, query: str, *, top_k: int | None = None
    ) -> RetrievalResult:
        if not principal.group_ids:
            logger.warning("retrieval.no_groups", oid=principal.oid)
            return RetrievalResult()

        vectors = await self._embeddings.embed([query])
        embedding = vectors[0] if vectors else []

        # Layer 1 — the index applies the ACL filter.
        candidates = await self._index.search(
            query=query,
            embedding=embedding,
            allowed_group_ids=principal.group_ids,
            top_k=top_k or self._settings.retrieval_top_k,
            candidate_k=self._settings.retrieval_candidate_k,
        )

        # A weak match is not an answer. Dropping it here means the grounding
        # guardrail sees an empty context and the assistant says so, instead of
        # summarising whichever document was least unrelated.
        floor = self._settings.retrieval_min_score
        candidates = [c for c in candidates if c.score >= floor]

        # Layer 2 — verify what came back, in this process.
        for retrieved in candidates:
            acl = set(retrieved.chunk.acl_group_ids)
            if not acl & principal.group_ids:
                logger.error(
                    "security.permission_leak",
                    chunk_id=retrieved.chunk.id,
                    document_id=retrieved.chunk.document_id,
                    oid=principal.oid,
                )
                raise PermissionLeak(
                    f"index returned chunk {retrieved.chunk.id} outside the caller's ACL"
                )

        # Layer 3 — ask Microsoft 365 again, as the user, for each source document.
        surviving = candidates
        dropped = 0
        if self._late_bind:
            surviving = []
            verified: dict[str, bool] = {}
            for retrieved in candidates:
                document_id = retrieved.chunk.document_id
                if document_id not in verified:
                    verified[document_id] = await self._still_readable(principal, document_id)
                if verified[document_id]:
                    surviving.append(retrieved)
                else:
                    dropped += 1
                    logger.info(
                        "retrieval.late_bind_drop",
                        document_id=document_id,
                        oid=principal.oid,
                    )

        citations = build_citations(surviving)
        return RetrievalResult(
            chunks=surviving,
            citations=citations,
            context=format_context(surviving, citations),
            dropped_by_late_bind=dropped,
            considered=len(candidates),
        )

    async def _still_readable(self, principal: CallerPrincipal, document_id: str) -> bool:
        try:
            item = await self._graph.get_item(principal.raw_token, document_id)
        except GraphError as exc:
            # Fail closed: if we cannot confirm the caller may still read it, we do
            # not show it. A missing answer is recoverable; a disclosure is not.
            logger.warning("retrieval.late_bind_error", document_id=document_id, error=str(exc))
            return False
        return item is not None
