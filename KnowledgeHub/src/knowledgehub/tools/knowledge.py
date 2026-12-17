from src.knowledgehub.rag.answer_generator import SearchUnavailable, answer_question


def search_knowledge(question, role):
    try:
        result = answer_question(question, role=role)
    except SearchUnavailable:
        return {"ok": False, "error_code": "SEARCH_UNAVAILABLE",
                "message": "Knowledge search is temporarily unavailable.", "citations": []}
    if not result["generation_available"]:   # Gemini failed: return the citations, never claim success
        return {"ok": False, "error_code": "GENERATION_UNAVAILABLE", "message": result["message"],
                "citations": result["citations"]}
    return {"ok": True, "answer": result["answer"], "citations": result["citations"],
            "abstained": result["abstained"]}
