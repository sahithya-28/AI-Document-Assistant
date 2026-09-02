from __future__ import annotations

import time
from typing import List, Optional

from config import TOP_K_DEFAULT
from logger import logger
from .embeddings import EmbeddingService
from .models import RetrievedChunk
from .vector_store import VectorStoreService


class RetrieverService:
    """Retrieve top-matching chunks from the vector store for a query."""

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store_service: Optional[VectorStoreService] = None,
        top_k: int = TOP_K_DEFAULT,
    ):
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_store_service = vector_store_service or VectorStoreService()
        self.top_k = top_k

    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[RetrievedChunk]:
        """Return top-matching retrieved chunks for a query string."""
        if not isinstance(query, str):
            raise TypeError("query must be a string")

        query = query.strip()
        if not query:
            logger.warning("Empty query received for retrieval")
            return []

        effective_top_k = top_k if top_k is not None else self.top_k
        started_at = time.perf_counter()
        query_embedding = self.embedding_service.embed_text(query)
        if not query_embedding:
            logger.warning("Failed to produce embedding for retrieval request")
            return []

        retrieved = self.vector_store_service.similarity_search_chunks(
            query_embedding=query_embedding,
            n_results=effective_top_k,
        )

        logger.info(
            "Retrieved %d chunks with top_k=%d in %.0f ms",
            len(retrieved),
            effective_top_k,
            (time.perf_counter() - started_at) * 1000,
        )
        return retrieved
