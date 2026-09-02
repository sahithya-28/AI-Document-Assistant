"""Coverage for the custom Python GitHub MCP server and its RAG boundary."""

from __future__ import annotations

import asyncio
import base64
import sys
import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import HTTPException

from mcp_server.github_service import (
    GitHubAuthenticationError,
    GitHubRateLimitError,
    GitHubService,
    GitHubServiceError,
    _validate_path,
)
from mcp_server.server import mcp as custom_mcp
from mcp_sources.client import MCPClientError, MCPProcessStartError, open_stdio_session
from mcp_sources.github_client import (
    GitHubMCPClient,
    GitHubMCPConfigurationError,
    GitHubMCPStartupError,
    GitHubRateLimitError as ClientRateLimitError,
    GitHubRepositoryNotFoundError,
    _normalize_repository,
)
from mcp_sources.mcp_service import MCPService
from routes import mcp
from services.project_ingestion import ProjectFile


def run(coroutine):
    return asyncio.run(coroutine)


class CustomMCPServerTests(unittest.TestCase):
    def test_server_registers_the_focused_github_tools(self) -> None:
        self.assertEqual(set(custom_mcp._tool_manager._tools), {"list_repository_files", "get_file_content", "get_repository_info", "search_repository"})

    def test_repository_and_path_validation_rejects_unsafe_values(self) -> None:
        self.assertEqual(_normalize_repository("https://github.com/octocat/Hello-World/"), "octocat/Hello-World")
        with self.assertRaises(ValueError):
            _normalize_repository("https://example.com/octocat/Hello-World")
        with self.assertRaises(GitHubServiceError):
            _validate_path("../secrets.py")
        with self.assertRaises(GitHubServiceError):
            _validate_path("src\\main.py")

    def test_github_service_lists_supported_files_and_uses_bearer_token(self) -> None:
        seen_headers: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen_headers.update(request.headers)
            if request.url.path == "/repos/octo/demo":
                return httpx.Response(200, json={"default_branch": "main", "html_url": "https://github.com/octo/demo", "visibility": "public"})
            return httpx.Response(200, json={"tree": [{"type": "blob", "path": "src/main.py", "size": 12}, {"type": "blob", "path": "node_modules/nope.js", "size": 10}, {"type": "blob", "path": "image.png", "size": 10}]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        response = run(GitHubService(token="test-token", client=client).list_repository_files("octo", "demo"))
        run(client.aclose())
        self.assertEqual(response.branch, "main")
        self.assertEqual([item.path for item in response.files], ["src/main.py"])
        self.assertEqual(seen_headers["authorization"], "Bearer test-token")

    def test_github_service_returns_file_metadata_and_maps_errors(self) -> None:
        content = base64.b64encode(b"print('hello')\n").decode()

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/repos/octo/demo":
                return httpx.Response(200, json={"default_branch": "main", "html_url": "https://github.com/octo/demo"})
            if request.url.path.endswith("/contents/src/main.py"):
                return httpx.Response(200, json={"encoding": "base64", "content": content})
            return httpx.Response(404, json={})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        response = run(GitHubService(client=client).file_content("octo", "demo", "src/main.py"))
        run(client.aclose())
        self.assertEqual((response.path, response.language, response.end_line), ("src/main.py", "Python", 2))
        with self.assertRaises(GitHubAuthenticationError):
            GitHubService._raise_for_status(httpx.Response(401, request=httpx.Request("GET", "https://api.github.com")))
        with self.assertRaises(GitHubRateLimitError):
            GitHubService._raise_for_status(httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, request=httpx.Request("GET", "https://api.github.com")))


class MCPClientAndRAGTests(unittest.TestCase):
    def test_custom_stdio_server_starts_and_advertises_tools(self) -> None:
        async def list_tools() -> set[str]:
            async with open_stdio_session(sys.executable, ["-m", "mcp_server.server"]) as session:
                return {tool.name for tool in (await session.list_tools()).tools}

        self.assertEqual(
            run(list_tools()),
            {"list_repository_files", "get_file_content", "get_repository_info", "search_repository"},
        )

    def test_custom_stdio_client_invokes_custom_tool_names(self) -> None:
        captured: dict[str, object] = {}

        @asynccontextmanager
        async def fake_session(command: str, args: list[str], env: dict[str, str]):
            captured.update(command=command, args=args, env=env)
            yield object()

        client = GitHubMCPClient(command=sys.executable, args=["-m", "mcp_server.server"])
        client._repository_info = AsyncMock(return_value={"default_branch": "main"})
        client._list_files = AsyncMock(return_value=[{"path": "README.md"}, {"path": "image.png"}])
        client._read_file = AsyncMock(return_value="# Hello\n")
        with patch("mcp_sources.github_client.open_stdio_session", fake_session):
            project = run(client.fetch_repository("octocat/Hello-World"))
        self.assertEqual(captured["command"], sys.executable)
        self.assertEqual(captured["args"], ["-m", "mcp_server.server"])
        self.assertEqual(project.files, [ProjectFile("README.md", "# Hello\n", "Markdown")])
        self.assertEqual(project.branch, "main")

    def test_client_maps_startup_repository_and_rate_limit_errors(self) -> None:
        @asynccontextmanager
        async def failed_session(*_args: object, **_kwargs: object):
            raise MCPProcessStartError("failed")
            yield object()

        client = GitHubMCPClient(command=sys.executable)
        with patch("mcp_sources.github_client.open_stdio_session", failed_session):
            with self.assertRaises(GitHubMCPStartupError):
                run(client.fetch_repository("octocat/Hello-World"))
        with self.assertRaises(GitHubRepositoryNotFoundError):
            client._raise_github_error(MCPClientError("not found"))
        with self.assertRaises(ClientRateLimitError):
            client._raise_github_error(MCPClientError("rate limit"))
        with self.assertRaises(GitHubMCPConfigurationError):
            GitHubMCPClient(command="")._resolve_command()

    def test_github_metadata_reuses_existing_indexing_pipeline(self) -> None:
        embedding = Mock(embed_chunks=Mock(return_value=[]))
        vector_store = Mock()
        indexed = MCPService(embedding, vector_store).index_files([ProjectFile("src/auth.py", "def authenticate():\n    return True\n", "Python")], "github", "octo/example", {"repository": "octo/example", "branch": "main"})
        self.assertEqual(indexed, 1)
        metadata = embedding.embed_chunks.call_args.args[0][0].metadata
        self.assertEqual(metadata["source_type"], "github")
        self.assertEqual(metadata["repository"], "octo/example")
        self.assertEqual(metadata["branch"], "main")

    def test_route_preserves_safe_github_failure_states(self) -> None:
        enabled = mcp.MCP_ENABLED
        try:
            mcp.MCP_ENABLED = False
            with self.assertRaises(HTTPException) as disabled:
                run(mcp.index_github({"repository": "octocat/Hello-World"}))
            self.assertEqual(disabled.exception.status_code, 403)
        finally:
            mcp.MCP_ENABLED = enabled
        with patch("routes.mcp.GitHubMCPClient") as client_type:
            client_type.return_value.fetch_repository = AsyncMock(side_effect=ClientRateLimitError("limited"))
            with self.assertRaises(HTTPException) as limited:
                run(mcp.index_github({"repository": "octocat/Hello-World"}))
        self.assertEqual(limited.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
