import time
import pytest
from src.knowledgehub.observability import audit
from src.knowledgehub.reliability import retry
from src.knowledgehub.reliability.http import http_error
from src.knowledgehub.reliability.retry import classify_exception, safe_call


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "application.db")
    monkeypatch.setattr(retry, "BACKOFF", (0, 0))


def counting(*outcomes):
    """Fake tool: each call returns or raises the next outcome. The last one repeats."""
    calls = {"n": 0}

    def tool(*args):
        outcome = outcomes[min(calls["n"], len(outcomes) - 1)]
        calls["n"] += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    tool.calls = calls
    return tool


def test_transient_timeout_then_success():
    tool = counting(TimeoutError(), {"ok": True, "value": 1})
    assert safe_call("demo", "REF-1", tool) == {"ok": True, "value": 1}
    assert tool.calls["n"] == 2
    log = audit.get_tool_calls("REF-1")
    assert [(r["attempt"], r["outcome"]) for r in log] == [(1, "retrying"), (2, "success")]
    assert log[0]["category"] == "transient" and log[0]["error_type"] == "TimeoutError"


def test_repeated_timeout_stops_after_two_retries():
    tool = counting(TimeoutError())
    result = safe_call("demo", "REF-2", tool)
    assert tool.calls["n"] == 3
    assert result["ok"] is False and result["error_category"] == "transient" and result["attempts"] == 3
    assert [r["outcome"] for r in audit.get_tool_calls("REF-2")] == ["retrying", "retrying", "failed"]


def test_validation_error_is_not_retried():
    tool = counting(ValueError("bad claim id"))
    result = safe_call("demo", "REF-3", tool)
    assert tool.calls["n"] == 1
    assert result["error_category"] == "validation" and result["attempts"] == 1


def test_not_found_result_is_not_retried_and_keeps_tool_fields():
    tool = counting({"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": "No claim"})
    result = safe_call("demo", "REF-4", tool)
    assert tool.calls["n"] == 1
    assert result["error_code"] == "CLAIM_NOT_FOUND" and result["error_category"] == "not_found"


def test_transient_error_code_in_result_is_retried():
    tool = counting({"ok": False, "error_code": "RATE_LIMITED"}, {"ok": True})
    assert safe_call("demo", "REF-5", tool) == {"ok": True}
    assert tool.calls["n"] == 2


def test_permission_error_is_not_retried():
    tool = counting(PermissionError("denied"))
    assert safe_call("demo", "REF-6", tool)["error_category"] == "permanent"
    assert tool.calls["n"] == 1


def test_slow_call_times_out_and_is_retried():
    def slow():
        time.sleep(0.3)
    result = safe_call("demo", "REF-7", slow, timeout=0.05)
    assert result["error_category"] == "transient" and result["attempts"] == 3


def test_secrets_do_not_leak_to_user_or_log():
    tool = counting(TimeoutError("GET https://x?key=SECRET123 timed out"))
    result = safe_call("demo", "REF-8", tool)
    assert "SECRET123" not in str(result)
    assert "SECRET123" not in str(audit.get_tool_calls("REF-8"))


def test_gemini_style_errors_are_classified():
    assert classify_exception(RuntimeError("429 RESOURCE_EXHAUSTED")) == "transient"
    assert classify_exception(RuntimeError("503 UNAVAILABLE")) == "transient"
    assert classify_exception(RuntimeError("400 INVALID_ARGUMENT")) == "permanent"
    assert classify_exception(RuntimeError("Document 15040 was rejected")) == "permanent"   # 429 must be a whole number
    assert classify_exception(KeyError("x")) == "permanent"


def test_http_error_is_user_safe():
    error = http_error({"error_category": "transient", "attempts": 3, "message": "SECRET123 timed out"})
    assert error.status_code == 503 and "SECRET123" not in str(error.detail)
    assert http_error({"error_category": "permanent"}).status_code == 500
