from threading import Lock
from time import monotonic

from fastapi import HTTPException

_deadlines: dict[str, float] = {}
_lock = Lock()
_next_cleanup = 0.0


def allow(key: str, seconds: float) -> None:
    global _next_cleanup
    with _lock:
        now = monotonic()
        if now >= _next_cleanup:
            for expired in [k for k, deadline in _deadlines.items() if deadline <= now]:
                del _deadlines[expired]
            _next_cleanup = now + 60
        if _deadlines.get(key, 0) > now:
            raise HTTPException(429, f"Thao tác quá nhanh. Vui lòng đợi {seconds:g} giây giữa hai lần thử.")
        _deadlines[key] = now + seconds
