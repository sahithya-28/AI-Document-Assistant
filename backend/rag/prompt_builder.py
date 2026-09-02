from __future__ import annotations

from typing import Iterable, List, Optional

from config import PROMPT_MAX_RETRIEVED_CHUNKS, PROMPT_MAX_LENGTH, PROMPT_MAX_SIZE
from logger import logger
from .models import RetrievedChunk
from .prompt_templates import (
    PROMPT_CONTEXT_BLOCK,
    PROMPT_CONTEXT_HEADER,
    PROMPT_CONVERSATION_BLOCK,
    PROMPT_CONVERSATION_HEADER,
    PROMPT_QUESTION_HEADER,
    PROMPT_RESPONSE_INSTRUCTIONS,
    PROMPT_SYSTEM_INSTRUCTIONS,
    PROMPT_TEMPLATE,
)


class PromptBuilder:
    """Builds grounded prompts from user questions and retrieved chunks.

    The PromptBuilder is independent of any specific LLM. It accepts a
    user question and a collection of retrieved chunks, then formats a
    grounded prompt string using dynamically detected metadata fields.

    The prompt builder is source-agnostic and does not assume PDF,
    Markdown, source code, or any other document type.

    Attributes:
        max_retrieved_chunks: Maximum number of retrieved chunks to include.
        max_length: Maximum number of characters allowed for the prompt.
        max_size: Maximum prompt size in bytes.
    """

    def __init__(
        self,
        max_retrieved_chunks: int = PROMPT_MAX_RETRIEVED_CHUNKS,
        max_length: int = PROMPT_MAX_LENGTH,
        max_size: int = PROMPT_MAX_SIZE,
    ) -> None:
        self.max_retrieved_chunks = max_retrieved_chunks
        self.max_length = max_length
        self.max_size = max_size

    def build_prompt(self, question: str, retrieved_chunks: Iterable[RetrievedChunk], conversation_history: Optional[Iterable[object]] = None) -> str:
        """Construct a grounded prompt from a question and retrieved chunks.

        Args:
            question: The user question to answer.
            retrieved_chunks: Retrieved chunks from the retriever.
            conversation_history: Recent session messages, placed before the current question.

        Returns:
            A prompt string ready to be consumed by an LLM.

        Raises:
            ValueError: If the question is empty.
        """
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")

        chunk_list: List[RetrievedChunk] = list(retrieved_chunks)
        chunk_count = min(len(chunk_list), self.max_retrieved_chunks)
        logger.info(
            "Building prompt for question with %d retrieved chunks (cap %d)",
            len(chunk_list),
            self.max_retrieved_chunks,
        )

        selected_chunks = chunk_list[:chunk_count]
        context_blocks = self._format_context_blocks(selected_chunks)
        conversation_block = self._format_conversation_history(conversation_history or [])

        prompt = PROMPT_TEMPLATE.format(
            system_instructions=PROMPT_SYSTEM_INSTRUCTIONS,
            context_header=PROMPT_CONTEXT_HEADER,
            context_blocks=context_blocks,
            conversation_history=conversation_block,
            question_header=PROMPT_QUESTION_HEADER.format(question=question.strip()),
            response_instructions=PROMPT_RESPONSE_INSTRUCTIONS,
        )

        prompt_size = len(prompt)
        prompt_bytes = len(prompt.encode("utf-8"))
        logger.info(
            "Generated prompt size: %d chars, %d bytes",
            prompt_size,
            prompt_bytes,
        )

        if prompt_size > self.max_length or prompt_bytes > self.max_size:
            raise ValueError(
                "Generated prompt exceeds configured maximum size or length."
            )

        return prompt

    def _format_conversation_history(self, messages: Iterable[object]) -> str:
        """Format bounded memory without making PromptBuilder depend on its service."""
        formatted: List[str] = []
        for message in messages:
            role = getattr(message, "role", None)
            content = getattr(message, "message", None)
            if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
                formatted.append(PROMPT_CONVERSATION_BLOCK.format(role=role.capitalize(), message=content.strip()))
        return f"{PROMPT_CONVERSATION_HEADER}{''.join(formatted)}\n" if formatted else ""

    def _format_context_blocks(self, chunks: List[RetrievedChunk]) -> str:
        formatted_blocks: List[str] = []
        for chunk in chunks:
            context_fields = self._format_chunk_fields(chunk)
            formatted_blocks.append(
                PROMPT_CONTEXT_BLOCK.format(
                    context_fields=context_fields,
                    text=chunk.chunk.text,
                )
            )
        return "".join(formatted_blocks)

    def _format_chunk_fields(self, chunk: RetrievedChunk) -> str:
        lines: List[str] = []
        base_metadata = {
            "Source": chunk.chunk.document_name,
            "Page": chunk.chunk.page_number,
            "Chunk ID": chunk.chunk.chunk_id,
            "Source Path": chunk.chunk.source,
            "Start Index": chunk.chunk.start_index,
            "Chunk Length": chunk.chunk.chunk_length,
        }

        for label, value in base_metadata.items():
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            lines.append(f"{label}:\n{value}\n")

        if isinstance(chunk.chunk.metadata, dict):
            for key in sorted(chunk.chunk.metadata):
                value = chunk.chunk.metadata[key]
                if value is None:
                    continue
                if isinstance(value, str) and not value.strip():
                    continue
                lines.append(f"{key}:\n{value}\n")

        if not lines:
            return ""

        return "".join(lines)
