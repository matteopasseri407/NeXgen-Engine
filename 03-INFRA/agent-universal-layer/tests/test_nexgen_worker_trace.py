"""A worker's trace: nothing is touched unless the handle is a worker's and Orca says the work is over."""
from __future__ import annotations

from nexgen_core import worker_trace


def test_a_session_that_is_not_a_worker_does_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(worker_trace, "delivered", called.append)
    monkeypatch.setattr(worker_trace, "birth", called.append)
    assert worker_trace.main(["x", "delivered", "term_abc"]) == 0
    assert worker_trace.main(["x", "birth", "structworker_../x"]) == 0
    assert called == []


def test_a_finished_turn_is_not_a_delivery(monkeypatch):
    finished = []
    monkeypatch.setattr(worker_trace, "finish", finished.append)
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("ready", "released"))
    worker_trace.delivered("structworker_a")
    assert finished == []
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("succeeded", "released"))
    worker_trace.delivered("structworker_a")
    assert finished == ["structworker_a"]
