from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever
from src.knowledgehub.ingestion.indexer import vectorstore

data = vectorstore.get()

chunks = []
for text, metadata in zip(data["documents"], data["metadatas"]):
    chunks.append(Document(page_content=text, metadata=metadata))

bm25_retriever = BM25Retriever.from_documents(chunks, k=8)