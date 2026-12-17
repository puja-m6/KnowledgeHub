from langchain_core.messages import AIMessage
from src.knowledgehub.agents.gemini_tool_agent import ask_agent


class FakeModel:
    def __init__(self, replies):
        self.replies = list(replies)

    def invoke(self, messages):
        return self.replies.pop(0)


def call(name, args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "1"}])


def test_tool_call_is_executed_and_logged():
    model = FakeModel([call("get_claim_details", {"claim_id": "CLM-1004"}), AIMessage(content="Preliminary answer")])
    result = ask_agent("Review CLM-1004", model=model)
    assert result["answer"] == "Preliminary answer"
    assert result["trace"][0]["tool"] == "get_claim_details"
    assert result["trace"][0]["ok"] is True


def test_request_without_tools():
    result = ask_agent("Hello", model=FakeModel([AIMessage(content="Hi")]))
    assert result["trace"] == []


def test_unknown_tool_and_bad_arguments_are_controlled():
    model = FakeModel([call("delete_claim", {}), call("get_claim_details", {}), AIMessage(content="done")])
    result = ask_agent("x", model=model)
    assert [t["error_code"] for t in result["trace"]] == ["UNKNOWN_TOOL", "BAD_ARGUMENTS"]


def test_step_limit_stops_the_loop():
    model = FakeModel([call("get_claim_details", {"claim_id": "CLM-1004"})] * 10)
    result = ask_agent("x", model=model, max_steps=3)
    assert len(result["trace"]) == 3
    assert "step limit" in result["answer"]