import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from src.knowledgehub.api.main import app
from src.knowledgehub.memory.conversation import sessions
from src.knowledgehub.observability import audit
from src.knowledgehub.rag import answer_generator
from src.knowledgehub.reliability import retry

client = TestClient(app)
HEADERS = {"X-Role": "claims_reviewer", "X-Session-Id": "fallback-test"}
QUESTION = {"question": "What is covered under the comprehensive motor policy?"}
DOCS = [Document(page_content="Policy text", metadata={"chunk_id": "POL-001-chunk-0", "document_id": "POL-001"})]


class FakeChain:
    """Stands in for rag_chain: each call returns or raises the next outcome. The last one repeats."""
    def __init__(self, *outcomes):
        self.outcomes, self.calls = outcomes, 0

    def invoke(self, _):
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    monkeypatch.setattr(retry, "BACKOFF", (0, 0))
    monkeypatch.setattr(answer_generator, "retrieve", lambda *args: DOCS)
    monkeypatch.setattr(answer_generator, "format_context", lambda docs: "context")
    monkeypatch.setattr(answer_generator, "get_citations", lambda answer, docs: [])
    sessions.pop("fallback-test", None)


def ask():
    return client.post("/knowledge/query", headers=HEADERS, json=QUESTION)


def test_gemini_unavailable_returns_citations_and_a_clear_message(monkeypatch):
    chain = FakeChain(RuntimeError("503 UNAVAILABLE"))
    monkeypatch.setattr(answer_generator, "rag_chain", chain)
    response = ask()
    body = response.json()
    assert response.status_code == 200 and chain.calls == 3   # 1 call + 2 retries
    assert body["answer"] is None and body["generation_available"] is False
    assert body["citations"] == [{"chunk_id": "POL-001-chunk-0", "document_id": "POL-001"}]
    assert "unavailable" in body["message"].lower() and body["error_category"] == "transient"
    assert "fallback-test" not in sessions   # a failed answer is not stored in the session


def test_gemini_transient_error_then_success(monkeypatch):
    chain = FakeChain(RuntimeError("429 RESOURCE_EXHAUSTED"), "INSUFFICIENT_EVIDENCE")
    monkeypatch.setattr(answer_generator, "rag_chain", chain)
    body = ask().json()
    assert chain.calls == 2
    assert body["generation_available"] is True and body["answer"] == "INSUFFICIENT_EVIDENCE" and body["abstained"] is True
    assert len(sessions["fallback-test"]) == 2   # question and answer stored as before


def test_gemini_validation_error_is_not_retried(monkeypatch):
    chain = FakeChain(ValueError("bad request"))
    monkeypatch.setattr(answer_generator, "rag_chain", chain)
    body = ask().json()
    assert chain.calls == 1 and body["generation_available"] is False and body["error_category"] == "validation"


def test_retrieval_failure_is_a_503_and_gemini_is_not_called(monkeypatch):
    def broken(*args):
        raise TimeoutError("embedding timed out")
    chain = FakeChain("never used")
    monkeypatch.setattr(answer_generator, "retrieve", broken)
    monkeypatch.setattr(answer_generator, "rag_chain", chain)
    response = ask()
    assert response.status_code == 503 and response.json()["detail"]["status"] == "failed"
    assert "embedding timed out" not in response.text and chain.calls == 0
    assert [r["attempt"] for r in audit.get_tool_calls("fallback-test")] == [1, 2, 3]
