from dataclasses import dataclass

from app.evaluation.grader import SchemaRubricGrader
from app.evaluation.prompt import RubricPrompt
from app.evaluation.rubric_grader import GradingUnavailable
from app.net.bounded_http import BoundedHttpClient, HttpTimeout, RemoteServiceError

CHAT_ENDPOINT = "/api/chat"


@dataclass(frozen=True)
class OllamaGraderOptions:
    base_url: str
    model: str
    keep_alive: str | int
    temperature: float
    seed: int
    num_predict: int
    num_ctx: int
    connect_timeout_seconds: float
    read_timeout_seconds: float


class OllamaRubricGrader(SchemaRubricGrader):
    provider = "Ollama"

    def __init__(self, http: BoundedHttpClient, options: OllamaGraderOptions):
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
                        "num_predict": self.options.num_predict, "num_ctx": self.options.num_ctx},
        }

    def _complete(self, prompt: RubricPrompt) -> dict:
        timeout = HttpTimeout(self.options.connect_timeout_seconds, self.options.read_timeout_seconds)
        try:
            result = self.http.post_json(self.url, self.request_body(prompt), {}, timeout)
        except RemoteServiceError as error:
            raise GradingUnavailable(f"Ollama: {error}") from error
        try:
            content = result["message"]["content"]
        except (KeyError, TypeError):
            content = None
        return self._criteria(content)
