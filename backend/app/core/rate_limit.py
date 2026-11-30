from collections import deque
from threading import Lock
from time import monotonic

from fastapi import Request


MAX_ATTEMPTS = 10
WINDOW_SECONDS = 5 * 60

_attempts: dict[str, deque[float]] = {}
_lock = Lock()


def _get_queue(key: str) -> deque[float]:
    queue = _attempts.get(key)
    if queue is None:
        queue = deque()
        _attempts[key] = queue
    return queue


def consume_auth_attempt(scope: str, request: Request, email: str) -> bool:
    now = monotonic()
    cutoff = now - WINDOW_SECONDS

    client_host = request.client.host if request.client else "unknown"
    normalized_email = email.strip().lower()

    keys = (
        f"{scope}:ip:{client_host}",
        f"{scope}:email:{normalized_email}",
    )

    with _lock:
        for key in keys:
            queue = _get_queue(key)
            while queue and queue[0] <= cutoff:
                queue.popleft()
            if len(queue) >= MAX_ATTEMPTS:
                return False

        for key in keys:
            _get_queue(key).append(now)

    return True


def reset_auth_rate_limits() -> None:
    with _lock:
        _attempts.clear()