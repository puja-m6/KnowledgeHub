sessions = {}


def add_message(session_id, role, text):
    sessions.setdefault(session_id, []).append({"role": role, "text": text})


def get_history(session_id, last_n=4):
    return sessions.get(session_id, [])[-last_n:]

def build_search_query(session_id, question, last_n=2):
    past = [m["text"] for m in sessions.get(session_id, []) if m["role"] == "user"]
    return " ".join(past[-last_n:] + [question])
