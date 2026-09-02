"""Mocked unit and route-integration coverage for Phase 8.1 stability work."""

from __future__ import annotations

import json
import asyncio
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

from fastapi import HTTPException
from starlette.datastructures import UploadFile

from rag.embeddings import EmbeddingService
from rag.models import Chunk, RetrievedChunk
from rag.prompt_builder import PromptBuilder
from rag.retriever import RetrieverService
from rag.vector_store import VectorStoreService
from routes import ask, retrieve, upload
from services.project_ingestion import ProjectIngestionError, scan_project, temporary_project_directory
from services import project_ingestion
from services.conversation_memory import ConversationMemoryService
from services.gemini_service import (
    GeminiAuthenticationError,
    GeminiService,
    GeminiTimeoutError,
)


class Phase81UnitTests(unittest.TestCase):
    """Validate lazy services and provider behavior without external calls."""

    def test_embedding_service_is_lazy(self) -> None:
        service = EmbeddingService()
        self.assertFalse(service.is_ready)

    def test_vector_store_is_lazy(self) -> None:
        service = VectorStoreService()
        self.assertFalse(service.is_connected)

    def test_prompt_builder_returns_grounded_prompt(self) -> None:
        chunk = Chunk("c1", "d1", "handbook.pdf", 1, "SSO is required.", 0, 16, "handbook.pdf")
        prompt = PromptBuilder(max_length=5000).build_prompt("How do I sign in?", [RetrievedChunk(chunk)])
        self.assertIn("SSO is required.", prompt)
        self.assertIn("How do I sign in?", prompt)

    def test_retriever_uses_injected_dependencies(self) -> None:
        embedding = Mock(embed_text=Mock(return_value=[0.1, 0.2]))
        vector = Mock(similarity_search_chunks=Mock(return_value=[]))
        self.assertEqual(RetrieverService(embedding, vector).retrieve("question"), [])
        embedding.embed_text.assert_called_once_with("question")

    def test_gemini_retries_transient_failure(self) -> None:
        response = Mock(text="answer")
        generate = Mock(side_effect=[RuntimeError("connection reset"), response])
        client = Mock(models=Mock(generate_content=generate))
        sleeps: list[float] = []
        service = GeminiService(client=client, max_retries=1, retry_base_seconds=0.1, sleep=sleeps.append)
        self.assertEqual(service.generate("grounded prompt"), "answer")
        self.assertEqual(sleeps, [0.1])

    def test_gemini_never_retries_invalid_key(self) -> None:
        generate = Mock(side_effect=RuntimeError("API_KEY_INVALID"))
        client = Mock(models=Mock(generate_content=generate))
        with self.assertRaises(GeminiAuthenticationError):
            GeminiService(client=client, max_retries=3, sleep=Mock()).generate("grounded prompt")
        self.assertEqual(generate.call_count, 1)

    def test_conversation_memory_trims_and_clears_sessions(self) -> None:
        memory = ConversationMemoryService(max_messages=4, timeout_seconds=60)
        first_session = memory.get_or_create_session()
        second_session = memory.get_or_create_session()
        memory.append_exchange(first_session, "first", "answer one")
        memory.append_exchange(first_session, "second", "answer two")
        self.assertEqual([message.message for message in memory.recent_messages(first_session)], ["first", "answer one", "second", "answer two"])
        memory.append_exchange(first_session, "third", "answer three")
        self.assertEqual([message.message for message in memory.recent_messages(first_session)], ["second", "answer two", "third", "answer three"])
        self.assertEqual(memory.recent_messages(second_session), [])
        self.assertTrue(memory.clear_session(first_session))
        self.assertIsNone(memory.get_session_history(first_session))

    def test_prompt_builder_places_history_before_current_question(self) -> None:
        memory = ConversationMemoryService()
        session_id = memory.get_or_create_session()
        memory.append_exchange(session_id, "What is SSO?", "Single sign-on.")
        chunk = Chunk("c1", "d1", "handbook.pdf", 1, "SSO is required.", 0, 16, "handbook.pdf")
        prompt = PromptBuilder(max_length=5000).build_prompt("Which class implements it?", [RetrievedChunk(chunk)], memory.recent_messages(session_id))
        self.assertLess(prompt.index("Recent conversation:"), prompt.index("Question:\nWhich class implements it?"))


class Phase81RouteIntegrationTests(unittest.TestCase):
    """Exercise API handlers with mocked external services and stable outputs."""

    def setUp(self) -> None:
        self.chunk = RetrievedChunk(
            Chunk("chunk-1", "doc-1", "handbook.pdf", 2, "Authentication uses SSO.", 0, 24, "handbook.pdf")
        )

    def test_ask_complete_pipeline(self) -> None:
        retriever = Mock(retrieve=Mock(return_value=[self.chunk]))
        builder = Mock(build_prompt=Mock(return_value="prompt-builder-output"))
        gemini = Mock(generate=Mock(return_value="Authentication uses SSO."))
        ask.get_retriever_service, ask.get_prompt_builder, ask.get_gemini_service = (
            Mock(return_value=retriever), Mock(return_value=builder), Mock(return_value=gemini)
        )
        payload = json.loads(ask.ask_question({"question": "How does authentication work?"}).body)
        self.assertEqual(payload["answer"], "Authentication uses SSO.")
        self.assertEqual(payload["sources"][0]["page_number"], 2)
        gemini.generate.assert_called_once_with("prompt-builder-output")

    def test_empty_retrieval_bypasses_gemini(self) -> None:
        gemini = Mock()
        ask.get_retriever_service = Mock(return_value=Mock(retrieve=Mock(return_value=[])))
        ask.get_gemini_service = Mock(return_value=gemini)
        payload = json.loads(ask.ask_question({"question": "missing"}).body)
        self.assertEqual(payload["sources"], [])
        gemini.generate.assert_not_called()

    def test_timeout_and_invalid_key_are_mapped(self) -> None:
        ask.get_retriever_service = Mock(return_value=Mock(retrieve=Mock(return_value=[self.chunk])))
        ask.get_prompt_builder = Mock(return_value=Mock(build_prompt=Mock(return_value="prompt")))
        ask.get_gemini_service = Mock(return_value=Mock(generate=Mock(side_effect=GeminiTimeoutError("timeout"))))
        with self.assertRaises(HTTPException) as timeout:
            ask.ask_question({"question": "question"})
        self.assertEqual(timeout.exception.status_code, 504)

        ask.get_gemini_service = Mock(return_value=Mock(generate=Mock(side_effect=GeminiAuthenticationError("bad key"))))
        with self.assertRaises(HTTPException) as invalid_key:
            ask.ask_question({"question": "question"})
        self.assertEqual(invalid_key.exception.status_code, 502)

    def test_retrieve_route_keeps_existing_response_shape(self) -> None:
        retrieve.get_retriever_service = Mock(return_value=Mock(retrieve=Mock(return_value=[])))
        payload = json.loads(retrieve.retrieve_chunks({"query": "missing"}).body)
        self.assertEqual(payload["results"], [])

    def test_upload_pipeline_uses_shared_services(self) -> None:
        embedding = Mock(embed_chunks=Mock(return_value=[]))
        vector_store = Mock()
        upload.get_embedding_service = Mock(return_value=embedding)
        upload.get_vector_store_service = Mock(return_value=vector_store)
        upload.ensure_upload_dir = Mock()
        upload.save_upload_file = Mock(return_value=Path("uploads/handbook.pdf"))
        upload.extract_text_from_pdf = Mock(
            return_value={
                "filename": "handbook.pdf",
                "pages": 1,
                "text": "Authentication uses SSO.",
                "page_sources": [{"page_number": 1, "text": "Authentication uses SSO."}],
            }
        )
        file = UploadFile(filename="handbook.pdf", file=io.BytesIO(b"test"))
        response = asyncio.run(upload.upload_documents([file]))
        self.assertEqual(json.loads(response.body)["status"], "success")
        embedding.embed_chunks.assert_called_once()
        vector_store.index_embedded_chunks.assert_called_once()

    def test_zip_project_scanning_and_chunk_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "project.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("src/auth.py", "def login():\n    return True\n")
                archive.writestr("README.md", "# Project\n")
                archive.writestr("node_modules/ignored.js", "ignored")
                archive.writestr("image.png", b"\x89PNG\x00")
            with temporary_project_directory(zip_path) as extracted:
                project_files, skipped = scan_project(extracted)
            self.assertEqual({project.relative_path for project in project_files}, {"src/auth.py", "README.md"})
            self.assertEqual(skipped, 0)
            chunks, response = upload._ingest_zip(zip_path, "project.zip")
            self.assertEqual(response["files_indexed"], 2)
            source_chunk = next(chunk for chunk in chunks if chunk.metadata["file_path"] == "src/auth.py")
            self.assertEqual(source_chunk.metadata["language"], "Python")
            self.assertEqual(source_chunk.metadata["start_line"], 1)

    def test_zip_path_traversal_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "unsafe.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("..\\outside.py", "unsafe")
            with self.assertRaises(ProjectIngestionError):
                with temporary_project_directory(zip_path):
                    pass

    def test_zip_absolute_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "unsafe.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("/outside.py", "unsafe")
            with self.assertRaises(ProjectIngestionError):
                with temporary_project_directory(zip_path):
                    pass

    def test_zip_filters_generated_directories_before_enforcing_indexable_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "project.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("src/main.py", "print('safe')\n")
                archive.writestr("node_modules/library/index.js", "ignored")
                archive.writestr(".git/objects/blob", "ignored")
                archive.writestr("__pycache__/main.pyc", b"ignored")
                archive.writestr("assets/image.png", b"png")
            original_limit = project_ingestion.MAX_ZIP_FILES
            project_ingestion.MAX_ZIP_FILES = 1
            try:
                with temporary_project_directory(zip_path) as extracted:
                    project_files, skipped = scan_project(extracted)
            finally:
                project_ingestion.MAX_ZIP_FILES = original_limit
            self.assertEqual(project_files, [project_ingestion.ProjectFile("src/main.py", "print('safe')\n", "Python")])
            self.assertEqual(skipped, 0)

    def test_zip_indexable_file_limit_remains_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = Path(temp_dir) / "too-many.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("src/one.py", "one")
                archive.writestr("src/two.py", "two")
            original_limit = project_ingestion.MAX_ZIP_FILES
            project_ingestion.MAX_ZIP_FILES = 1
            try:
                with self.assertRaisesRegex(ProjectIngestionError, "too many indexable files"):
                    with temporary_project_directory(zip_path):
                        pass
            finally:
                project_ingestion.MAX_ZIP_FILES = original_limit
