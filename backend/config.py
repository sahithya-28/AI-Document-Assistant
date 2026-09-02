"""Shared application configuration values for the backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

FASTAPI_HOST: str = os.getenv("FASTAPI_HOST", "127.0.0.1")
FASTAPI_PORT: int = int(os.getenv("FASTAPI_PORT", "8001"))
EMBEDDING_MODEL_NAME: str = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
EMBEDDING_BATCH_SIZE: int = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))
EMBEDDING_OFFLINE: bool = os.getenv("EMBEDDING_OFFLINE", "false").strip().lower() in {"1", "true", "yes", "on"}
CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "150"))
CHUNK_SEPARATOR: str = os.getenv("CHUNK_SEPARATOR", "\n")
CHROMA_PERSIST_DIRECTORY: Path = Path(os.getenv("CHROMA_PERSIST_DIRECTORY", str(BASE_DIR / "chroma")))
CHROMA_COLLECTION_NAME: str = os.getenv("CHROMA_COLLECTION_NAME", "documents")
TOP_K_DEFAULT: int = int(os.getenv("TOP_K_DEFAULT", "10"))
# A 100 MiB per-file limit accommodates typical source-project ZIPs while
# retaining a bounded request size before secure archive inspection begins.
MAX_UPLOAD_SIZE: int = int(os.getenv("MAX_UPLOAD_SIZE", str(100 * 1024 * 1024)))
MAX_ZIP_FILES: int = int(os.getenv("MAX_ZIP_FILES", "2000"))
# Bound ZIP central-directory processing separately from the number of files
# that can enter the RAG pipeline. This allows dependency-heavy projects while
# still rejecting archive-entry floods before extraction.
MAX_ZIP_ARCHIVE_ENTRIES: int = int(os.getenv("MAX_ZIP_ARCHIVE_ENTRIES", "20000"))
MAX_ZIP_UNCOMPRESSED_SIZE: int = int(os.getenv("MAX_ZIP_UNCOMPRESSED_SIZE", str(200 * 1024 * 1024)))
UPLOAD_STREAM_CHUNK_SIZE: int = int(os.getenv("UPLOAD_STREAM_CHUNK_SIZE", str(1024 * 1024)))
ALLOWED_ORIGINS: List[str] = [origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if origin.strip()]

# Prompt builder configuration
PROMPT_MAX_RETRIEVED_CHUNKS: int = int(os.getenv("PROMPT_MAX_RETRIEVED_CHUNKS", "10"))
# Ten 800-character chunks plus citation metadata and instructions require more
# than 2 KiB; retain a bounded limit that accommodates the configured context.
PROMPT_MAX_LENGTH: int = int(os.getenv("PROMPT_MAX_LENGTH", "16000"))
PROMPT_MAX_SIZE: int = int(os.getenv("PROMPT_MAX_SIZE", str(512 * 1024)))

# Gemini generation configuration. The API key is intentionally read only from
# the environment (normally backend/.env) and is never committed to source.
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
TEMPERATURE: float = float(os.getenv("TEMPERATURE", "0.2"))
TOP_P: float = float(os.getenv("TOP_P", "0.95"))
TOP_K: int = int(os.getenv("TOP_K", "40"))
MAX_OUTPUT_TOKENS: int = int(os.getenv("MAX_OUTPUT_TOKENS", "1024"))
GEMINI_TIMEOUT_SECONDS: int = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "60"))
GEMINI_MAX_RETRIES: int = int(os.getenv("GEMINI_MAX_RETRIES", "3"))
GEMINI_RETRY_BASE_SECONDS: float = float(os.getenv("GEMINI_RETRY_BASE_SECONDS", "0.5"))

# In-memory, session-scoped conversation memory. It is intentionally not persistent.
MAX_CONVERSATION_MESSAGES: int = int(os.getenv("MAX_CONVERSATION_MESSAGES", "12"))
SESSION_TIMEOUT: int = int(os.getenv("SESSION_TIMEOUT", "3600"))
MEMORY_ENABLED: bool = os.getenv("MEMORY_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

# MCP source ingestion safeguards. The filesystem MCP server is started with
# this directory as its only allowed root.
MCP_ENABLED: bool = os.getenv("MCP_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
SUPPORTED_MCP_SOURCES: List[str] = [item.strip() for item in os.getenv("SUPPORTED_MCP_SOURCES", "filesystem,github").split(",") if item.strip()]
MAX_REPOSITORY_SIZE: int = int(os.getenv("MAX_REPOSITORY_SIZE", str(200 * 1024 * 1024)))
MAX_REPOSITORY_FILES: int = int(os.getenv("MAX_REPOSITORY_FILES", "2000"))
MAX_FOLDER_DEPTH: int = int(os.getenv("MAX_FOLDER_DEPTH", "20"))
FILESYSTEM_ROOT: Path = Path(os.getenv("FILESYSTEM_ROOT", str(BASE_DIR.parent))).expanduser().resolve()
# The GitHub token is deliberately not read by the FastAPI application.  It is
# passed only as an environment variable to the custom child MCP server.
# ``sys.executable`` keeps the server in the active virtual environment.
GITHUB_MCP_COMMAND: str = os.getenv("GITHUB_MCP_COMMAND", sys.executable).strip()
GITHUB_MCP_ARGS: List[str] = [item for item in os.getenv("GITHUB_MCP_ARGS", "-m mcp_server.server").split() if item]

UPLOAD_DIR: Path = BASE_DIR / "uploads"
TEMP_DIRECTORY: Path | None = Path(os.getenv("TEMP_DIRECTORY")).expanduser().resolve() if os.getenv("TEMP_DIRECTORY") else None
