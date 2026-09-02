from pathlib import Path
from rag.prompt_builder import PromptBuilder
from rag.models import RetrievedChunk, Chunk


def make_retrieved_chunk(document_name: str, page_number: int, text: str, chunk_id: str) -> RetrievedChunk:
    chunk = Chunk(
        chunk_id=chunk_id,
        document_id=f"doc-{document_name}",
        document_name=document_name,
        page_number=page_number,
        text=text,
        start_index=0,
        chunk_length=len(text),
        source=document_name,
        metadata={},
    )
    return RetrievedChunk(chunk=chunk, distance=0.5)


def run_scenarios():
    prompt_builder = PromptBuilder(max_retrieved_chunks=5, max_length=4096, max_size=256000)

    scenarios = [
        {
            "name": "question in context",
            "question": "What is the unique B term?",
            "chunks": [
                make_retrieved_chunk("DocumentB.pdf", 1, "Document B page one content with unique B terms.", "b1"),
            ],
        },
        {
            "name": "question not in context",
            "question": "What is the security policy?",
            "chunks": [
                make_retrieved_chunk("DocumentA.pdf", 1, "This page describes general company information.", "a1"),
            ],
        },
        {
            "name": "multiple retrieved chunks",
            "question": "How does authentication work?",
            "chunks": [
                make_retrieved_chunk("Employee_Handbook.pdf", 12, "Authentication is described in section 5.", "a2"),
                make_retrieved_chunk("Security_Policy.pdf", 5, "The policy requires MFA.", "b2"),
            ],
        },
        {
            "name": "multiple documents",
            "question": "What are the onboarding steps?",
            "chunks": [
                make_retrieved_chunk("Onboarding.pdf", 2, "Step 1: complete paperwork.", "c1"),
                make_retrieved_chunk("HR_Guide.pdf", 3, "Step 2: attend orientation.", "d1"),
            ],
        },
    ]

    for scenario in scenarios:
        print("SCENARIO:", scenario["name"])
        prompt = prompt_builder.build_prompt(scenario["question"], scenario["chunks"])
        print(prompt)
        print("=" * 80)


if __name__ == "__main__":
    run_scenarios()
