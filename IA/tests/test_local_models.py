import json

import httpx

from app.config import Settings
from app.container import build_services
from app.local_models import LocalModelPreloader, OllamaPreload
from app.net.bounded_http import BoundedHttpClient, HttpTimeout
from app.rag.embeddings import OllamaEmbeddings
from app.voice.transcription.base import TranscriptionUnavailable

BASE_URL = "http://localhost:11434"


class FakeWhisper:
    def __init__(self, error=None):
        self.error, self.loaded = error, False

    def load(self):
        if self.error:
            raise self.error
        self.loaded = True


def preloader(handler, whisper=None):
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    ollama = OllamaPreload(BASE_URL, "phi4-mini", -1, 2048, HttpTimeout(1, 1))
    embeddings = OllamaEmbeddings(http, BASE_URL, "nomic-embed-text", 2, HttpTimeout(1, 1), -1)
    return LocalModelPreloader(http, ollama, embeddings, whisper)


def test_loads_the_llm_with_the_same_context_the_embeddings_and_whisper():
    seen = []

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]} if request.url.path == "/api/embed" else {})

    whisper = FakeWhisper()
    preloader(handler, whisper).preload()

    assert seen[0] == ("/api/generate", {"model": "phi4-mini", "keep_alive": -1, "options": {"num_ctx": 2048}})
    assert seen[1][0] == "/api/embed" and seen[1][1]["keep_alive"] == -1
    assert whisper.loaded


def test_a_failed_preload_never_stops_the_service():
    whisper = FakeWhisper(TranscriptionUnavailable("missing model"))

    preloader(lambda request: httpx.Response(500), whisper).preload()


def test_preloads_only_the_local_models_that_are_configured():
    remote = build_services(Settings(_env_file=None, feedback_providers="groq", voice_answer_provider="groq",
                                     evaluation_provider="groq", voice_transcription_providers="groq")).preloader
    local = build_services(Settings(_env_file=None, voice_answer_provider="ollama",
                                    voice_transcription_providers="faster-whisper")).preloader

    assert remote.ollama is None and remote.whisper is None
    assert local.ollama.model == "phi4-mini" and local.whisper is not None
