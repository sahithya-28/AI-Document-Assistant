"""Unified MCP source indexing that reuses the existing embedding/vector pipeline."""

from __future__ import annotations

import uuid
from hashlib import sha256
from pathlib import Path
from typing import Dict, List, Optional

from logger import logger
from rag.chunker import ChunkConfig, ChunkService
from rag.embeddings import EmbeddingService
from rag.models import Chunk
from rag.vector_store import VectorStoreService
from services.project_ingestion import ProjectFile


class MCPService:
    """Transform normalized MCP files into ordinary chunks and index them."""

    def __init__(self, embedding_service: EmbeddingService, vector_store: VectorStoreService) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.chunk_service = ChunkService(ChunkConfig())

    def index_files(
        self,
        files: List[ProjectFile],
        source_type: str,
        source_name: str,
        extra_metadata: Optional[Dict[str, str]] = None,
    ) -> int:
        """Index MCP files through the existing embedding and vector services."""
        document_id = str(uuid.uuid4())
        chunks: List[Chunk] = []
        for project_file in files:
            path_key = sha256(project_file.relative_path.encode("utf-8")).hexdigest()[:12]
            for chunk in self.chunk_service.chunk_text(project_file.text):
                start_line = project_file.text.count("\n", 0, chunk.start_index) + 1
                end_line = project_file.text.count("\n", 0, chunk.start_index + chunk.chunk_length) + 1
                metadata: Dict[str, object] = {
                    "source_type": source_type,
                    "file_path": project_file.relative_path,
                    "language": project_file.language,
                    "start_line": start_line,
                    "end_line": end_line,
                    **(extra_metadata or {}),
                }
                if source_type == "filesystem":
                    metadata["absolute_path"] = str(Path(source_name) / project_file.relative_path)
                    metadata["relative_path"] = project_file.relative_path
                chunks.append(Chunk(
                    chunk_id=f"{document_id}-{path_key}-{chunk.chunk_id}", document_id=document_id,
                    document_name=Path(project_file.relative_path).name, page_number=None,
                    text=chunk.text, start_index=chunk.start_index, chunk_length=chunk.chunk_length,
                    source=source_name, metadata=metadata,
                ))
        if not chunks:
            return 0
        logger.info("MCP %s source produced %d chunks; embedding and indexing started", source_type, len(chunks))
        self.vector_store.index_embedded_chunks(self.embedding_service.embed_chunks(chunks))
        logger.info("MCP %s indexing completed: %d chunks", source_type, len(chunks))
        return len(chunks)
