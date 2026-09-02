from __future__ import annotations

import time
from threading import Lock
from typing import Iterable, List, Optional

from config import EMBEDDING_BATCH_SIZE, EMBEDDING_MODEL_NAME, EMBEDDING_OFFLINE
from logger import logger
from sentence_transformers import SentenceTransformer

from .models import Chunk, EmbeddedChunk


class EmbeddingService:
    """Lazily load and reuse the Sentence Transformers embedding model.

    Constructing this service is inexpensive. The model is loaded only on the
    first embedding operation, then retained for all subsequent operations.
    """

    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL_NAME,
        batch_size: int = EMBEDDING_BATCH_SIZE,
        offline: bool = EMBEDDING_OFFLINE,
    ):
        self.model_name = model_name
        self.batch_size = max(1, batch_size)
        self.offline = offline
        self._model: Optional[SentenceTransformer] = None
        self._status = "not_loaded"
        self._load_lock = Lock()

    @property
    def is_ready(self) -> bool:
        """Whether the model has been loaded in this process."""
        return self._model is not None

    @property
    def status(self) -> str:
        """Return the model lifecycle state without forcing a model load."""
        return self._status

    def _get_model(self) -> SentenceTransformer:
        """Load the configured model once when embedding is first requested."""
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    self._status = "loading"
                    started_at = time.perf_counter()
                    try:
                        self._model = SentenceTransformer(self.model_name, local_files_only=self.offline)
                    except Exception:
                        self._status = "failed"
                        logger.exception("Embedding model initialization failed")
                        raise
                    self._status = "ready"
                    logger.info("Embedding model loaded in %.0f ms", (time.perf_counter() - started_at) * 1000)
        return self._model

    def embed_text(self, text: str) -> List[float]:
        """Embed a single text string and return a vector."""
        if not isinstance(text, str):
            raise TypeError("text must be a string")

        if not text.strip():
            return []

        embedding = self._get_model().encode(text, convert_to_numpy=True, show_progress_bar=False)
        return embedding.tolist()

    def embed_chunks(self, chunks: Iterable[Chunk]) -> List[EmbeddedChunk]:
        """Embed a list of Chunk objects and return EmbeddedChunk results."""
        texts: List[str] = []
        chunk_list: List[Chunk] = []

        for chunk in chunks:
            if not isinstance(chunk, Chunk):
                raise TypeError("each chunk must be a Chunk object")
            if not isinstance(chunk.text, str):
                raise TypeError("chunk.text must be a string")
            texts.append(chunk.text)
            chunk_list.append(chunk)

        if not texts:
            return []

        started_at = time.perf_counter()
        embeddings = self._get_model().encode(
            texts,
            batch_size=self.batch_size,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        elapsed_seconds = time.perf_counter() - started_at
        logger.info(
            "Embedded %d chunks in %.2f s (%.1f chunks/s, batch_size=%d)",
            len(chunk_list), elapsed_seconds, len(chunk_list) / elapsed_seconds if elapsed_seconds else 0, self.batch_size,
        )
        return [
            EmbeddedChunk(chunk=chunk, embedding=vector.tolist())
            for chunk, vector in zip(chunk_list, embeddings)
        ]
