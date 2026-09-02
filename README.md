# Enterprise AI Knowledge Assistant

A React and FastAPI assistant that uses Retrieval-Augmented Generation (RAG) to answer questions from PDFs, ZIP projects, local folders, and GitHub repositories.

## Run

1. Activate `backend/venv` and install `pip install -r backend/requirements.txt`.
2. Copy `backend/.env.example` to an untracked `backend/.env` and set the required API keys.
3. Start the backend with `python backend/app.py`.
4. In `frontend/`, run `npm install` and `npm run dev`.

## Custom Python GitHub MCP

GitHub access is provided by this project's own Python MCP server. Docker is not required, and GitHub's official MCP server is not used.

```text
GitHub API
    |
Custom Python MCP Server (backend/mcp_server)
    | stdio
FastAPI MCP Client
    |
ProjectFile normalization -> ChunkService -> EmbeddingService -> ChromaDB
    -> RetrieverService -> PromptBuilder -> Gemini
```

MCP (Model Context Protocol) gives the FastAPI application a tool-based boundary around external repository access. The REST calls live exclusively in `mcp_server/github_service.py`; the FastAPI application only invokes MCP tools and then sends normalized `ProjectFile` objects through the existing RAG pipeline.

The server is launched automatically as a controlled stdio child process. The default command uses the backend's active Python executable:

```text
<active-python> -m mcp_server.server
```

Override it only when needed:

```env
GITHUB_MCP_COMMAND=python
GITHUB_MCP_ARGS=-m mcp_server.server
```

Available MCP tools are:

- `list_repository_files(owner, repository, branch)`
- `get_file_content(owner, repository, path, branch)`
- `get_repository_info(owner, repository)`
- `search_repository(owner, repository, query, branch)`

Set `GITHUB_TOKEN=your_github_token_here` in the untracked backend `.env` for private repositories or higher rate limits. It is forwarded only to the custom MCP child process, used as a Bearer token by that server, and is never returned, logged, or placed in API responses. Public repositories work without a token where GitHub permits it.

`POST /api/mcp/github` accepts `owner/repository` or a GitHub URL and an optional branch. It indexes only the shared supported text extensions, ignores build/vendor/IDE directories, never clones a repository, and preserves GitHub metadata (`source_type`, repository, branch, path, language, and line range) in Chroma.

### Troubleshooting

- Ensure MCP is enabled with `MCP_ENABLED=true` and the Python environment has `mcp` installed.
- A 401 means the token is missing, invalid, or lacks repository access; a 403 means the repository is inaccessible; a 429 means GitHub rate limiting.
- A 502 means the custom stdio child could not start or complete its MCP handshake. Run `python -m mcp_server.server` from `backend/` to check its environment.
- A 503 means the configured Python command is unavailable or MCP is disabled.
