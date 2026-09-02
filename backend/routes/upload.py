import uuid
import time
from hashlib import sha256
from pathlib import Path
from typing import Dict, List

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from config import MAX_UPLOAD_SIZE, UPLOAD_DIR
from logger import logger
from rag.chunker import ChunkService, ChunkConfig
from rag.models import Chunk
from services.pdf_extractor import extract_text_from_pdf
from services.project_ingestion import ProjectIngestionError, is_supported_upload, scan_project, temporary_project_directory
from services.service_registry import get_embedding_service, get_vector_store_service
from services.storage import ensure_upload_dir, save_upload_file

router = APIRouter()

def validate_upload_file(file: UploadFile) -> None:
    if not file.filename or not is_supported_upload(file.filename):
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.filename}")


@router.post("/upload", response_class=JSONResponse, status_code=201)
async def upload_documents(files: List[UploadFile] = File(...)) -> JSONResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files were uploaded.")

    ensure_upload_dir(UPLOAD_DIR)
    embedding_service = get_embedding_service()
    vector_store = get_vector_store_service()
    documents = []

    request_started_at = time.perf_counter()
    for upload_file in files:
        document_started_at = time.perf_counter()
        validate_upload_file(upload_file)
        file_bytes = await upload_file.read()
        if len(file_bytes) > MAX_UPLOAD_SIZE:
            maximum_mebibytes = MAX_UPLOAD_SIZE / (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"Uploaded file exceeds the maximum allowed size of {maximum_mebibytes:g} MiB.")
        saved_path = save_upload_file(UPLOAD_DIR, upload_file.filename, file_bytes)
        del file_bytes
        suffix = saved_path.suffix.lower()
        if suffix == ".pdf":
            document_chunks, document_response = _ingest_pdf(saved_path, upload_file.filename)
        else:
            try:
                document_chunks, document_response = _ingest_zip(saved_path, upload_file.filename)
            except ProjectIngestionError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        embedded_chunks = embedding_service.embed_chunks(document_chunks)
        vector_store.index_embedded_chunks(embedded_chunks)
        logger.info("Upload indexed %d chunks in %.2f s", len(document_chunks), time.perf_counter() - document_started_at)

        document_response["stored_path"] = str(saved_path)
        documents.append(document_response)

    logger.info("Upload request completed: %d document(s) in %.2f s", len(documents), time.perf_counter() - request_started_at)
    return JSONResponse({"status": "success", "documents": documents})


def _ingest_pdf(saved_path: Path, filename: str) -> tuple[List[Chunk], Dict[str, object]]:
    """Convert existing PDF extraction output into standard chunks unchanged."""
    started_at = time.perf_counter()
    extracted = extract_text_from_pdf(saved_path)
    document_id = str(uuid.uuid4())
    document_chunks: List[Chunk] = []
    page_offset = 0
    chunk_service = ChunkService(ChunkConfig())
    text_snippet = str(extracted.get("text", ""))[:1000]
    for page_source in extracted.get("page_sources", []):
        page_text = page_source.get("text", "")
        page_number = page_source.get("page_number")
        for chunk in chunk_service.chunk_text(page_text):
            document_chunks.append(Chunk(
                chunk_id=f"{document_id}-{page_number}-{chunk.chunk_id}", document_id=document_id,
                document_name=extracted["filename"], page_number=page_number, text=chunk.text,
                start_index=page_offset + chunk.start_index, chunk_length=chunk.chunk_length,
                source=filename, metadata={},
            ))
        page_offset += len(page_text) + 2
    logger.info("PDF extraction and chunking completed in %.0f ms", (time.perf_counter() - started_at) * 1000)
    return document_chunks, {"filename": extracted["filename"], "pages": extracted["pages"], "text_snippet": text_snippet}


def _ingest_zip(saved_path: Path, filename: str) -> tuple[List[Chunk], Dict[str, object]]:
    """Scan a ZIP project and adapt its files to the existing Chunk model."""
    document_id = str(uuid.uuid4())
    document_chunks: List[Chunk] = []
    started_at = time.perf_counter()
    chunk_service = ChunkService(ChunkConfig())
    with temporary_project_directory(saved_path) as project_root:
        project_files, skipped = scan_project(project_root)
        for project_file in project_files:
            path_key = sha256(project_file.relative_path.encode("utf-8")).hexdigest()[:12]
            for chunk in chunk_service.chunk_text(project_file.text):
                start_line = project_file.text.count("\n", 0, chunk.start_index) + 1
                end_line = project_file.text.count("\n", 0, chunk.start_index + chunk.chunk_length) + 1
                document_chunks.append(Chunk(
                    chunk_id=f"{document_id}-{path_key}-{chunk.chunk_id}", document_id=document_id,
                    document_name=Path(project_file.relative_path).name, page_number=None, text=chunk.text,
                    start_index=chunk.start_index, chunk_length=chunk.chunk_length, source=project_file.relative_path,
                    metadata={"file_path": project_file.relative_path, "language": project_file.language,
                              "start_line": start_line, "end_line": end_line},
                ))
    logger.info("ZIP scan and chunking completed in %.0f ms", (time.perf_counter() - started_at) * 1000)
    return document_chunks, {"filename": filename, "pages": None, "text_snippet": "",
                             "files_indexed": len(project_files), "files_skipped": skipped}
