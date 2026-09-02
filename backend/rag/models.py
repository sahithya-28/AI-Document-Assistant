from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ChunkMetadata:
    """Shared metadata shape that should accompany every chunk."""

    document_id: str
    document_name: str
    page_number: Optional[int] = None
    chunk_id: Optional[str] = None
    chunk_length: Optional[int] = None
    start_index: Optional[int] = None
    source: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    """A standardized text chunk with document and metadata context."""

    chunk_id: str
    document_id: str
    document_name: str
    page_number: Optional[int]
    text: str
    start_index: int
    chunk_length: int
    source: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the chunk for external API responses while preserving stable field names."""
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "chunk_length": self.chunk_length,
        }


@dataclass
class EmbeddedChunk:
    """A Chunk paired with its embedding vector."""

    chunk: Chunk
    embedding: List[float]


@dataclass
class RetrievedChunk:
    """A chunk returned from similarity search with an optional distance."""

    chunk: Chunk
    distance: Optional[float] = None


@dataclass
class RetrievalResult:
    document_id: str
    document_name: str
    page_number: Optional[int]
    chunk_id: str
    text: str
    distance: Optional[float]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SimilaritySearchResult:
    """A typed similarity search result returned by the vector store."""

    id: str
    text: str
    metadata: Dict[str, Any]
    distance: Optional[float] = None
