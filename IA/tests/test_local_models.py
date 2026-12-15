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


def preloader(handler, whisper=None, analyzer=None):
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    ollama = OllamaPreload(BASE_URL, "phi4-mini", -1, 2048, HttpTimeout(1, 1))
    embeddings = OllamaEmbeddings(http, BASE_URL, "nomic-embed-text", 2, HttpTimeout(1, 1), -1)
    return LocalModelPreloader(http, ollama, embeddings, whisper, analyzer)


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
    analyzer = FakeWhisper(ModuleNotFoundError("spacy"))
    analyzer.name = "spacy"

    preloader(lambda request: httpx.Response(500), whisper, analyzer).preload()


def test_loads_the_question_analyzer_only_when_one_is_chosen():
    assert build_services(Settings(_env_file=None)).preloader.analyzer is None

    analyzer = build_services(Settings(_env_file=None, question_analyzer="nltk")).preloader.analyzer

    assert analyzer.name == "nltk" and analyzer.stemmer is None


def test_preloads_the_ollama_model_and_faster_whisper():
    preloader = build_services(Settings(_env_file=None)).preloader

    assert preloader.ollama.model == "phi4-mini" and preloader.whisper.name == "faster-whisper"
