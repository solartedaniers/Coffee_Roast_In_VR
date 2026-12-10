import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.container import Services, build_evaluation
from app.evaluation.grader import CriterionGrade, OllamaGraderOptions, OllamaRubricGrader
from app.evaluation.prompt import RubricPrompt, RubricPromptBuilder
from app.evaluation.rubric import CriterionId
from app.evaluation.rubric_grader import GradingUnavailable
from app.feedback.cache import FeedbackCache
from app.net.bounded_http import BoundedHttpClient
from tests.test_api import FakeFeedback, FakeIngestion
from tests.test_evaluation_prompt import RUBRIC

BASE_URL = "http://localhost:11434"
IDS = [CriterionId.DRYING_GAS, CriterionId.ALERT_REACTION]
PROMPT = RubricPrompt("instrucciones", "criterios", RubricPromptBuilder(RUBRIC).schema(IDS))
REWRITE = RubricPrompt("instrucciones", "criterios", RubricPromptBuilder(RUBRIC).rewrite_schema(IDS))
GOOD = {"DRYING_GAS": {"justification": " Mantuviste la subida en franja. ", "level": 3},
        "ALERT_REACTION": {"justification": "Reaccionaste a 1 de 2 alertas.", "level": 1}}


def grader_with(handler) -> OllamaRubricGrader:
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    return OllamaRubricGrader(http, OllamaGraderOptions(
        base_url=BASE_URL, model="phi4-mini", keep_alive=-1, temperature=0, seed=7, num_predict=600, num_ctx=2048,
        connect_timeout_seconds=1, read_timeout_seconds=1))


def chat(criteria):
    return httpx.Response(200, json={"message": {"content": json.dumps({"criteria": criteria})}})


def test_asks_for_a_deterministic_grade_with_the_schema_as_format_and_reads_it():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return chat(GOOD)

    grades = grader_with(handler).grade(PROMPT)

    assert grades == {CriterionId.DRYING_GAS: CriterionGrade(3, "Mantuviste la subida en franja."),
                      CriterionId.ALERT_REACTION: CriterionGrade(1, "Reaccionaste a 1 de 2 alertas.")}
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
    chat(GOOD | {"DRYING_GAS": {"justification": "x", "level": 4}}),
    chat(GOOD | {"DRYING_GAS": {"justification": "x", "level": True}}),
    chat(GOOD | {"DRYING_GAS": {"justification": "x", "level": 2.0}}),
    chat(GOOD | {"DRYING_GAS": {"justification": "  ", "level": 2}}),
], ids=["500", "not-json", "no-message", "missing", "extra", "level-high", "level-bool", "level-float", "empty"])
def test_reports_an_unusable_grade(response):
    with pytest.raises(GradingUnavailable, match="Ollama"):
        grader_with(lambda request: response).grade(PROMPT)


def test_reads_a_rewrite_with_only_the_justifications():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return chat({"DRYING_GAS": {"justification": " Subiste a buen ritmo. "},
                     "ALERT_REACTION": {"justification": "Reaccionaste a una de dos alertas."}})

    texts = grader_with(handler).rewrite(REWRITE)

    assert texts == {CriterionId.DRYING_GAS: "Subiste a buen ritmo.",
                     CriterionId.ALERT_REACTION: "Reaccionaste a una de dos alertas."}
    assert seen["body"]["format"] == REWRITE.schema


@pytest.mark.parametrize("criteria", [
    {"DRYING_GAS": {"justification": "Bien."}},
    {"DRYING_GAS": {"justification": "Bien."}, "ALERT_REACTION": {"justification": "  "}},
    {"DRYING_GAS": {"justification": "Bien."}, "ALERT_REACTION": {"text": "Bien."}},
], ids=["missing", "empty", "wrong-field"])
def test_reports_an_unusable_rewrite(criteria):
    with pytest.raises(GradingUnavailable):
        grader_with(lambda request: chat(criteria)).rewrite(REWRITE)


def test_grades_with_ollama_when_configured():
    service = build_evaluation(Settings(_env_file=None, evaluation_provider="ollama"), BoundedHttpClient([BASE_URL], 1))

    assert isinstance(service.grader, OllamaRubricGrader) and service.grader.model == "phi4-mini"


def test_without_provider_there_is_no_evaluation_route_so_the_backend_stops_retrying():
    settings = Settings(_env_file=None, evaluation_provider="none")
    services = Services(FakeFeedback(""), FakeIngestion([]), FeedbackCache(0, 0), schema=None,
                        evaluation=build_evaluation(settings, BoundedHttpClient([BASE_URL], 1)))

    response = TestClient(create_app(services, ensure_schema=False)).post("/api/v1/evaluation", json={})

    assert services.evaluation is None
    # El backend toma cualquier 4xx como rechazo: marca FAILED sin reintentar y vale la nota de reglas.
    assert response.status_code == 404
