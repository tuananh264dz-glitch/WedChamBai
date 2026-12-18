from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import Mock

from app import contest_scores as scores


def test_concurrent_board_refresh(monkeypatch):
    contest = SimpleNamespace(id=42)
    ready = Barrier(10, timeout=5)
    started, release = Event(), Event()

    def compute(db, contest, cutoff):
        started.set()
        assert release.wait(5)
        return object()

    def refresh(_):
        ready.wait()
        return scores.standings(None, contest, None)

    mock = Mock(side_effect=compute)
    monkeypatch.setattr(scores, "compute_standings", mock)
    scores.invalidate()
    try:
        with ThreadPoolExecutor(10) as pool:
            results = pool.map(refresh, range(10))
            assert started.wait(5)
            release.set()
            assert len(set(results)) == 1
        assert mock.call_count == 1
        scores.standings(None, contest, "frozen")
        assert mock.call_count == 2
        scores.invalidate()
        scores.standings(None, contest, None)
        assert mock.call_count == 3
    finally:
        scores.invalidate()
