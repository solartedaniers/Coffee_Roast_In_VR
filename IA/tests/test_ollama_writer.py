import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.container import Services, build_evaluation
from app.evaluation.justification_writer import JustificationUnavailable
from app.evaluation.ollama_writer import OllamaJustificationWriter, OllamaWriterOptions
from app.evaluation.prompt import RubricPrompt, RubricPromptBuilder
from app.evaluation.rubric import CriterionId
from app.feedback.cache import FeedbackCache
from app.net.bounded_http import BoundedHttpClient
from tests.test_api import FakeFeedback, FakeIngestion

BASE_URL = "http://localhost:11434"
IDS = [CriterionId.DRYING_GAS, CriterionId.ALERT_REACTION]
PROMPT = RubricPrompt("instrucciones", "criterios", RubricPromptBuilder.schema(IDS))
GOOD = {"DRYING_GAS": {"justification": " Subiste a buen ritmo. "},
        "ALERT_REACTION": {"justification": "Reaccionaste a una de dos alertas."}}


def writer_with(handler) -> OllamaJustificationWriter:
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    return OllamaJustificationWriter(http, OllamaWriterOptions(
        base_url=BASE_URL, model="phi4-mini", keep_alive=-1, temperature=0, seed=7, num_predict=600, num_ctx=2048,
        connect_timeout_seconds=1, read_timeout_seconds=1))


def chat(criteria):
    return httpx.Response(200, json={"message": {"content": json.dumps({"criteria": criteria})}})


def test_asks_for_the_justifications_with_the_schema_as_format_and_reads_them():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return chat(GOOD)

    texts = writer_with(handler).justify(PROMPT)

    assert texts == {CriterionId.DRYING_GAS: "Subiste a buen ritmo.",
                     CriterionId.ALERT_REACTION: "Reaccionaste a una de dos alertas."}
    body = seen["body"]
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert body["format"] == PROMPT.schema and body["keep_alive"] == -1 and body["stream"] is False
    assert body["messages"][0] == {"role": "system", "content": "instrucciones"}
    assert body["options"] == {"temperature": 0, "seed": 7, "num_predict": 600, "num_ctx": 2048}


@pytest.mark.parametrize("response", [
    httpx.Response(500), httpx.Response(200, json={"message": {"content": "no es json"}}),
    httpx.Response(200, json={"done": True}),
    chat({"DRYING_GAS": GOOD["DRYING_GAS"]}),
    chat(GOOD | {"RISE_TO_FIRST_CRACK": GOOD["DRYING_GAS"]}),
    chat(GOOD | {"ALERT_REACTION": {"justification": "  "}}),
    chat(GOOD | {"ALERT_REACTION": {"text": "Bien."}}),
], ids=["500", "not-json", "no-message", "missing", "extra", "empty", "wrong-field"])
def test_reports_unusable_justifications(response):
    with pytest.raises(JustificationUnavailable, match="Ollama"):
        writer_with(lambda request: response).justify(PROMPT)


def test_writes_with_ollama_when_configured():
    service = build_evaluation(Settings(_env_file=None, evaluation_provider="ollama"), BoundedHttpClient([BASE_URL], 1))

    assert isinstance(service.writer, OllamaJustificationWriter) and service.writer.model == "phi4-mini"


def test_without_provider_there_is_no_evaluation_route_so_the_backend_stops_retrying():
    settings = Settings(_env_file=None, evaluation_provider="none")
    services = Services(FakeFeedback(""), FakeIngestion([]), FeedbackCache(0, 0), schema=None,
                        evaluation=build_evaluation(settings, BoundedHttpClient([BASE_URL], 1)))

    response = TestClient(create_app(services, ensure_schema=False)).post("/api/v1/evaluation", json={})

    assert services.evaluation is None
    # El backend toma cualquier 4xx como rechazo: marca FAILED sin reintentar y vale la nota de reglas.
    assert response.status_code == 404
