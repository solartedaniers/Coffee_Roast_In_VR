import json
from dataclasses import dataclass

from pydantic import ValidationError

from app.net.bounded_http import BoundedHttpClient, HttpTimeout, RemoteServiceError
from app.ollama_load import model_load_options
from app.voice.answer.base import ANSWER_SCHEMA, AnswerUnavailable, ModelAnswer
from app.voice.answer.prompt import AnswerPrompt

CHAT_ENDPOINT = "/api/chat"


@dataclass(frozen=True)
class OllamaAnswerOptions:
    base_url: str
    model: str
    keep_alive: str | int
    temperature: float
    num_predict: int
    num_ctx: int
    connect_timeout_seconds: float
    read_timeout_seconds: float
    num_thread: int = 0


class OllamaVoiceAnswerer:
    name = "ollama"

    def __init__(self, http: BoundedHttpClient, options: OllamaAnswerOptions):
        self.http = http
        self.options = options
        self.url = options.base_url.rstrip("/") + CHAT_ENDPOINT

    def request_body(self, prompt: AnswerPrompt) -> dict:
        return {
            "model": self.options.model,
            "messages": [{"role": "system", "content": prompt.system}, {"role": "user", "content": prompt.user}],
            "stream": False,
            "keep_alive": self.options.keep_alive,
            "format": ANSWER_SCHEMA,
            "options": {"temperature": self.options.temperature, "num_predict": self.options.num_predict,
                        **model_load_options(self.options.num_ctx, self.options.num_thread)},
        }

    def answer(self, prompt: AnswerPrompt, time_budget_seconds: float) -> ModelAnswer:
        timeout = HttpTimeout(min(self.options.connect_timeout_seconds, time_budget_seconds),
                              min(self.options.read_timeout_seconds, time_budget_seconds))
        try:
            result = self.http.post_json(self.url, self.request_body(prompt), {}, timeout)
        except RemoteServiceError as error:
            raise AnswerUnavailable(f"Ollama: {error}") from error
        try:
            return ModelAnswer.model_validate(json.loads(result["message"]["content"]))
        except (KeyError, TypeError, ValueError, ValidationError):
            raise AnswerUnavailable("Ollama answer does not match its schema") from None
