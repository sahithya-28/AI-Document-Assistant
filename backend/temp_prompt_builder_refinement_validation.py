from rag.prompt_builder import PromptBuilder
from rag.models import RetrievedChunk, Chunk


def make_retrieved_chunk(
    source: str,
    page_number: int | None,
    text: str,
    chunk_id: str,
    extra_metadata: dict | None = None,
) -> RetrievedChunk:
    chunk = Chunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        document_name=source,
        page_number=page_number,
        text=text,
        start_index=0,
        chunk_length=len(text),
        source=source,
        metadata=extra_metadata or {},
    )
    return RetrievedChunk(chunk=chunk, distance=0.5)


def run_validation():
    builder = PromptBuilder(max_retrieved_chunks=5, max_length=4096, max_size=256000)

    scenarios = [
        {
            "name": "pdf metadata",
            "question": "What is described in the PDF?",
            "chunks": [
                make_retrieved_chunk(
                    source="Employee_Handbook.pdf",
                    page_number=12,
                    text="Authentication is described in section 5.",
                    chunk_id="pdf-1",
                ),
            ],
        },
        {
            "name": "java source metadata",
            "question": "How does the login controller behave?",
            "chunks": [
                make_retrieved_chunk(
                    source="src/controller/AuthController.java",
                    page_number=None,
                    text="public ResponseEntity login(...) { ... }",
                    chunk_id="java-1",
                    extra_metadata={
                        "Language": "Java",
                        "Lines": "42-71",
                    },
                ),
            ],
        },
        {
            "name": "markdown metadata",
            "question": "What is the project about?",
            "chunks": [
                make_retrieved_chunk(
                    source="README.md",
                    page_number=None,
                    text="Project overview and goals.",
                    chunk_id="md-1",
                    extra_metadata={
                        "Language": "Markdown",
                    },
                ),
            ],
        },
        {
            "name": "minimal metadata",
            "question": "What does this snippet say?",
            "chunks": [
                make_retrieved_chunk(
                    source="Unknown",
                    page_number=None,
                    text="Short snippet without many fields.",
                    chunk_id="minimal-1",
                ),
            ],
        },
    ]

    for scenario in scenarios:
        print("SCENARIO:", scenario["name"])
        prompt = builder.build_prompt(scenario["question"], scenario["chunks"])
        print(prompt)
        print("=" * 80)


if __name__ == "__main__":
    run_validation()
