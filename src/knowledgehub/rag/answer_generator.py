from src.knowledgehub.retrieval.retriever import retrieve
from src.knowledgehub.retrieval.filters import make_filters
from src.knowledgehub.rag.chain import rag_chain
from src.knowledgehub.rag.citations import format_context, get_citations
from src.knowledgehub.memory.conversation import add_message, build_search_query, get_history
from src.knowledgehub.reliability.retry import TIMEOUTS, safe_call


UNAVAILABLE_MESSAGE = "Answer generation is unavailable. The passages below were retrieved, but no answer was generated."


class SearchUnavailable(Exception):
    """Retrieval failed after its retries. The API route turns this into a 503."""

    
def format_history(session_id, last_n=20):
    messages = get_history(session_id, last_n) if session_id else []
    return "\n".join(f"{m['role']}: {m['text']}" for m in messages) or "(none)"


def answer_question(question, method="hybrid", top_k=5, source_types=None, role=None, session_id=None):
    ref = session_id or "query"
    search_query = build_search_query(session_id, question)
    docs = safe_call("retrieve", ref, retrieve, search_query, method, top_k, source_types, role,
                     timeout=TIMEOUTS["retrieval"])
    if isinstance(docs, dict):   # safe_call returns a dict only when the call failed
        raise SearchUnavailable(docs)

    inputs = {"question": question, "context": format_context(docs), "history": format_history(session_id)}
    answer = safe_call("gemini_generate", ref, rag_chain.invoke, inputs, timeout=TIMEOUTS["gemini"])
    generated = not isinstance(answer, dict)

    if generated and session_id:
        add_message(session_id, "user", question)
        add_message(session_id, "assistant", answer)

    retrieved_chunks = []
    for doc in docs:
        retrieved_chunks.append({"chunk_id": doc.metadata["chunk_id"], "text": doc.page_content})

    result = {
        "answer": answer if generated else None,
        "generation_available": generated,
        "citations": get_citations(answer, docs) if generated else
                     [{"chunk_id": d.metadata["chunk_id"], "document_id": d.metadata["document_id"]} for d in docs],
        "retrieved_chunks": retrieved_chunks,
        "abstained": generated and "INSUFFICIENT_EVIDENCE" in answer,
        "retrieval_method": method,
        "rewritten_query": search_query,
        "applied_filters": {
            "role": role,
            "access_levels": make_filters(role)["access_levels"],
            "source_types": source_types,
        },
    }
    if not generated:
        result["message"] = UNAVAILABLE_MESSAGE
        result["error_category"] = answer["error_category"]
    return result