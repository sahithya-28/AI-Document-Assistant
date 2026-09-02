from pathlib import Path
from typing import Dict, List

from pypdf import PdfReader


def extract_text_from_pdf(file_path: Path, include_full_text: bool = True) -> Dict[str, object]:
    reader = PdfReader(file_path)
    pages = len(reader.pages)
    page_texts: List[str] = [] if include_full_text else None
    page_sources: List[Dict[str, object]] = []

    for page_number, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text() or ""
        if page_texts is not None:
            page_texts.append(page_text)
        page_sources.append(
            {
                "page_number": page_number,
                "text": page_text,
            }
        )

    return {
        "filename": file_path.name,
        "pages": pages,
        "text": "\n\n".join(page_texts).strip() if page_texts is not None else "",
        "page_sources": page_sources,
    }
