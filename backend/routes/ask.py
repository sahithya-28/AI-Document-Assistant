"""Grounded question-answering endpoint for the existing RAG pipeline."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from logger import logger
from services.service_registry import (
    get_conversation_memory_service,
    get_gemini_service,
    get_prompt_builder,
    get_retriever_service,
)
from services.gemini_service import (
    GeminiConfigurationError,
    GeminiAuthenticationError,
    GeminiQuotaError,
    GeminiResponseError,
    GeminiService,
    GeminiServiceError,
    GeminiTimeoutError,
)

router = APIRouter()

NO_RELEVANT_INFORMATION = "I couldn't find relevant information in the uploaded documents."


def _source_for(retrieved_chunk: Any) -> Dict[str, Optional[Any]]:
    """Create a source-agnostic citation from retrieved chunk metadata."""
    chunk = retrieved_chunk.chunk
    metadata = chunk.metadata if isinstance(chunk.metadata, dict) else {}
    return {
        "source": chunk.document_name,
        "page_number": chunk.page_number,
        "chunk_id": chunk.chunk_id,
        "file_path": metadata.get("file_path"),
        "language": metadata.get("language"),
        "start_line": metadata.get("start_line"),
        "end_line": metadata.get("end_line"),
        "absolute_path": metadata.get("absolute_path"),
        "relative_path": metadata.get("relative_path"),
        "repository": metadata.get("repository"),
        "branch": metadata.get("branch"),
    }


@router.post("/ask", response_class=JSONResponse)
def ask_question(payload: Dict[str, object]) -> JSONResponse:
    """Answer a question using only retrieved chunks and PromptBuilder output.

    Args:
        payload: JSON object with a non-empty ``question`` string.

    Returns:
        A grounded answer and citations from retrieved chunk metadata.

    Raises:
        HTTPException: For malformed input, RAG failures, or Gemini failures.
    """
    request_started_at = time.perf_counter()
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise HTTPException(status_code=400, detail="`question` is required and must be a non-empty string.")
    question = question.strip()
    requested_session_id = payload.get("session_id")
    if requested_session_id is not None and (not isinstance(requested_session_id, str) or not requested_session_id.strip()):
        raise HTTPException(status_code=400, detail="`session_id` must be a non-empty string when provided.")
    memory = get_conversation_memory_service()
    session_id = memory.get_or_create_session(requested_session_id.strip() if isinstance(requested_session_id, str) else None)
    history = memory.recent_messages(session_id)
    logger.info("Received /ask request")

    try:
        retrieved_chunks = get_retriever_service().retrieve(question)
    except Exception as exc:
        logger.exception("Retrieval failed for /ask request")
        raise HTTPException(status_code=500, detail="Unable to retrieve document context.") from exc

    logger.info("Retrieved %d chunks for /ask request", len(retrieved_chunks))
    if not retrieved_chunks:
        memory.append_exchange(session_id, question, NO_RELEVANT_INFORMATION)
        logger.info("/ask request completed in %.0f ms", (time.perf_counter() - request_started_at) * 1000)
        return JSONResponse(
            {"status": "success", "session_id": session_id, "question": question, "answer": NO_RELEVANT_INFORMATION, "sources": []}
        )

    try:
        prompt = get_prompt_builder().build_prompt(question, retrieved_chunks, conversation_history=history)
    except (TypeError, ValueError) as exc:
        logger.warning("Prompt generation failed for /ask request: %s", exc)
        raise HTTPException(status_code=422, detail="Retrieved context exceeds the configured prompt limit.") from exc
    except Exception as exc:
        logger.exception("Unexpected prompt generation failure for /ask request")
        raise HTTPException(status_code=500, detail="Unable to prepare document context.") from exc

    logger.info("Generated /ask prompt of %d characters", len(prompt))
    started_at = time.perf_counter()
    try:
        answer = get_gemini_service().generate(prompt)
    except GeminiConfigurationError as exc:
        logger.warning("Gemini configuration failure for /ask request")
        raise HTTPException(status_code=503, detail="Gemini service is not configured.") from exc
    except GeminiResponseError as exc:
        logger.error("Gemini returned an invalid response for /ask request")
        raise HTTPException(status_code=502, detail="Gemini returned an invalid response.") from exc
    except GeminiAuthenticationError as exc:
        logger.error("Gemini rejected the configured API key for /ask request")
        raise HTTPException(status_code=502, detail="Gemini rejected the server API key.") from exc
    except GeminiQuotaError as exc:
        logger.warning("Gemini quota exceeded for /ask request")
        raise HTTPException(status_code=429, detail="Gemini quota is currently exhausted. Please try again later.") from exc
    except GeminiTimeoutError as exc:
        logger.warning("Gemini timed out for /ask request")
        raise HTTPException(status_code=504, detail="Gemini request timed out. Please try again later.") from exc
    except GeminiServiceError as exc:
        logger.error("Gemini generation failed for /ask request")
        raise HTTPException(status_code=503, detail="Gemini is currently unavailable. Please try again later.") from exc

    elapsed_ms = (time.perf_counter() - started_at) * 1000
    logger.info("Gemini generation completed in %.0f ms for /ask request", elapsed_ms)
    logger.info("Successfully generated grounded /ask response")
    memory.append_exchange(session_id, question, answer)
    logger.info("/ask request completed in %.0f ms", (time.perf_counter() - request_started_at) * 1000)
    return JSONResponse(
        {
            "status": "success",
            "session_id": session_id,
            "question": question,
            "answer": answer,
            "sources": [_source_for(chunk) for chunk in retrieved_chunks],
        }
    )
