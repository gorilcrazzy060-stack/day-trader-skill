"""Tiny in-process event bus (thread-safe). The monitor publishes; the /stream endpoint relays to browsers."""
from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_EVENTS: list[dict] = []
_SEQ = 0
MAX_EVENTS = 1200


def publish(kind: str, data: dict) -> int:
    global _SEQ
    with _LOCK:
        _SEQ += 1
        _EVENTS.append({"seq": _SEQ, "ts": time.time(), "type": kind, "data": data})
        if len(_EVENTS) > MAX_EVENTS:
            del _EVENTS[: len(_EVENTS) - MAX_EVENTS]
        return _SEQ


def since(seq: int) -> list[dict]:
    with _LOCK:
        return [e for e in _EVENTS if e["seq"] > seq]


def last_seq() -> int:
    with _LOCK:
        return _SEQ
