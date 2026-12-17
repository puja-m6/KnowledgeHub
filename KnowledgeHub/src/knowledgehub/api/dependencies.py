from fastapi import Header


def get_context(x_role: str = Header(default=""), x_session_id: str = Header(default="")):
    return {"role": x_role, "session_id": x_session_id}