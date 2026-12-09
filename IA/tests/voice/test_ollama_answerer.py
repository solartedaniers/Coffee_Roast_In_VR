import json

import httpx
import pytest

from app.config import Settings
from app.net.bounded_http import BoundedHttpClient
from app.voice.answer.base import ANSWER_SCHEMA, AnswerUnavailable, ModelAnswer
from app.voice.answer.groq import GroqVoiceAnswerer
from app.voice.answer.ollama import OllamaAnswerOptions, OllamaVoiceAnswerer
from app.voice.answer.prompt import AnswerPrompt
from app.voice.assembly import build_answerer

BASE_URL = "http://localhost:11434"
PROMPT = AnswerPrompt("instrucciones", "pregunta", {})


def answerer_with(handler) -> OllamaVoiceAnswerer:
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    return OllamaVoiceAnswerer(http, OllamaAnswerOptions(
        base_url=BASE_URL, model="phi4-mini", keep_alive=-1, temperature=0.2, num_predict=300, num_ctx=2048,
        connect_timeout_seconds=1, read_timeout_seconds=1))


def chat(content):
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})


def test_asks_ollama_for_the_same_schema_as_groq():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return chat('{"sufficient": true, "answer": "Baja el gas.", "sourceIds": ["S1"]}')

    answer = answerer_with(handler).answer(PROMPT, 5)

    assert answer == ModelAnswer(sufficient=True, answer="Baja el gas.", source_ids=["S1"])
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert seen["body"] == {
        "model": "phi4-mini",
        "messages": [{"role": "system", "content": "instrucciones"}, {"role": "user", "content": "pregunta"}],
        "stream": False, "keep_alive": -1, "format": ANSWER_SCHEMA,
        "options": {"temperature": 0.2, "num_predict": 300, "num_ctx": 2048},
    }


@pytest.mark.parametrize("response", [
    httpx.Response(500), chat("no es json"), chat('{"answer": "x"}'), chat(None),
    httpx.Response(200, json={"done": True}), chat('{"sufficient": true, "answer": "Baja el ga'),
], ids=["500", "not-json", "missing-fields", "null", "no-message", "cut-by-num-predict"])
def test_reports_an_unusable_answer(response):
    with pytest.raises(AnswerUnavailable):
        answerer_with(lambda request: response).answer(PROMPT, 5)


@pytest.mark.parametrize(("provider", "expected"), [("ollama", OllamaVoiceAnswerer), ("groq", GroqVoiceAnswerer)])
def test_picks_the_answer_provider_from_the_configuration(provider, expected):
    settings = Settings(_env_file=None, voice_answer_provider=provider)
    http = BoundedHttpClient([BASE_URL], 100_000)

    assert isinstance(build_answerer(settings, http), expected)
