"""Custom Python GitHub MCP server adapter for bounded project ingestion."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from config import GITHUB_MCP_ARGS, GITHUB_MCP_COMMAND, MAX_REPOSITORY_FILES, MAX_REPOSITORY_SIZE
from logger import logger
from mcp_sources.client import MCPClientError, MCPConnectionError, MCPProcessStartError, call_tool_text, open_stdio_session
from services.project_ingestion import IGNORED_DIRECTORIES, ProjectFile, SUPPORTED_EXTENSIONS

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class GitHubProject:
    repository: str
    branch: str
    files: list[ProjectFile]
    skipped: int


class GitHubMCPConfigurationError(ValueError):
    """Raised when no local GitHub MCP executable is configured."""


class GitHubMCPExecutableNotFoundError(ValueError):
    """Raised when the custom Python MCP command is unavailable."""


class GitHubMCPStartupError(ValueError):
    """Raised when the local GitHub MCP process cannot start."""


class GitHubMCPConnectionError(ValueError):
    """Raised when the local GitHub MCP process cannot be used."""


class GitHubAuthenticationError(ValueError):
    """Raised when GitHub rejects the configured credentials."""


class GitHubRepositoryNotFoundError(ValueError):
    """Raised when GitHub reports that a repository does not exist."""


class GitHubRepositoryAccessError(ValueError):
    """Raised when the repository is private or inaccessible."""


class GitHubRateLimitError(ValueError):
    """Raised when GitHub API rate limits prevent repository access."""


class GitHubNoFilesError(ValueError):
    """Raised when the MCP server returns no supported repository files."""


class GitHubMCPClient:
    """Fetch GitHub content solely through the custom Python MCP tools."""

    def __init__(self, command: str = GITHUB_MCP_COMMAND, args: list[str] | None = None) -> None:
        self.command = command
        self.args = list(GITHUB_MCP_ARGS if args is None else args)

    async def fetch_repository(self, repository: str, branch: Optional[str] = None) -> GitHubProject:
        owner_repo = _normalize_repository(repository)
        owner, repo = owner_repo.split("/", 1)
        command = self._resolve_command()
        env = _mcp_environment()
        try:
            async with open_stdio_session(command, self.args, env) as session:
                info = await self._repository_info(session, owner, repo)
                selected_branch = branch or info.get("default_branch")
                if not isinstance(selected_branch, str) or not selected_branch:
                    raise MCPClientError("Custom GitHub MCP server did not return a default branch.")
                entries = await self._list_files(session, owner, repo, selected_branch)
                file_paths, skipped = self._collect_supported_paths(entries)
                if len(file_paths) > MAX_REPOSITORY_FILES:
                    raise ValueError("Repository exceeds the configured file limit.")
                files: list[ProjectFile] = []
                total_size = 0
                for path in file_paths:
                    text = await self._read_file(session, owner, repo, path, selected_branch)
                    size = len(text.encode("utf-8"))
                    if not text.strip() or total_size + size > MAX_REPOSITORY_SIZE:
                        skipped += 1
                        continue
                    total_size += size
                    files.append(ProjectFile(path, text, SUPPORTED_EXTENSIONS["." + path.rsplit(".", 1)[-1].lower()]))
        except MCPProcessStartError as exc:
            raise GitHubMCPStartupError("GitHub MCP process failed to start.") from exc
        except MCPClientError as exc:
            self._raise_github_error(exc)
        if not files:
            raise GitHubNoFilesError("GitHub MCP returned no supported files for this repository.")
        logger.info("GitHub repository connected: %s (%d accepted files, %d skipped)", owner_repo, len(files), skipped)
        return GitHubProject(owner_repo, selected_branch, files, skipped)

    def _resolve_command(self) -> str:
        if not self.command:
            raise GitHubMCPConfigurationError("GITHUB_MCP_COMMAND is not configured.")
        candidate = Path(self.command).expanduser()
        if candidate.parent != Path("."):
            if candidate.is_file():
                return str(candidate)
        elif shutil.which(self.command):
            return self.command
        raise GitHubMCPExecutableNotFoundError("Custom GitHub MCP command is not available on PATH.")

    @staticmethod
    def _raise_github_error(error: MCPClientError) -> None:
        message = str(error).lower()
        if any(marker in message for marker in ("401", "unauthorized", "bad credentials", "authentication")):
            raise GitHubAuthenticationError("GitHub authentication failed.") from error
        if "404" in message or "not found" in message:
            raise GitHubRepositoryNotFoundError("GitHub repository was not found.") from error
        if "rate limit" in message:
            raise GitHubRateLimitError("GitHub API rate limit has been reached.") from error
        if any(marker in message for marker in ("403", "forbidden", "private", "inaccessible", "resource not accessible")):
            raise GitHubRepositoryAccessError("GitHub repository is inaccessible.") from error
        raise GitHubMCPConnectionError("Unable to connect to the custom GitHub MCP server.") from error

    @staticmethod
    def _collect_supported_paths(entries: list[dict[str, Any]]) -> tuple[list[str], int]:
        paths: list[str] = []
        skipped = 0
        for entry in entries:
            path = entry.get("path")
            if not isinstance(path, str):
                skipped += 1
            elif any(part in IGNORED_DIRECTORIES for part in path.split("/")):
                skipped += 1
            elif "." in path and ("." + path.rsplit(".", 1)[-1].lower()) in SUPPORTED_EXTENSIONS:
                paths.append(path)
            else:
                skipped += 1
        return paths, skipped

    async def _repository_info(self, session: Any, owner: str, repository: str) -> dict[str, Any]:
        text = await call_tool_text(session, "get_repository_info", {"owner": owner, "repository": repository})
        try:
            result = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MCPClientError("Custom GitHub MCP server returned invalid repository metadata.") from exc
        if not isinstance(result, dict):
            raise MCPClientError("Custom GitHub MCP server did not return repository metadata.")
        return result

    async def _list_files(self, session: Any, owner: str, repository: str, branch: str) -> list[dict[str, Any]]:
        text = await call_tool_text(session, "list_repository_files", {"owner": owner, "repository": repository, "branch": branch})
        try:
            result = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MCPClientError("Custom GitHub MCP server returned invalid file metadata.") from exc
        files = result.get("files") if isinstance(result, dict) else None
        if not isinstance(files, list):
            raise MCPClientError("Custom GitHub MCP server did not return a file list.")
        return [entry for entry in files if isinstance(entry, dict)]

    async def _read_file(self, session: Any, owner: str, repo: str, path: str, branch: Optional[str]) -> str:
        text = await call_tool_text(session, "get_file_content", {"owner": owner, "repository": repo, "path": path, "branch": branch})
        try:
            result = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MCPClientError("Custom GitHub MCP server returned invalid file content.") from exc
        content = result.get("content") if isinstance(result, dict) else None
        if not isinstance(content, str):
            raise MCPClientError("Custom GitHub MCP server did not return file content.")
        return content


def _normalize_repository(value: str) -> str:
    candidate = value.strip().rstrip("/")
    if candidate.startswith(("http://", "https://")):
        parsed = urlparse(candidate)
        if parsed.hostname not in {"github.com", "www.github.com"}:
            raise ValueError("Only github.com repositories are supported.")
        candidate = parsed.path.strip("/")
    if not _REPOSITORY_PATTERN.fullmatch(candidate):
        raise ValueError("Repository must be owner/name or a github.com repository URL.")
    return candidate


def _mcp_environment() -> dict[str, str]:
    """Pass only child launch essentials and its optional GitHub token."""
    import os
    allowed = {
        "PATH", "PATHEXT", "SystemRoot", "SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE",
        "TMP", "TEMP", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    }
    environment = {key: value for key, value in os.environ.items() if key in allowed}
    # This is the only process the FastAPI MCP client starts with the token.
    # It is not read into application configuration, logged, or returned.
    if os.getenv("GITHUB_TOKEN"):
        environment["GITHUB_TOKEN"] = os.environ["GITHUB_TOKEN"]
    return environment
