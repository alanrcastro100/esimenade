"""Limite de falhas de login em memória (suficiente para execução local, processo único)."""

import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, status

WINDOW_SECONDS = 300
MAX_PER_ACCOUNT = 5
MAX_PER_IP = 30

_failures: dict[str, deque[float]] = {}
_lock = Lock()


def _recent(key: str, now: float) -> deque[float]:
    hits = _failures.setdefault(key, deque())
    while hits and now - hits[0] > WINDOW_SECONDS:
        hits.popleft()
    return hits


def check_login_allowed(ip: str, email: str) -> None:
    now = time.monotonic()
    with _lock:
        blocked = (
            len(_recent(f"{ip}|{email}", now)) >= MAX_PER_ACCOUNT
            or len(_recent(ip, now)) >= MAX_PER_IP
        )
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
            headers={"Retry-After": str(WINDOW_SECONDS)},
        )


def register_login_failure(ip: str, email: str) -> None:
    now = time.monotonic()
    with _lock:
        _recent(f"{ip}|{email}", now).append(now)
        _recent(ip, now).append(now)


def reset_login_failures(ip: str, email: str) -> None:
    with _lock:
        _failures.pop(f"{ip}|{email}", None)


def clear_all() -> None:
    with _lock:
        _failures.clear()
