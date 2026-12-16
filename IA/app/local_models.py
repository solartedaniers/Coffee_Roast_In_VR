import logging
from dataclasses import dataclass

from app.net.bounded_http import BoundedHttpClient, HttpTimeout, RemoteServiceError
from app.ollama_load import model_load_options
from app.rag.embeddings import EmbeddingError, OllamaEmbeddings
from app.voice.analysis.base import QuestionAnalyzer
from app.voice.transcription.base import TranscriptionUnavailable
from app.voice.transcription.faster_whisper import FasterWhisperTranscriber

log = logging.getLogger(__name__)

GENERATE_ENDPOINT = "/api/generate"
EMBEDDING_PROBE = "precarga"


@dataclass(frozen=True)
class OllamaPreload:
    base_url: str
    model: str
    keep_alive: str | int
    num_ctx: int
    timeout: HttpTimeout
    num_thread: int = 0


class LocalModelPreloader:
    """Carga al arrancar los modelos locales que se van a usar, para que la primera pregunta no espere
    su carga (phi4-mini tarda unos 40 s en frío). Si alguno falla solo se registra: el servicio arranca igual."""

    def __init__(self, http: BoundedHttpClient, ollama: OllamaPreload | None, embeddings: OllamaEmbeddings | None,
                 whisper: FasterWhisperTranscriber | None, analyzer: QuestionAnalyzer | None = None):
        self.http = http
        self.ollama = ollama
        self.embeddings = embeddings
        self.whisper = whisper
        self.analyzer = analyzer

    def preload(self) -> None:
        if self.ollama is not None:
            # Sin prompt, Ollama solo carga el modelo; con las mismas opciones de carga para que no lo recargue después.
            body = {"model": self.ollama.model, "keep_alive": self.ollama.keep_alive,
                    "options": model_load_options(self.ollama.num_ctx, self.ollama.num_thread)}
            try:
                self.http.post_json(self.ollama.base_url.rstrip("/") + GENERATE_ENDPOINT, body, {}, self.ollama.timeout)
            except RemoteServiceError as error:
                log.warning("Could not preload the Ollama model %s: %s", self.ollama.model, error)
        if self.embeddings is not None:
            try:
                self.embeddings.embed_one(EMBEDDING_PROBE)
            except EmbeddingError as error:
                log.warning("Could not preload the embedding model: %s", error)
        if self.whisper is not None:
            try:
                self.whisper.load()
            except TranscriptionUnavailable as error:
                log.warning("Could not preload faster-whisper: %s", error)
        if self.analyzer is not None:
            try:
                self.analyzer.load()
            except Exception as error:
                # Sin la librería o sus datos el análisis en sombra solo deja de registrarse.
                log.warning("Could not load the %s question analyzer: %s", self.analyzer.name, error)
