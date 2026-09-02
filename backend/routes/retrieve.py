from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from logger import logger
from rag.models import RetrievalResult
from services.service_registry import get_retriever_service

router = APIRouter()

@router.post("/retrieve", response_class=JSONResponse)
def retrieve_chunks(payload: Dict[str, object]) -> JSONResponse:
    query = payload.get("query")
    if not query or not isinstance(query, str):
        raise HTTPException(status_code=400, detail="`query` is required and must be a string.")

    top_k = payload.get("top_k")
    if top_k is not None and not isinstance(top_k, int):
        raise HTTPException(status_code=400, detail="`top_k` must be an integer.")

    retrieved = get_retriever_service().retrieve(query, top_k=top_k)

    if not retrieved:
        logger.info("No retrieval hits for request")
        return JSONResponse(
            {
                "message": "No relevant information found in the indexed documents.",
                "results": [],
            }
        )

    results: List[Dict[str, object]] = []
    for retrieved_chunk in retrieved:
        chunk = retrieved_chunk.chunk
        retrieval_result = RetrievalResult(
            document_id=chunk.document_id,
            document_name=chunk.document_name,
            page_number=chunk.page_number,
            chunk_id=chunk.chunk_id,
            text=chunk.text,
            distance=retrieved_chunk.distance,
            metadata=chunk.metadata,
        )
        results.append(retrieval_result.__dict__)

    logger.info(
        "Retrieved %d chunks for request",
        len(results),
    )

    return JSONResponse({"status": "success", "results": results})
