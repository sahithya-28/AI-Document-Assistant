from __future__ import annotations

from typing import Dict

PROMPT_SYSTEM_INSTRUCTIONS = (
    "You are an AI assistant.\n"
    "Answer ONLY using the supplied context.\n"
    "If the answer is not available in the context, reply:\n"
    '"I don\'t know based on the uploaded documents."\n'
    "Never hallucinate.\n"
    "Never use prior knowledge.\n"
)

PROMPT_CONTEXT_HEADER = "Context:\n"
PROMPT_CONTEXT_BLOCK = (
    "{context_fields}"
    "Content:\n{text}\n"
    "---\n"
)

PROMPT_QUESTION_HEADER = "Question:\n{question}\n"
PROMPT_CONVERSATION_HEADER = "Recent conversation:\n"
PROMPT_CONVERSATION_BLOCK = "{role}:\n{message}\n"

PROMPT_RESPONSE_INSTRUCTIONS = (
    "Instructions:\n"
    "Answer using only the retrieved context.\n"
    "Do not invent information.\n"
    "Mention document names and page numbers whenever possible.\n"
    "If the answer cannot be derived from the provided context, reply:\n"
    '"I don\'t know based on the uploaded documents."\n'
)

PROMPT_TEMPLATE = (
    "{system_instructions}\n"
    "{context_header}"
    "{context_blocks}"
    "{conversation_history}"
    "{question_header}"
    "{response_instructions}"
)
