from dataclasses import dataclass
from typing import List, Optional

from config import CHUNK_SIZE, CHUNK_OVERLAP, CHUNK_SEPARATOR
from .models import Chunk

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except Exception:
    from langchain.text_splitter import RecursiveCharacterTextSplitter


@dataclass
class ChunkConfig:
    chunk_size: int = CHUNK_SIZE
    chunk_overlap: int = CHUNK_OVERLAP
    separator: str = CHUNK_SEPARATOR

    def validate(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be > 0")
        if self.chunk_overlap < 0:
            raise ValueError("chunk_overlap must be >= 0")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")


class ChunkService:
    def __init__(self, config: Optional[ChunkConfig] = None):
        self.config = config or ChunkConfig()

    def chunk_text(self, text: str, config: Optional[ChunkConfig] = None) -> List[Chunk]:
        """Split text into overlapping chunks using LangChain's RecursiveCharacterTextSplitter."""
        config = config or self.config
        config.validate()

        if not isinstance(text, str):
            raise TypeError("text must be a string")
        if not text.strip():
            return []

        separators = [config.separator, "\n\n", "\n", " ", ""]
        splitter = RecursiveCharacterTextSplitter(
            separators=separators,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
            length_function=len,
        )
        split_texts = splitter.split_text(text)

        chunks: List[Chunk] = []
        search_start = 0
        for index, chunk_text in enumerate(split_texts):
            start_index = text.find(chunk_text, search_start)
            if start_index == -1:
                start_index = search_start

            chunks.append(
                Chunk(
                    chunk_id=str(index + 1),
                    document_id="",
                    document_name="",
                    page_number=None,
                    text=chunk_text,
                    start_index=start_index,
                    chunk_length=len(chunk_text),
                    source="unknown",
                    metadata={},
                )
            )
            search_start = start_index + len(chunk_text)

        return chunks


def chunk_text(text: str, config: Optional[ChunkConfig] = None) -> List[Chunk]:
    """Convenience wrapper for using ChunkService directly."""
    return ChunkService(config).chunk_text(text)
