from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Union

import chromadb

from logger import logger
from config import CHROMA_COLLECTION_NAME, CHROMA_PERSIST_DIRECTORY
from .models import Chunk, RetrievedChunk, SimilaritySearchResult


class VectorStoreService:
    """Lazily connect to the persistent Chroma collection when first used."""

    def __init__(
        self,
        persist_directory: Union[str, Path] = CHROMA_PERSIST_DIRECTORY,
        collection_name: str = CHROMA_COLLECTION_NAME,
    ):
        self.persist_directory = Path(persist_directory)
        self.collection_name = collection_name
        self._client = None
        self._collection = None
        self._status = "disconnected"

    @property
    def is_connected(self) -> bool:
        """Whether the Chroma client has been initialized in this process."""
        return self._client is not None

    @property
    def status(self) -> str:
        return self._status

    @property
    def client(self):
        """Return the persistent client, creating it at first use."""
        if self._client is None:
            self.persist_directory.mkdir(parents=True, exist_ok=True)
            started_at = time.perf_counter()
            try:
                self._client = chromadb.PersistentClient(path=str(self.persist_directory))
                # This inexpensive operation validates the persisted tenant/database.
                self._client.list_collections()
                self._status = "connected"
                logger.info("Chroma persistent store connected in %.0f ms", (time.perf_counter() - started_at) * 1000)
            except Exception:
                self._status = "failed"
                logger.exception("Chroma persistent store initialization failed")
                raise
        return self._client

    @property
    def collection(self):
        """Return the configured collection, creating it at first use."""
        if self._collection is None:
            self._collection = self._get_or_create_collection(self.collection_name)
        return self._collection

    def is_reachable(self) -> bool:
        """Check Chroma connectivity without exposing implementation details."""
        try:
            self.client.list_collections()
            self._status = "connected"
            return True
        except Exception:
            self._status = "failed"
            logger.exception("Chroma health check failed")
            return False

    def _get_or_create_collection(self, collection_name: str):
        existing = [collection.name for collection in self.client.list_collections()]
        if collection_name in existing:
            return self.client.get_collection(collection_name)
        return self.client.create_collection(name=collection_name)

    def _normalize_chunk(self, chunk: Chunk) -> Dict[str, object]:
        if not isinstance(chunk, Chunk):
            raise TypeError("Each chunk must be a Chunk object.")

        chunk_id = chunk.chunk_id or str(uuid.uuid4())
        document_id = chunk.document_id or str(uuid.uuid4())

        metadata = {
            "document_id": document_id,
            "document_name": chunk.document_name,
            "page_number": chunk.page_number,
            "chunk_id": chunk_id,
            "chunk_length": chunk.chunk_length,
            "start_index": chunk.start_index,
            "source": chunk.source,
            **chunk.metadata,
        }

        safe_metadata: Dict[str, object] = {}
        for metadata_key, metadata_value in metadata.items():
            if isinstance(metadata_value, (str, int, float, bool)) or metadata_value is None:
                safe_metadata[metadata_key] = metadata_value
            elif isinstance(metadata_value, list):
                safe_metadata[metadata_key] = metadata_value
            else:
                safe_metadata[metadata_key] = json.dumps(metadata_value)

        return {
            "chunk_id": chunk_id,
            "document_id": document_id,
            "text": chunk.text,
            "metadata": safe_metadata,
        }

    def index_chunks(
        self,
        chunks: Iterable[Chunk],
        embeddings: List[List[float]],
        collection_name: Optional[str] = None,
    ) -> None:
        """Index Chunk objects and their embeddings into the persistent Chroma collection."""
        if collection_name is not None and collection_name != self.collection.name:
            self._collection = self._get_or_create_collection(collection_name)
            self.collection_name = collection_name

        chunk_list = [self._normalize_chunk(chunk) for chunk in chunks]
        if len(chunk_list) != len(embeddings):
            raise ValueError("The number of chunks must match the number of embeddings.")

        ids = [chunk["chunk_id"] for chunk in chunk_list]
        documents = [chunk["text"] for chunk in chunk_list]
        metadatas = [chunk["metadata"] for chunk in chunk_list]

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def _parse_query_result(self, result: Dict[str, object]) -> List[SimilaritySearchResult]:
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        distances = result.get("distances", [])

        if ids and isinstance(ids[0], list):
            ids = ids[0]
        if documents and isinstance(documents[0], list):
            documents = documents[0]
        if metadatas and isinstance(metadatas[0], list):
            metadatas = metadatas[0]
        if distances and isinstance(distances[0], list):
            distances = distances[0]

        results: List[SimilaritySearchResult] = []
        for index, doc in enumerate(documents):
            results.append(
                SimilaritySearchResult(
                    id=str(ids[index]) if index < len(ids) else "",
                    text=str(doc),
                    metadata=dict(metadatas[index]) if index < len(metadatas) else {},
                    distance=float(distances[index]) if index < len(distances) else None,
                )
            )

        return results

    def similarity_search(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        collection_name: Optional[str] = None,
    ) -> List[SimilaritySearchResult]:
        """Return the top matching chunks for a query embedding."""
        if collection_name is not None and collection_name != self.collection.name:
            self._collection = self._get_or_create_collection(collection_name)
            self.collection_name = collection_name

        result = self.collection.query(
            query_embeddings=query_embedding,
            n_results=n_results,
            include=["documents", "metadatas"],
        )
        return self._parse_query_result(result)

    def similarity_search_with_scores(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        collection_name: Optional[str] = None,
    ) -> List[SimilaritySearchResult]:
        """Return the top matching chunks for a query embedding, including scores."""
        if collection_name is not None and collection_name != self.collection.name:
            self._collection = self._get_or_create_collection(collection_name)
            self.collection_name = collection_name

        result = self.collection.query(
            query_embeddings=query_embedding,
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        return self._parse_query_result(result)

    def similarity_search_chunks(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        collection_name: Optional[str] = None,
    ) -> List[RetrievedChunk]:
        """Return top matching retrieved chunks for a query embedding."""
        results = self.similarity_search_with_scores(
            query_embedding=query_embedding,
            n_results=n_results,
            collection_name=collection_name,
        )
        retrieved_chunks: List[RetrievedChunk] = []
        for result in results:
            metadata = result.metadata
            retrieved_chunks.append(
                RetrievedChunk(
                    chunk=Chunk(
                        chunk_id=metadata.get("chunk_id", result.id),
                        document_id=str(metadata.get("document_id", "")),
                        document_name=str(metadata.get("document_name", "")),
                        page_number=int(metadata["page_number"]) if metadata.get("page_number") is not None else None,
                        text=result.text,
                        start_index=int(metadata["start_index"]) if metadata.get("start_index") is not None else 0,
                        chunk_length=int(metadata["chunk_length"]) if metadata.get("chunk_length") is not None else len(result.text),
                        source=str(metadata.get("source", "unknown")),
                        metadata={
                            k: v
                            for k, v in metadata.items()
                            if k
                            not in {
                                "document_id",
                                "document_name",
                                "page_number",
                                "chunk_id",
                                "chunk_length",
                                "start_index",
                                "source",
                            }
                        },
                    ),
                    distance=result.distance,
                )
            )
        return retrieved_chunks

    def index_embedded_chunks(
        self,
        embedded_chunks: Iterable["EmbeddedChunk"],
        collection_name: Optional[str] = None,
    ) -> None:
        """Index EmbeddedChunk objects into the persistent Chroma collection."""
        ids = [chunk.chunk.chunk_id for chunk in embedded_chunks]
        documents = [chunk.chunk.text for chunk in embedded_chunks]
        embeddings = [chunk.embedding for chunk in embedded_chunks]
        metadatas = [
            self._normalize_chunk(chunk.chunk)["metadata"] for chunk in embedded_chunks
        ]

        if collection_name is not None and collection_name != self.collection.name:
            self._collection = self._get_or_create_collection(collection_name)
            self.collection_name = collection_name

        started_at = time.perf_counter()
        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info("Indexed %d chunks into Chroma in %.0f ms", len(ids), (time.perf_counter() - started_at) * 1000)

    def similarity_search_with_scores(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        collection_name: Optional[str] = None,
    ) -> List[SimilaritySearchResult]:
        """Return the top matching chunks for a query embedding, including distances."""
        if collection_name is not None and collection_name != self.collection.name:
            self._collection = self._get_or_create_collection(collection_name)
            self.collection_name = collection_name

        logger.info("Querying Chroma for top %d results", n_results)
        result = self.collection.query(
            query_embeddings=query_embedding,
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        return self._parse_query_result(result)
