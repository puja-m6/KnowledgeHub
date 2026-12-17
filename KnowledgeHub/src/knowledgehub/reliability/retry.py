import contextvars
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

from src.knowledgehub.observability import audit

log = logging.getLogger("knowledgehub.reliability")

MAX_RETRIES = 2                                          # at most 3 calls in total
BACKOFF = (0.5, 1.5)                                     # seconds to wait before retry 1 and retry 2
TIMEOUTS = {"tool": 5, "retrieval": 20, "gemini": 30}    # seconds

TRANSIENT_NAMES = {"ResourceExhausted", "ServiceUnavailable", "DeadlineExceeded", "TooManyRequests",
                   "InternalServerError", "ReadTimeout", "ConnectTimeout"}
TRANSIENT_STATUS = re.compile(r"\b(429|500|502|503|504)\b")
TRANSIENT_WORDS = ("rate limit", "resource_exhausted", "unavailable", "timed out", "deadline")
TRANSIENT_CODES = {"TIMEOUT", "RATE_LIMITED", "SERVICE_UNAVAILABLE", "TEMPORARY_ERROR"}

USER_MESSAGES = {
    "validation": "The request was not valid.",
    "not_found": "The requested record was not found.",
    "transient": "The service is temporarily unavailable. Please try again.",
    "permanent": "The request could not be completed.",
}


def classify_exception(exc):
    """Returns validation, transient or permanent."""
    if isinstance(exc, (TimeoutError, ConnectionError)) or type(exc).__name__ in TRANSIENT_NAMES:
        return "transient"
    if isinstance(exc, (ValueError, TypeError)):
        return "validation"
    if isinstance(exc, PermissionError):
        return "permanent"
    message = str(exc).lower()
    if TRANSIENT_STATUS.search(message) or any(word in message for word in TRANSIENT_WORDS):
        return "transient"
    return "permanent"


def classify_result(result):
    """Same categories, for tools that return {'ok': False, 'error_code': ...} instead of raising."""
    code = str(result.get("error_code") or "").upper()
    if code in TRANSIENT_CODES:
        return "transient"
    if "NOT_FOUND" in code:
        return "not_found"
    if any(word in code for word in ("INVALID", "VALIDATION", "MISSING")):
        return "validation"
    return "permanent"


def run_with_timeout(fn, args, seconds):
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        context = contextvars.copy_context()
        return pool.submit(context.run, fn, *args).result(timeout=seconds)   # raises TimeoutError when too slow
    finally:
        pool.shutdown(wait=False)   # a stuck call cannot be killed, only abandoned


def attempt_once(fn, args, timeout):
    """One call. Returns (result, category, error_type). category is None on success."""
    try:
        result = run_with_timeout(fn, args, timeout)
    except Exception as exc:
        return None, classify_exception(exc), type(exc).__name__
    if isinstance(result, dict) and result.get("ok") is False:
        return result, classify_result(result), str(result.get("error_code", ""))
    return result, None, ""


def log_attempt(tool, ref, attempt, category, error_type, outcome, seconds):
    log.info("tool=%s ref=%s attempt=%d category=%s outcome=%s", tool, ref, attempt, category, outcome)
    try:
        audit.log_tool_call(ref, tool, attempt, category, error_type, outcome, round(seconds, 3))
    except Exception:
        log.exception("could not store the tool-call log")   # logging must never break the request


def safe_call(tool, ref, fn, *args, timeout=TIMEOUTS["tool"]):
    """Calls fn(*args) with a timeout. Retries transient failures only, at most MAX_RETRIES times.

    Success: returns what fn returned, unchanged.
    Failure: returns {'ok': False, 'error_code', 'message', 'error_category', 'attempts'} and never raises.
    A failure caused by an exception has error_code 'TOOL_ERROR' and a fixed safe message.
    """
    for attempt in range(1, MAX_RETRIES + 2):
        start = time.time()
        result, category, error_type = attempt_once(fn, args, timeout)
        retrying = category == "transient" and attempt <= MAX_RETRIES
        outcome = "success" if category is None else ("retrying" if retrying else "failed")
        log_attempt(tool, ref, attempt, category, error_type, outcome, time.time() - start)
        if category is None:
            return result
        if not retrying:
            break
        time.sleep(BACKOFF[attempt - 1])
    error = dict(result) if result else {"ok": False, "error_code": "TOOL_ERROR", "message": USER_MESSAGES[category]}
    return {**error, "error_category": category, "attempts": attempt}
