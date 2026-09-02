from pathlib import Path


def ensure_upload_dir(upload_dir: Path) -> None:
    """Ensure that the upload directory exists."""
    upload_dir.mkdir(parents=True, exist_ok=True)


def save_upload_file(upload_dir: Path, filename: str, file_bytes: bytes) -> Path:
    """Save uploaded file bytes to the upload directory."""
    destination = upload_dir / Path(filename).name
    with destination.open("wb") as buffer:
        buffer.write(file_bytes)
    return destination
