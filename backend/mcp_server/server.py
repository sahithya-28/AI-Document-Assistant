"""Real stdio MCP server for read-only GitHub repository access."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from mcp_server.github_service import GitHubService

mcp = FastMCP("Document Assistant GitHub MCP")


@mcp.tool(description="List supported text files in a GitHub repository.")
async def list_repository_files(owner: str, repository: str, branch: str | None = None) -> dict:
    return (await GitHubService().list_repository_files(owner, repository, branch)).model_dump()


@mcp.tool(description="Read one supported UTF-8 text file from a GitHub repository.")
async def get_file_content(owner: str, repository: str, path: str, branch: str | None = None) -> dict:
    return (await GitHubService().file_content(owner, repository, path, branch)).model_dump()


@mcp.tool(description="Get safe metadata for a GitHub repository.")
async def get_repository_info(owner: str, repository: str) -> dict:
    return (await GitHubService().repository_info(owner, repository)).model_dump()


@mcp.tool(description="Search supported source files in a GitHub repository.")
async def search_repository(owner: str, repository: str, query: str, branch: str | None = None) -> dict:
    return (await GitHubService().search_repository(owner, repository, query, branch)).model_dump()


if __name__ == "__main__":
    mcp.run(transport="stdio")
