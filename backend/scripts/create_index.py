"""Create or update the Azure AI Search index.

The schema lives here rather than in the portal so it is reviewable in a pull request
and identical in every environment. Run after ``azd up`` and whenever the schema
changes:

    APP_ENV=azure python -m scripts.create_index

The two fields that matter most are ``acl_group_ids`` — filterable, because the whole
permission model is an OData filter over it — and ``embedding``, whose dimensions must
match the deployed embedding model or every query fails at search time rather than at
deploy time.
"""

from __future__ import annotations

import asyncio
import sys

from app.config import get_settings
from app.observability.logging import configure_logging, get_logger

logger = get_logger(__name__)


def build_index(name: str, dimensions: int) -> object:
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration,
        SearchableField,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SemanticConfiguration,
        SemanticField,
        SemanticPrioritizedFields,
        SemanticSearch,
        SimpleField,
        VectorSearch,
        VectorSearchProfile,
    )

    return SearchIndex(
        name=name,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="document_id", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="document_name", type=SearchFieldDataType.String),
            SimpleField(name="web_url", type=SearchFieldDataType.String),
            SimpleField(name="site_id", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="text", type=SearchFieldDataType.String),
            SearchableField(name="heading_path", type=SearchFieldDataType.String),
            SimpleField(name="ordinal", type=SearchFieldDataType.Int32),
            SimpleField(
                name="last_modified",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
            ),
            # Filterable is the load-bearing word here. Without it the permission
            # filter cannot be applied at the index and would have to happen after
            # retrieval — which is the thing the design exists to avoid.
            SearchField(
                name="acl_group_ids",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                filterable=True,
                searchable=False,
            ),
            SimpleField(name="sensitivity", type=SearchFieldDataType.String, filterable=True),
            SearchField(
                name="embedding",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=dimensions,
                vector_search_profile_name="default-profile",
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="default-hnsw")],
            profiles=[
                VectorSearchProfile(
                    name="default-profile", algorithm_configuration_name="default-hnsw"
                )
            ],
        ),
        semantic_search=SemanticSearch(
            configurations=[
                SemanticConfiguration(
                    name="default",
                    prioritized_fields=SemanticPrioritizedFields(
                        title_field=SemanticField(field_name="document_name"),
                        content_fields=[SemanticField(field_name="text")],
                        keywords_fields=[SemanticField(field_name="heading_path")],
                    ),
                )
            ]
        ),
    )


async def main() -> int:
    configure_logging("INFO", json_output=False)
    settings = get_settings()
    if settings.is_local:
        print("APP_ENV=local uses the SQLite index; nothing to create.")
        return 0

    from azure.identity.aio import DefaultAzureCredential
    from azure.search.documents.indexes.aio import SearchIndexClient

    credential = DefaultAzureCredential()
    client = SearchIndexClient(endpoint=str(settings.search_endpoint), credential=credential)
    try:
        index = build_index(settings.search_index_name, settings.embedding_dimensions)
        await client.create_or_update_index(index)  # type: ignore[arg-type]
        logger.info(
            "index.ready",
            name=settings.search_index_name,
            dimensions=settings.embedding_dimensions,
        )
    finally:
        await client.close()
        await credential.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
