"""Ephemeral conversation-session management endpoints."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from services.service_registry import get_conversation_memory_service

router = APIRouter()


@router.get("/session/{session_id}", response_class=JSONResponse)
def get_session(session_id: str) -> JSONResponse:
    """Return recent in-memory messages for one active session."""
    messages = get_conversation_memory_service().get_session_history(session_id)
    if messages is None:
        raise HTTPException(status_code=404, detail="Session not found or expired.")
    return JSONResponse({"status": "success", "session_id": session_id, "messages": [message.to_dict() for message in messages]})


@router.delete("/session/{session_id}", response_class=JSONResponse)
def delete_session(session_id: str) -> JSONResponse:
    """Clear a session's ephemeral conversation memory."""
    deleted = get_conversation_memory_service().clear_session(session_id)
    return JSONResponse({"status": "success", "session_id": session_id, "deleted": deleted})
