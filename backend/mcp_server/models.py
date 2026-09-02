"""Typed, token-free responses returned by custom MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RepositoryFile(BaseModel):
    path: str
    size: int = Field(ge=0)
    language: str


class RepositoryFilesResponse(BaseModel):
    repository: str
    branch: str
    files: list[RepositoryFile]


class FileContentResponse(BaseModel):
    repository: str
    branch: str
    path: str
    language: str
    content: str
    start_line: int = 1
    end_line: int


class RepositoryInfoResponse(BaseModel):
    repository: str
    owner: str
    default_branch: str
    description: str | None
    visibility: str | None
    url: str


class SearchResult(BaseModel):
    path: str
    url: str | None = None


class SearchResponse(BaseModel):
    repository: str
    branch: str | None
    results: list[SearchResult]
