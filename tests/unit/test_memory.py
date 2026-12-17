from src.knowledgehub.memory.conversation import add_message, get_history
from src.knowledgehub.memory.conversation import build_search_query


def test_session_b_cannot_see_session_a():
    add_message("test-A", "user", "secret question")
    assert get_history("test-B") == []
    assert get_history("test-A")[0]["text"] == "secret question"


def test_follow_up_query_includes_previous_question():
    add_message("test-C", "user", "What is covered under the comprehensive motor policy?")
    query = build_search_query("test-C", "What about theft?")
    assert "comprehensive motor policy" in query
    assert "theft" in query