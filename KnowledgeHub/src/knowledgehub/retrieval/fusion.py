from langchain_classic.retrievers import EnsembleRetriever
from src.knowledgehub.retrieval.dense import dense_retriever
from src.knowledgehub.retrieval.lexical import bm25_retriever

hybrid_retriever = EnsembleRetriever(
    retrievers=[dense_retriever, bm25_retriever],
    c=60,               # RRF k = 60
    id_key="chunk_id",  # removes duplicate chunks
)