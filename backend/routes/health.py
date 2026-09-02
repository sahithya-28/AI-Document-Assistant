from typing import Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from config import CHROMA_PERSIST_DIRECTORY, EMBEDDING_BATCH_SIZE, GEMINI_API_KEY, MAX_UPLOAD_SIZE
from services.service_registry import get_embedding_service, get_vector_store_service

router = APIRouter()


@router.get("/health", response_class=JSONResponse)
def health_check() -> JSONResponse:
    """Report process configuration and dependency readiness without secrets.

    The embedding model remains lazy: inspecting its status does not load it.
    Chroma is contacted only by this explicit health check or a data operation.
    """
    embedding_service = get_embedding_service()
    vector_store = get_vector_store_service()
    gemini_configured = bool(GEMINI_API_KEY)
    vector_store_reachable = vector_store.is_reachable()
    vector_status = vector_store.status if vector_store_reachable else "failed"
    environment_valid = EMBEDDING_BATCH_SIZE > 0 and MAX_UPLOAD_SIZE > 0 and CHROMA_PERSIST_DIRECTORY.parent.exists()
    embedding_status = embedding_service.status
    gemini_status = "configured" if gemini_configured else "not_configured"
    if not environment_valid or vector_status == "failed" or embedding_status == "failed":
        status = "unhealthy"
    elif not gemini_configured:
        status = "degraded"
    else:
        status = "healthy"
    payload: Dict[str, str] = {
        "status": status,
        "message": "Backend is healthy." if status == "healthy" else "Backend dependencies require attention.",
        "gemini": gemini_status,
        "embedding_model": embedding_status,
        "vector_store": vector_status,
        "environment_configuration": "valid" if environment_valid else "invalid",
    }
    return JSONResponse(payload)
