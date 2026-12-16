import json
from dataclasses import dataclass

from app.evaluation.justification_writer import JustificationUnavailable
from app.evaluation.prompt import RubricPrompt
from app.evaluation.rubric import CriterionId
from app.net.bounded_http import BoundedHttpClient, HttpTimeout, RemoteServiceError
from app.ollama_load import model_load_options

CHAT_ENDPOINT = "/api/chat"


@dataclass(frozen=True)
class OllamaWriterOptions:
    base_url: str
    model: str
    keep_alive: str | int
    temperature: float
    seed: int
    num_predict: int
    num_ctx: int
    connect_timeout_seconds: float
    read_timeout_seconds: float
    num_thread: int = 0


class OllamaJustificationWriter:
    """Pide al modelo local solo el texto de las justificaciones, con el esquema como format, y lo revisa."""

    def __init__(self, http: BoundedHttpClient, options: OllamaWriterOptions):
        self.http = http
        self.options = options
        self.url = options.base_url.rstrip("/") + CHAT_ENDPOINT

    @property
    def model(self) -> str:
        return self.options.model

    def request_body(self, prompt: RubricPrompt) -> dict:
        return {
            "model": self.options.model,
            "messages": [{"role": "system", "content": prompt.system}, {"role": "user", "content": prompt.user}],
            "stream": False,
            "keep_alive": self.options.keep_alive,
            "format": prompt.schema,
            "options": {"temperature": self.options.temperature, "seed": self.options.seed,
                        "num_predict": self.options.num_predict,
                        **model_load_options(self.options.num_ctx, self.options.num_thread)},
        }

    def justify(self, prompt: RubricPrompt) -> dict[CriterionId, str]:
        timeout = HttpTimeout(self.options.connect_timeout_seconds, self.options.read_timeout_seconds)
        try:
            result = self.http.post_json(self.url, self.request_body(prompt), {}, timeout)
        except RemoteServiceError as error:
            raise JustificationUnavailable(f"Ollama: {error}") from error
        try:
            criteria = json.loads(result["message"]["content"])["criteria"]
            expected = prompt.schema["properties"]["criteria"]["required"]
            if set(criteria) != set(expected):
                raise ValueError("Unexpected criteria")
            texts = {CriterionId(criterion_id): criteria[criterion_id]["justification"] for criterion_id in expected}
            if not all(isinstance(text, str) and text.strip() for text in texts.values()):
                raise ValueError("Empty justification")
        except (KeyError, TypeError, ValueError):
            raise JustificationUnavailable("Ollama answer does not match its schema") from None
        return {criterion_id: text.strip() for criterion_id, text in texts.items()}
