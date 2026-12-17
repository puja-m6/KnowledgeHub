from src.knowledgehub.retrieval.dense import dense_retriever
from src.knowledgehub.retrieval.lexical import bm25_retriever
from src.knowledgehub.retrieval.fusion import hybrid_retriever
from src.knowledgehub.retrieval.filters import make_filters, apply_filters
# from src.knowledgehub.retrieval.reranker import rerank   # reranker skipped for now


def get_ids(docs):
    ids = []
    for doc in docs:
        ids.append(doc.metadata["chunk_id"])
    return ids


def retrieve(question, method="hybrid", top_k=5, source_types=None, role=None):
    if method == "dense":
        docs = dense_retriever.invoke(question)
    elif method == "bm25":
        docs = bm25_retriever.invoke(question)
    else:
        docs = hybrid_retriever.invoke(question)[:8]
    # if method == "hybrid_rerank":
    #     before = docs
    #     docs = rerank(question, docs)
    #     print("Before reranking:", get_ids(before))
    #     print("After reranking: ", get_ids(docs))

    filters = make_filters(role)
    docs = apply_filters(docs, filters)

    if source_types:
        kept = []
        for doc in docs:
            if doc.metadata["source_type"] in source_types:
                kept.append(doc)
        docs = kept

    return docs[:top_k]