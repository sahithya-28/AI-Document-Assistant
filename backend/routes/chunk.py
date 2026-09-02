from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from config import CHUNK_SIZE, CHUNK_OVERLAP, CHUNK_SEPARATOR
from rag.chunker import ChunkConfig, ChunkService

router = APIRouter()


@router.post("/chunk", response_class=JSONResponse)
def generate_chunks(payload: dict) -> JSONResponse:
    text = payload.get("text")
    if not text or not isinstance(text, str):
        raise HTTPException(status_code=400, detail="`text` is required and must be a string.")

    config = ChunkConfig(
        chunk_size=payload.get("chunk_size", CHUNK_SIZE),
        chunk_overlap=payload.get("chunk_overlap", CHUNK_OVERLAP),
        separator=payload.get("separator", CHUNK_SEPARATOR),
    )

    chunks = ChunkService(config).chunk_text(text)
    return JSONResponse({"status": "success", "chunks": [chunk.to_dict() for chunk in chunks]})
