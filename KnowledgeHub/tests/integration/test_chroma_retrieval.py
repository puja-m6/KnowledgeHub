from src.knowledgehub.ingestion.loaders import load_documents, normalise_documents
from src.knowledgehub.ingestion.chunking import chunk_documents
from src.knowledgehub.ingestion.indexer import index_documents, vectorstore


def test_reopen_and_get_known_chunk():
    result = vectorstore.get(ids=["POL-001-chunk-0"])
    assert len(result["ids"]) == 1
    assert result["metadatas"][0]["document_id"] == "POL-001"
    assert result["documents"][0].strip() != ""


def test_reingestion_adds_no_duplicates():
    docs, _ = load_documents()
    chunks = chunk_documents(normalise_documents(docs))
    before = len(vectorstore.get()["ids"])
    index_documents(chunks)
    assert len(vectorstore.get()["ids"]) == before