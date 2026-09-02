"""Official Filesystem MCP Server adapter, restricted to ``FILESYSTEM_ROOT``."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from config import FILESYSTEM_ROOT, MAX_FOLDER_DEPTH, MAX_REPOSITORY_FILES, MAX_REPOSITORY_SIZE
from mcp_sources.client import MCPClientError, call_tool_text, open_stdio_session
from services.project_ingestion import IGNORED_DIRECTORIES, ProjectFile, SUPPORTED_EXTENSIONS


class FilesystemMCPClient:
    """Read projects through @modelcontextprotocol/server-filesystem only."""

    def __init__(self, filesystem_root: Path = FILESYSTEM_ROOT) -> None:
        self.filesystem_root = filesystem_root.resolve()

    async def scan_folder(self, folder_path: str) -> tuple[Path, list[ProjectFile], int]:
        path = Path(folder_path).expanduser().resolve()
        if not self.filesystem_root.is_dir():
            raise ValueError("FILESYSTEM_ROOT does not exist or is not accessible.")
        if not path.is_dir() or path.is_symlink():
            raise ValueError("The supplied folder does not exist or is not accessible.")
        if not _is_within(path, self.filesystem_root):
            raise ValueError("The supplied folder is outside FILESYSTEM_ROOT.")
        if len(path.relative_to(self.filesystem_root).parts) > MAX_FOLDER_DEPTH:
            raise ValueError("The supplied folder exceeds the configured maximum depth.")

        # cmd /c is the documented Windows invocation for the official server.
        command = "cmd" if os.name == "nt" else "npx"
        args = ["/c", "npx", "-y", "@modelcontextprotocol/server-filesystem", str(self.filesystem_root)] if command == "cmd" else ["-y", "@modelcontextprotocol/server-filesystem", str(self.filesystem_root)]
        excludes = [f"**/{name}/**" for name in IGNORED_DIRECTORIES]
        async with open_stdio_session(command, args) as session:
            tree_text = await call_tool_text(session, "directory_tree", {"path": str(path), "excludePatterns": excludes})
            try:
                tree = json.loads(tree_text)
            except json.JSONDecodeError as exc:
                raise MCPClientError("Filesystem MCP server returned an invalid directory tree.") from exc
            paths, skipped = _supported_paths(tree, path)
            if len(paths) > MAX_REPOSITORY_FILES:
                raise ValueError("Folder exceeds the configured file limit.")
            files: list[ProjectFile] = []
            total_size = 0
            for file_path in paths:
                text = await call_tool_text(session, "read_text_file", {"path": str(file_path)})
                encoded_size = len(text.encode("utf-8"))
                if total_size + encoded_size > MAX_REPOSITORY_SIZE or not text.strip():
                    skipped += 1
                    continue
                total_size += encoded_size
                relative = file_path.relative_to(path).as_posix()
                files.append(ProjectFile(relative, text, SUPPORTED_EXTENSIONS[file_path.suffix.lower()]))
        return path, files, skipped


def _supported_paths(tree: list[dict[str, Any]], root: Path, prefix: Path = Path(), depth: int = 0) -> tuple[list[Path], int]:
    if depth > MAX_FOLDER_DEPTH:
        return [], 1
    paths: list[Path] = []
    skipped = 0
    for entry in tree:
        name, entry_type = entry.get("name"), entry.get("type")
        if not isinstance(name, str) or entry_type not in {"file", "directory"}:
            skipped += 1
            continue
        current = prefix / name
        if entry_type == "directory":
            child_paths, child_skipped = _supported_paths(entry.get("children", []), root, current, depth + 1)
            paths.extend(child_paths)
            skipped += child_skipped
        elif current.suffix.lower() in SUPPORTED_EXTENSIONS:
            paths.append(root / current)
        else:
            skipped += 1
    return paths, skipped


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
