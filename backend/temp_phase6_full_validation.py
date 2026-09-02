from pathlib import Path

import asyncio
import httpx

from app import app
from services.pdf_extractor import extract_text_from_pdf

PDF_PATH = Path("temp_test.pdf")


def build_minimal_pdf(path: Path, text: str = "Hello PDF text") -> None:
    content_stream = f"BT\n/F1 24 Tf\n100 700 Td\n({text}) Tj\nET\n".encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        b"4 0 obj\n<< /Length " + str(len(content_stream)).encode("latin-1") + b" >>\nstream\n" + content_stream + b"endstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    pdf_header = b"%PDF-1.4\n"
    offsets = []
    current_offset = len(pdf_header)
    for obj in objects:
        offsets.append(current_offset)
        current_offset += len(obj)

    xref_header = b"xref\n0 6\n"
    xref_entries = [b"0000000000 65535 f \n"] + [f"{offset:010d} 00000 n \n".encode("latin-1") for offset in offsets]
    trailer = b"trailer\n<< /Size 6 /Root 1 0 R >>\n"
    startxref = f"startxref\n{current_offset}\n%%EOF\n".encode("latin-1")

    pdf_bytes = pdf_header + b"".join(objects) + xref_header + b"".join(xref_entries) + trailer + startxref
    path.write_bytes(pdf_bytes)


if __name__ == "__main__":
    build_minimal_pdf(PDF_PATH)
    print("Built PDF", PDF_PATH.exists(), PDF_PATH.stat().st_size)

    extracted = extract_text_from_pdf(PDF_PATH)
    print("Extracted text:", repr(extracted["text"]))

    transport = httpx.ASGITransport(app=app)
    async def run_requests():
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            with PDF_PATH.open("rb") as pdf_file:
                response = await client.post(
                    "/api/upload",
                    files={"files": (PDF_PATH.name, pdf_file, "application/pdf")},
                )
            print("Upload status", response.status_code)
            print("Upload response", response.json())

            response = await client.post("/api/retrieve", json={"query": "Hello"})
            print("Retrieve status", response.status_code)
            print("Retrieve response", response.json())

    asyncio.run(run_requests())
