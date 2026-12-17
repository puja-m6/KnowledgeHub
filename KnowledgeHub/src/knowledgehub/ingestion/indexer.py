from collections import Counter
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from src.knowledgehub.ingestion.loaders import load_documents, normalise_documents
from src.knowledgehub.ingestion.chunking import chunk_documents
from pathlib import Path

load_dotenv()   # reads GOOGLE_API_KEY from .env

EMBED_MODEL = "gemini-embedding-001"
COLLECTION_NAME = "knowledgehub_claims"
ROOT = Path(__file__).resolve().parents[3]
CHROMA_PATH = str(ROOT / "storage" / "chroma_db")

embeddings = GoogleGenerativeAIEmbeddings(model=f"models/{EMBED_MODEL}")

vectorstore = Chroma(
    collection_name=COLLECTION_NAME,
    embedding_function=embeddings,
    persist_directory=CHROMA_PATH,
    collection_metadata={"hnsw:space": "cosine"},
)


def index_documents(chunks):
    counts = {}
    ids = []
    for chunk in chunks:
        doc_id = chunk.metadata["document_id"]
        counts[doc_id] = counts.get(doc_id, 0) + 1
        chunk_id = f"{doc_id}-chunk-{counts[doc_id] - 1}"   # e.g. POL-001-chunk-0
        ids.append(chunk_id)
        chunk.metadata["chunk_id"] = chunk_id               # save the ID text, not the chunk

    vectorstore.add_documents(chunks, ids=ids)   # same ID overwrites, so no duplicates
    return len(chunks)


def reindex_document(document_id):
    docs, errors = load_documents()
    docs = [d for d in docs if d.metadata["document_id"] == document_id]
    if not docs:
        return f"{document_id} not found or rejected"

    old_ids = vectorstore.get(where={"document_id": document_id})["ids"]
    vectorstore.delete(ids=old_ids)                          # remove old chunks
    return index_documents(chunk_documents(normalise_documents(docs)))


def get_ingestion_report(errors):
    metadatas = vectorstore.get()["metadatas"]
    documents = {(m["document_id"], m["source_type"]) for m in metadatas}
    pages = {(m["document_id"], m["page"]) for m in metadatas}

    return {
        "documents": len(documents),
        "pages": len(pages),
        "chunks": len(metadatas),
        "documents_by_source_type": dict(Counter(t for _, t in documents)),
        "chunks_by_source_type": dict(Counter(m["source_type"] for m in metadatas)),
        "skipped_files_and_errors": errors,
        "embedding_model": EMBED_MODEL,
        "collection": COLLECTION_NAME,
        "path": CHROMA_PATH,
    }
