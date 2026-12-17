from langchain_core.documents import Document
from src.knowledgehub.ingestion.chunking import chunk_documents, CHUNK_SIZE


def make_doc():
    return Document(page_content="Cover applies. " * 200,
                    metadata={"document_id": "POL-001", "source_type": "policy"})


def test_chunks_keep_metadata():
    chunks = chunk_documents([make_doc()])
    assert len(chunks) > 1
    assert all(c.metadata["document_id"] == "POL-001" for c in chunks)


def test_chunks_not_longer_than_size():
    chunks = chunk_documents([make_doc()])
    assert all(len(c.page_content) <= CHUNK_SIZE for c in chunks)