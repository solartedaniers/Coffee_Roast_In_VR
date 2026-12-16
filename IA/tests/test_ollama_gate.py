import threading
import time

import pytest

from app.net.bounded_http import HttpTimeout, RemoteServiceError
from app.net.ollama_gate import OllamaGate

URL = "http://localhost:11434/api/chat"


class SlowHttp:
    """Cuenta cuántas generaciones hay a la vez y cuánto tiempo le llegó a cada una."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self.lock = threading.Lock()
        self.running = 0
        self.max_running = 0
        self.timeouts: list[HttpTimeout] = []

    def post_json(self, url, payload, headers, timeout):
        with self.lock:
            self.running += 1
            self.max_running = max(self.max_running, self.running)
            self.timeouts.append(timeout)
        time.sleep(self.seconds)
        with self.lock:
            self.running -= 1
        return {"ok": payload["n"]}


def run_together(gate: OllamaGate, count: int, timeout: HttpTimeout) -> list:
    results: list = [None] * count

    def call(index: int) -> None:
        try:
            results[index] = gate.post_json(URL, {"n": index}, {}, timeout)
        except RemoteServiceError as error:
            results[index] = error

    threads = [threading.Thread(target=call, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def test_never_lets_more_than_the_limit_through():
    http = SlowHttp(0.05)

    results = run_together(OllamaGate(http, 2), 6, HttpTimeout(1, 5))

    assert http.max_running == 2
    assert results == [{"ok": i} for i in range(6)]


def test_a_call_that_cannot_wait_its_turn_fails_like_an_unreachable_ollama():
    http = SlowHttp(0.5)

    results = run_together(OllamaGate(http, 1), 2, HttpTimeout(1, 0.1))

    assert sum(isinstance(result, RemoteServiceError) for result in results) == 1
    assert http.max_running == 1


def test_the_time_spent_waiting_comes_out_of_the_call_budget():
    http = SlowHttp(0)
    ticks = iter([0.0, 3.0])
    gate = OllamaGate(http, 1, clock=lambda: next(ticks))

    gate.post_json(URL, {"n": 0}, {}, HttpTimeout(5, 10))

    assert http.timeouts == [HttpTimeout(5, 7.0)]


def test_a_call_whose_budget_ran_out_while_waiting_does_not_reach_ollama():
    http = SlowHttp(0)
    ticks = iter([0.0, 11.0])
    gate = OllamaGate(http, 1, clock=lambda: next(ticks))

    with pytest.raises(RemoteServiceError):
        gate.post_json(URL, {"n": 0}, {}, HttpTimeout(5, 10))
    assert http.timeouts == []
    assert gate.slots.acquire(blocking=False)
