import pytest
from langchain_core.messages import AIMessage
from src.knowledgehub.agents.gemini_tool_agent import UNAVAILABLE, ask_agent
from src.knowledgehub.observability import audit
from src.knowledgehub.rag.answer_generator import SearchUnavailable
from src.knowledgehub.reliability import retry
from src.knowledgehub.tools import knowledge


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    monkeypatch.setattr(retry, "BACKOFF", (0, 0))


class FakeModel:
    """Each call returns or raises the next outcome. The last one repeats."""
    def __init__(self, *outcomes):
        self.outcomes, self.calls = outcomes, 0

    def invoke(self, messages):
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_agent_recovers_from_one_transient_error():
    model = FakeModel(RuntimeError("503 UNAVAILABLE"), AIMessage("Hello"))
    out = ask_agent("Hi", model=model)
    assert out["answer"] == "Hello" and model.calls == 2


def test_agent_gemini_down_gives_clear_message_not_a_crash():
    model = FakeModel(RuntimeError("503 UNAVAILABLE"))
    out = ask_agent("Hi", model=model)
    assert model.calls == 3   # 1 call + 2 retries
    assert out["answer"] == UNAVAILABLE and out["generation_available"] is False


def test_agent_tool_still_runs_between_model_calls():
    call = {"name": "get_claim_details", "args": {"claim_id": "CLM-1004"}, "id": "1"}
    model = FakeModel(AIMessage("", tool_calls=[call]), AIMessage("Done"))
    out = ask_agent("Review CLM-1004", model=model)
    assert out["answer"] == "Done" and out["trace"][0]["ok"] is True


def test_search_knowledge_reports_generation_failure(monkeypatch):
    monkeypatch.setattr(knowledge, "answer_question", lambda q, role: {
        "generation_available": False, "message": "Answer generation is unavailable.",
        "citations": [{"chunk_id": "POL-001-chunk-0", "document_id": "POL-001"}]})
    result = knowledge.search_knowledge("theft?", "claims_officer")
    assert result["ok"] is False and result["error_code"] == "GENERATION_UNAVAILABLE"
    assert result["citations"][0]["chunk_id"] == "POL-001-chunk-0"


def test_search_knowledge_reports_search_failure(monkeypatch):
    def down(q, role):
        raise SearchUnavailable({})
    monkeypatch.setattr(knowledge, "answer_question", down)
    result = knowledge.search_knowledge("theft?", "claims_officer")
    assert result["ok"] is False and result["error_code"] == "SEARCH_UNAVAILABLE"


def test_search_knowledge_success_is_unchanged(monkeypatch):
    monkeypatch.setattr(knowledge, "answer_question", lambda q, role: {
        "generation_available": True, "answer": "Covered.", "citations": [], "abstained": False})
    assert knowledge.search_knowledge("theft?", "claims_officer") == {
        "ok": True, "answer": "Covered.", "citations": [], "abstained": False}
