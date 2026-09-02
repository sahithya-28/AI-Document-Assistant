"""Small async wrapper around the official MCP Python SDK."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCPClientError(ValueError):
    """Raised when an MCP server cannot be reached or returns a tool error."""


class MCPProcessStartError(MCPClientError):
    """Raised when a configured MCP process cannot be started."""


class MCPConnectionError(MCPClientError):
    """Raised when a started MCP process cannot complete its handshake."""


class MCPToolError(MCPClientError):
    """Raised when an MCP tool reports an error without exposing server output."""


@asynccontextmanager
async def open_stdio_session(command: str, args: list[str], env: dict[str, str] | None = None) -> AsyncIterator[ClientSession]:
    """Start one configured MCP server and yield an initialized SDK session."""
    server = StdioServerParameters(command=command, args=args, env=env or os.environ.copy())
    try:
        async with stdio_client(server) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session
    except MCPClientError:
        raise
    except BaseExceptionGroup as exc:
        # anyio can wrap a tool exception while closing the stdio session.
        # Preserve our known safe tool classifications for the route layer.
        tool_error = _find_mcp_client_error(exc)
        if tool_error is not None:
            raise tool_error from exc
        raise MCPConnectionError("Unable to start or communicate with the configured MCP server.") from exc
    except FileNotFoundError as exc:
        raise MCPProcessStartError("The configured MCP executable could not be started.") from exc
    except Exception as exc:  # SDK/process errors should not expose server stderr to callers.
        raise MCPConnectionError("Unable to start or communicate with the configured MCP server.") from exc


def _find_mcp_client_error(error: BaseException) -> MCPClientError | None:
    """Extract a safe client/tool error from an anyio exception group."""
    if isinstance(error, MCPClientError):
        return error
    if isinstance(error, BaseExceptionGroup):
        for nested in error.exceptions:
            found = _find_mcp_client_error(nested)
            if found is not None:
                return found
    return None


async def call_tool_text(session: ClientSession, name: str, arguments: dict[str, Any]) -> str:
    """Call a read tool and combine its textual MCP content blocks."""
    result = await session.call_tool(name, arguments=arguments)
    if result.isError:
        # Our custom server emits only mapped, token-free GitHub errors. Keep
        # those classifications for the HTTP route without exposing stderr or
        # arbitrary child-process output.
        error_text = " ".join(
            block.text for block in result.content if getattr(block, "type", None) == "text"
        ).lower()
        if "authentication" in error_text:
            raise MCPToolError("GitHub authentication failed.")
        if "rate limit" in error_text:
            raise MCPToolError("GitHub API rate limit has been reached.")
        if "not found" in error_text:
            raise MCPToolError("GitHub repository was not found.")
        if "inaccessible" in error_text or "private" in error_text:
            raise MCPToolError("GitHub repository is inaccessible.")
        raise MCPToolError(f"MCP server could not complete `{name}`.")
    text_parts = [block.text for block in result.content if getattr(block, "type", None) == "text"]
    if not text_parts:
        raise MCPClientError(f"MCP server returned no text for `{name}`.")
    return "\n".join(text_parts)
