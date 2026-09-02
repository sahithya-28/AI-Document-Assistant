"""HTTP endpoints for indexing filesystem and GitHub MCP knowledge sources."""

from typing import Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from config import MCP_ENABLED, SUPPORTED_MCP_SOURCES
from logger import logger
from mcp_sources.filesystem_client import FilesystemMCPClient
from mcp_sources.github_client import (
    GitHubAuthenticationError,
    GitHubMCPConfigurationError,
    GitHubMCPConnectionError,
    GitHubMCPExecutableNotFoundError,
    GitHubMCPStartupError,
    GitHubNoFilesError,
    GitHubRateLimitError,
    GitHubRepositoryAccessError,
    GitHubRepositoryNotFoundError,
    GitHubMCPClient,
)
from services.service_registry import get_mcp_service

router = APIRouter()


@router.post("/mcp/filesystem", response_class=JSONResponse, status_code=201)
async def index_filesystem(payload: Dict[str, object]) -> JSONResponse:
    """Index a configured local project folder through the unified MCP service."""
    folder_path = payload.get("folder_path")
    if not MCP_ENABLED or "filesystem" not in SUPPORTED_MCP_SOURCES:
        raise HTTPException(status_code=403, detail="Filesystem MCP source is disabled.")
    if not isinstance(folder_path, str) or not folder_path.strip():
        raise HTTPException(status_code=400, detail="`folder_path` is required and must be a string.")
    try:
        root, files, skipped = await FilesystemMCPClient().scan_folder(folder_path)
        chunks = get_mcp_service().index_files(
            files, "filesystem", str(root),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logger.info("Filesystem MCP indexing completed: %d files, %d skipped", len(files), skipped)
    return JSONResponse({"status": "success", "source_type": "filesystem", "source": str(root), "files_indexed": len(files), "files_skipped": skipped, "chunks_indexed": chunks})


@router.post("/mcp/github", response_class=JSONResponse, status_code=201)
async def index_github(payload: Dict[str, object]) -> JSONResponse:
    """Index supported files from one GitHub repository through MCP service."""
    repository = payload.get("repository")
    branch = payload.get("branch")
    if not MCP_ENABLED or "github" not in SUPPORTED_MCP_SOURCES:
        raise HTTPException(status_code=403, detail="GitHub MCP source is disabled.")
    if not isinstance(repository, str) or not repository.strip():
        raise HTTPException(status_code=400, detail="`repository` is required and must be a string.")
    if branch is not None and not isinstance(branch, str):
        raise HTTPException(status_code=400, detail="`branch` must be a string when provided.")
    try:
        project = await GitHubMCPClient().fetch_repository(repository, branch)
        chunks = get_mcp_service().index_files(
            project.files, "github", project.repository,
            {"repository": project.repository, "branch": project.branch},
        )
    except GitHubMCPConfigurationError as exc:
        raise HTTPException(status_code=503, detail="GitHub MCP is not configured.") from exc
    except GitHubMCPExecutableNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Custom GitHub MCP command is unavailable.") from exc
    except GitHubMCPStartupError as exc:
        raise HTTPException(status_code=502, detail="GitHub MCP process failed to start.") from exc
    except GitHubMCPConnectionError as exc:
        raise HTTPException(status_code=502, detail="Unable to connect to the custom GitHub MCP server.") from exc
    except GitHubAuthenticationError as exc:
        raise HTTPException(status_code=401, detail="GitHub authentication failed.") from exc
    except GitHubRepositoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="GitHub repository was not found.") from exc
    except GitHubRepositoryAccessError as exc:
        raise HTTPException(status_code=403, detail="GitHub repository is inaccessible or private.") from exc
    except GitHubRateLimitError as exc:
        raise HTTPException(status_code=429, detail="GitHub API rate limit has been reached.") from exc
    except GitHubNoFilesError as exc:
        raise HTTPException(status_code=422, detail="GitHub MCP returned no supported files for this repository.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logger.info("GitHub MCP indexing completed: %d files, %d skipped", len(project.files), project.skipped)
    return JSONResponse({"status": "success", "source_type": "github", "repository": project.repository, "branch": project.branch, "files_indexed": len(project.files), "files_skipped": project.skipped, "chunks_indexed": chunks})
