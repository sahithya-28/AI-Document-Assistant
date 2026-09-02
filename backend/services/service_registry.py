"""Process-wide lazy service accessors for the backend lifecycle."""

from __future__ import annotations

from functools import lru_cache

from rag.embeddings import EmbeddingService
from rag.prompt_builder import PromptBuilder
from rag.retriever import RetrieverService
from rag.vector_store import VectorStoreService
from services.gemini_service import GeminiService
from services.conversation_memory import ConversationMemoryService
from mcp_sources.mcp_service import MCPService


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """Return the shared, lazily loading embedding service."""
    return EmbeddingService()


@lru_cache(maxsize=1)
def get_vector_store_service() -> VectorStoreService:
    """Return the shared, lazily connecting Chroma service."""
    return VectorStoreService()


@lru_cache(maxsize=1)
def get_retriever_service() -> RetrieverService:
    """Return the shared retriever using the shared embedding and vector services."""
    return RetrieverService(
        embedding_service=get_embedding_service(),
        vector_store_service=get_vector_store_service(),
    )


@lru_cache(maxsize=1)
def get_prompt_builder() -> PromptBuilder:
    """Return the shared stateless prompt builder."""
    return PromptBuilder()


@lru_cache(maxsize=1)
def get_gemini_service() -> GeminiService:
    """Return the shared Gemini service; its SDK client is also lazy."""
    return GeminiService()


@lru_cache(maxsize=1)
def get_conversation_memory_service() -> ConversationMemoryService:
    """Return the process-wide ephemeral conversation memory service."""
    return ConversationMemoryService()


@lru_cache(maxsize=1)
def get_mcp_service() -> MCPService:
    """Return the shared MCP indexer using existing embedding/vector services."""
    return MCPService(get_embedding_service(), get_vector_store_service())
