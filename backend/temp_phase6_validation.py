import sys
from pathlib import Path

sys.path.append(r'C:\Users\tsahi\Downloads\document_assistant\backend')
from services.pdf_extractor import extract_text_from_pdf
from rag.chunker import ChunkService, ChunkConfig
from rag.embeddings import EmbeddingService
from rag.models import Chunk
from rag.vector_store import VectorStoreService

p = Path('temp_test.pdf')
p.write_bytes(b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n4 0 obj\n<< /Length 44 >>\nstream\nBT\n/F1 12 Tf\n72 180 Td\n(Hello PDF text) Tj\nET\nendstream\nendobj\n5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\nxref\n0 6\n0000000000 65535 f \n0000000010 00000 n \n0000000061 00000 n \n0000000122 00000 n \n0000000247 00000 n \n0000000332 00000 n \nTrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n420\n%%EOF\n')
print('pdf written', p.exists())
e = extract_text_from_pdf(p)
print('text', repr(e['text']))
chunks = ChunkService(ChunkConfig(chunk_size=20, chunk_overlap=5)).chunk_text(e['text'])
print('chunks', len(chunks), chunks[0].text if chunks else None)
norm = [Chunk(chunk_id=f'id{i+1}', document_id='doc1', document_name='test.pdf', page_number=None, text=c.text, start_index=c.start_index, chunk_length=c.chunk_length, source='test.pdf', metadata={}) for i,c in enumerate(chunks)]
emb = EmbeddingService().embed_chunks(norm)
print('embedded count', len(emb))
vs = VectorStoreService()
vs.index_embedded_chunks(emb)
print('stored')
query_vec = EmbeddingService().embed_text('Hello PDF')
ret = vs.similarity_search_chunks(query_vec, n_results=1)
print('retrieved', len(ret), ret[0].chunk.text, ret[0].score)
