"""Safe ZIP extraction and source-project scanning for the existing RAG ingestion flow."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Dict, Iterator, List, Set, Tuple

from config import MAX_ZIP_ARCHIVE_ENTRIES, MAX_ZIP_FILES, MAX_ZIP_UNCOMPRESSED_SIZE, TEMP_DIRECTORY
from logger import logger

SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".java": "Java", ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".jsx": "JavaScript", ".tsx": "TypeScript", ".json": "JSON", ".xml": "XML",
    ".yml": "YAML", ".yaml": "YAML", ".properties": "Properties", ".sql": "SQL",
    ".md": "Markdown", ".txt": "Text", ".html": "HTML", ".css": "CSS",
}
IGNORED_DIRECTORIES: Set[str] = {
    "node_modules", "venv", ".venv", ".git", "target", "build", "dist",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
    "coverage", ".next", ".nuxt", ".idea", ".vscode",
}


class ProjectIngestionError(ValueError):
    """Raised when an uploaded ZIP cannot safely be scanned."""


@dataclass(frozen=True)
class ProjectFile:
    """A supported text file discovered in an uploaded project archive."""

    relative_path: str
    text: str
    language: str


def is_supported_upload(filename: str) -> bool:
    """Return whether a filename is a supported PDF or ZIP upload."""
    return Path(filename).suffix.lower() in {".pdf", ".zip"}


@contextmanager
def temporary_project_directory(zip_path: Path) -> Iterator[Path]:
    """Yield a safely extracted temporary project directory, then remove it.

    Raises:
        ProjectIngestionError: If the archive is malformed, unsafe, or exceeds
            configured file-count or uncompressed-size limits.
    """
    try:
        archive = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise ProjectIngestionError("The uploaded ZIP file is invalid.") from exc

    if TEMP_DIRECTORY is not None:
        TEMP_DIRECTORY.mkdir(parents=True, exist_ok=True)
    with archive, tempfile.TemporaryDirectory(
        prefix="document_assistant_zip_", dir=str(TEMP_DIRECTORY) if TEMP_DIRECTORY else None,
    ) as temp_dir:
        members = archive.infolist()
        if len(members) > MAX_ZIP_ARCHIVE_ENTRIES:
            raise ProjectIngestionError("The ZIP contains too many archive entries.")
        if sum(member.file_size for member in members) > MAX_ZIP_UNCOMPRESSED_SIZE:
            raise ProjectIngestionError("The ZIP exceeds the allowed uncompressed size.")

        # Every member is validated before filtering. Only files that can
        # become ProjectFiles consume the processing limit or are extracted.
        indexable_members: list[zipfile.ZipInfo] = []
        for member in members:
            _validate_zip_member(member)
            if _is_indexable_zip_member(member):
                indexable_members.append(member)
        if len(indexable_members) > MAX_ZIP_FILES:
            raise ProjectIngestionError(
                f"ZIP contains too many indexable files. Maximum allowed: {MAX_ZIP_FILES}."
            )
        skipped_members = sum(not member.is_dir() for member in members) - len(indexable_members)
        logger.info(
            "ZIP archive filtering completed: %d indexable files, %d skipped entries",
            len(indexable_members),
            skipped_members,
        )

        destination = Path(temp_dir)
        for member in indexable_members:
            target = destination.joinpath(*_safe_member_path(member).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
        logger.info("ZIP extracted to temporary workspace")
        yield destination


def scan_project(root: Path) -> Tuple[List[ProjectFile], int]:
    """Recursively return supported non-binary project files and skipped count."""
    project_files: List[ProjectFile] = []
    skipped = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.is_symlink():
            skipped += 1
            continue
        relative = path.relative_to(root)
        if any(part in IGNORED_DIRECTORIES for part in relative.parts):
            skipped += 1
            continue
        language = SUPPORTED_EXTENSIONS.get(path.suffix.lower())
        if language is None:
            skipped += 1
            continue
        try:
            content = path.read_bytes()
            if b"\x00" in content:
                skipped += 1
                continue
            text = content.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            skipped += 1
            continue
        if not text.strip():
            skipped += 1
            continue
        project_files.append(ProjectFile(relative.as_posix(), text, language))
    logger.info("Project scan completed: %d files accepted, %d skipped", len(project_files), skipped)
    return project_files, skipped


def _validate_zip_member(member: zipfile.ZipInfo) -> None:
    """Reject ZIP-slip paths and archive symlinks before extraction."""
    path = _safe_member_path(member)
    if path.is_absolute() or ".." in path.parts or any(part.endswith(":") for part in path.parts):
        raise ProjectIngestionError("The ZIP contains an unsafe file path.")
    unix_mode = member.external_attr >> 16
    if unix_mode and (unix_mode & 0o170000) == 0o120000:
        raise ProjectIngestionError("The ZIP contains unsupported symbolic links.")


def _is_indexable_zip_member(member: zipfile.ZipInfo) -> bool:
    """Return whether a validated member can be safely scanned as source text."""
    if member.is_dir():
        return False
    path = _safe_member_path(member)
    return (
        not any(part in IGNORED_DIRECTORIES for part in path.parts)
        and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def _safe_member_path(member: zipfile.ZipInfo) -> PurePosixPath:
    """Normalize archive separators before validating or writing a member path."""
    return PurePosixPath(member.filename.replace("\\", "/"))
