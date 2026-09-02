from pathlib import Path
import asyncio
import httpx

from app import app
from services.pdf_extractor import extract_text_from_pdf

PDF_PATHS = [Path("temp_doc_a.pdf"), Path("temp_doc_b.pdf"), Path("temp_doc_c.pdf")]
DOCUMENT_TEXTS = [
    "Document A page one content.\n\nSecond paragraph on A.",
    "Document B page one content with unique B terms.\n\nAdditional B text.",
    "Document C page one content with unique C terms.\n\nExtra C text.",
]


def build_minimal_pdf(path: Path, text: str) -> None:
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


async def run_validation():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        for path, text in zip(PDF_PATHS, DOCUMENT_TEXTS):
            build_minimal_pdf(path, text)
            assert path.exists()
            print(f"Built {path}")

        for path in PDF_PATHS:
            with path.open("rb") as pdf_file:
                response = await client.post(
                    "/api/upload",
                    files={"files": (path.name, pdf_file, "application/pdf")},
                )
            print(path.name, response.status_code, response.json())

        query_tests = [
            ("unique B terms", "Document B"),
            ("unique C terms", "Document C"),
            ("Document A page one", "Document A"),
            ("nothing matches at all", None),
        ]

        for query, expected in query_tests:
            response = await client.post("/api/retrieve", json={"query": query})
            print("QUERY", query)
            print(response.status_code, response.json())


if __name__ == "__main__":
    asyncio.run(run_validation())
