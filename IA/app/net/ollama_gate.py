import threading
import time
from typing import Any

from app.net.bounded_http import BoundedHttpClient, HttpTimeout, RemoteServiceError


class OllamaGate:
    """Deja pasar a Ollama solo N generaciones a la vez (retroalimentación, voz y rúbrica). En un equipo sin
    GPU dos generaciones juntas se reparten la CPU y las dos tardan el doble; en fila, la primera termina
    antes. Cada llamada espera su turno solo lo que le queda de su propio tiempo límite: si no alcanza,
    falla como si Ollama no respondiera y quien llamó usa su respaldo de siempre."""

    def __init__(self, http: BoundedHttpClient, max_concurrent: int, clock=time.monotonic):
        self.http = http
        self.slots = threading.BoundedSemaphore(max_concurrent)
        self.clock = clock

    def post_json(self, url: str, payload: dict[str, Any], headers: dict[str, str], timeout: HttpTimeout) -> Any:
        started = self.clock()
        if not self.slots.acquire(timeout=timeout.read_seconds):
            raise RemoteServiceError("Ollama is busy with another generation")
        try:
            remaining = timeout.read_seconds - (self.clock() - started)
            if remaining <= 0:
                raise RemoteServiceError("Ollama is busy with another generation")
            return self.http.post_json(url, payload, headers,
                                       HttpTimeout(min(timeout.connect_seconds, remaining), remaining))
        finally:
            self.slots.release()
