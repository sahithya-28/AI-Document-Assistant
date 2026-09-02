"""GitHub REST implementation used only by the custom MCP server process."""

from __future__ import annotations

import base64
import re
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote

import httpx

from mcp_server.config import GITHUB_API_BASE_URL, GITHUB_API_TIMEOUT_SECONDS, GITHUB_TOKEN
from mcp_server.models import (
    FileContentResponse,
    RepositoryFilesResponse,
    RepositoryFile,
    RepositoryInfoResponse,
    SearchResponse,
    SearchResult,
)
from services.project_ingestion import IGNORED_DIRECTORIES, SUPPORTED_EXTENSIONS

_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


class GitHubServiceError(RuntimeError):
    """Base safe error exposed by the MCP tools."""


class GitHubAuthenticationError(GitHubServiceError):
    pass


class GitHubRepositoryNotFoundError(GitHubServiceError):
    pass


class GitHubRepositoryAccessError(GitHubServiceError):
    pass


class GitHubRateLimitError(GitHubServiceError):
    pass


class GitHubUnavailableError(GitHubServiceError):
    pass


class GitHubService:
    """Read repository information and text content through GitHub's REST API."""

    def __init__(
        self,
        token: str = GITHUB_TOKEN,
        base_url: str = GITHUB_API_BASE_URL,
        timeout_seconds: float = GITHUB_API_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def repository_info(self, owner: str, repository: str) -> RepositoryInfoResponse:
        owner, repository = _validate_repository(owner, repository)
        data = await self._request(f"/repos/{owner}/{repository}")
        return RepositoryInfoResponse(
            repository=f"{owner}/{repository}", owner=owner,
            default_branch=str(data.get("default_branch") or ""),
            description=data.get("description") if isinstance(data.get("description"), str) else None,
            visibility=data.get("visibility") if isinstance(data.get("visibility"), str) else None,
            url=str(data.get("html_url") or f"https://github.com/{owner}/{repository}"),
        )

    async def list_repository_files(self, owner: str, repository: str, branch: str | None = None) -> RepositoryFilesResponse:
        info = await self.repository_info(owner, repository)
        selected_branch = _validate_branch(branch or info.default_branch)
        tree = await self._request(f"/repos/{info.owner}/{repository}/git/trees/{quote(selected_branch, safe='')}", {"recursive": "1"})
        items = tree.get("tree") if isinstance(tree, dict) else None
        if not isinstance(items, list):
            raise GitHubUnavailableError("GitHub returned an invalid repository tree.")
        files: list[RepositoryFile] = []
        for item in items:
            if not isinstance(item, dict) or item.get("type") != "blob":
                continue
            path = item.get("path")
            if not isinstance(path, str) or not _is_supported_path(path):
                continue
            size = item.get("size")
            files.append(RepositoryFile(path=path, size=size if isinstance(size, int) and size >= 0 else 0, language=SUPPORTED_EXTENSIONS[PurePosixPath(path).suffix.lower()]))
        return RepositoryFilesResponse(repository=info.repository, branch=selected_branch, files=files)

    async def file_content(self, owner: str, repository: str, path: str, branch: str | None = None) -> FileContentResponse:
        owner, repository = _validate_repository(owner, repository)
        path = _validate_path(path)
        info = await self.repository_info(owner, repository)
        selected_branch = _validate_branch(branch or info.default_branch)
        encoded_path = quote(path, safe="/")
        data = await self._request(f"/repos/{owner}/{repository}/contents/{encoded_path}", {"ref": selected_branch})
        if not isinstance(data, dict) or data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
            raise GitHubUnavailableError("GitHub did not return readable text for this file.")
        try:
            content = base64.b64decode(data["content"].replace("\n", ""), validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise GitHubServiceError("The requested GitHub file is not UTF-8 text.") from exc
        if "\x00" in content:
            raise GitHubServiceError("The requested GitHub file is binary.")
        return FileContentResponse(repository=info.repository, branch=selected_branch, path=path,
                                   language=SUPPORTED_EXTENSIONS[PurePosixPath(path).suffix.lower()], content=content,
                                   end_line=max(1, content.count("\n") + 1))

    async def search_repository(self, owner: str, repository: str, query: str, branch: str | None = None) -> SearchResponse:
        owner, repository = _validate_repository(owner, repository)
        if not isinstance(query, str) or not query.strip() or len(query) > 256:
            raise GitHubServiceError("Search query must be between 1 and 256 characters.")
        selected_branch = _validate_branch(branch) if branch else None
        search_query = f"{query.strip()} repo:{owner}/{repository}"
        if selected_branch:
            search_query += f" ref:{selected_branch}"
        data = await self._request("/search/code", {"q": search_query, "per_page": "50"})
        items = data.get("items") if isinstance(data, dict) else []
        results = [SearchResult(path=item["path"], url=item.get("html_url")) for item in items if isinstance(item, dict) and isinstance(item.get("path"), str) and _is_supported_path(item["path"])]
        return SearchResponse(repository=f"{owner}/{repository}", branch=selected_branch, results=results)

    async def _request(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            if self._client is not None:
                response = await self._client.get(f"{self.base_url}{path}", params=params, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.get(f"{self.base_url}{path}", params=params, headers=headers)
        except httpx.RequestError as exc:
            raise GitHubUnavailableError("GitHub API is unavailable.") from exc
        self._raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise GitHubUnavailableError("GitHub API returned an invalid response.") from exc
        if not isinstance(data, dict):
            raise GitHubUnavailableError("GitHub API returned an invalid response.")
        return data

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 401:
            raise GitHubAuthenticationError("GitHub authentication failed.")
        if response.status_code == 404:
            raise GitHubRepositoryNotFoundError("GitHub repository or file was not found.")
        if response.status_code == 403 and (response.headers.get("x-ratelimit-remaining") == "0" or "rate limit" in response.text.lower()):
            raise GitHubRateLimitError("GitHub API rate limit has been reached.")
        if response.status_code == 403:
            raise GitHubRepositoryAccessError("GitHub repository is inaccessible or private.")
        raise GitHubUnavailableError("GitHub API is unavailable.")


def _validate_repository(owner: str, repository: str) -> tuple[str, str]:
    if not isinstance(owner, str) or not isinstance(repository, str) or not _NAME_PATTERN.fullmatch(owner) or not _NAME_PATTERN.fullmatch(repository):
        raise GitHubServiceError("Repository owner and name contain unsupported characters.")
    return owner, repository


def _validate_branch(branch: str | None) -> str:
    if not isinstance(branch, str) or not branch.strip() or len(branch) > 255 or any(character in branch for character in ("\x00", "..", "\\")):
        raise GitHubServiceError("Branch contains unsupported characters.")
    return branch.strip()


def _validate_path(path: str) -> str:
    if not isinstance(path, str) or not path or "\\" in path:
        raise GitHubServiceError("GitHub file path is invalid.")
    normalized = PurePosixPath(path)
    if normalized.is_absolute() or ".." in normalized.parts or not _is_supported_path(path):
        raise GitHubServiceError("GitHub file path is unsupported.")
    return normalized.as_posix()


def _is_supported_path(path: str) -> bool:
    candidate = PurePosixPath(path)
    return not any(part in IGNORED_DIRECTORIES for part in candidate.parts) and candidate.suffix.lower() in SUPPORTED_EXTENSIONS
