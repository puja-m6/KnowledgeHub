from fastapi import HTTPException
from src.knowledgehub.reliability.retry import USER_MESSAGES

STATUS = {"transient": 503, "validation": 422}


def http_error(error):
    """Turns a failed call into a user-safe HTTP error. Fixed message only: no stack trace, no internal text."""
    category = error.get("error_category")
    return HTTPException(
        status_code=STATUS.get(category, 500),
        detail={"status": "failed", "message": USER_MESSAGES.get(category, USER_MESSAGES["permanent"]),
                "error_category": category, "attempts": error.get("attempts")})
