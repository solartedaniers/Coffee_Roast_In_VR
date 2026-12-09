import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.container import Services, build_evaluation
from app.evaluation.grader import CriterionGrade, GroqRubricGrader
from app.evaluation.ollama_grader import OllamaGraderOptions, OllamaRubricGrader
from app.evaluation.rubric import CriterionId
from app.evaluation.rubric_grader import GradingUnavailable
from app.feedback.cache import FeedbackCache
from app.net.bounded_http import BoundedHttpClient
from tests.test_api import FakeFeedback, FakeIngestion
from tests.test_evaluation_grader import GOOD, PROMPT

BASE_URL = "http://localhost:11434"


def grader_with(handler) -> OllamaRubricGrader:
    http = BoundedHttpClient([BASE_URL], 100_000, transport=httpx.MockTransport(handler))
    return OllamaRubricGrader(http, OllamaGraderOptions(
        base_url=BASE_URL, model="phi4-mini", keep_alive=-1, temperature=0, seed=1, num_predict=600, num_ctx=2048,
        connect_timeout_seconds=1, read_timeout_seconds=1))


def chat(criteria):
    return httpx.Response(200, json={"message": {"content": json.dumps({"criteria": criteria})}})


def test_sends_the_rubric_schema_as_format_and_reads_the_grade():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return chat(GOOD)

    grades = grader_with(handler).grade(PROMPT)

    assert grades[CriterionId.DRYING_GAS] == CriterionGrade(3, "Mantuviste la subida en franja.")
    body = seen["body"]
    assert body["format"] == PROMPT.schema and body["keep_alive"] == -1 and body["stream"] is False
    assert body["options"] == {"temperature": 0, "seed": 1, "num_predict": 600, "num_ctx": 2048}


@pytest.mark.parametrize("response", [
    httpx.Response(500), httpx.Response(200, json={"message": {"content": "no es json"}}),
    chat({"DRYING_GAS": {"justification": "x", "level": 9}}), httpx.Response(200, json={"done": True}),
], ids=["500", "not-json", "level-out-of-range", "no-message"])
def test_reports_an_unusable_grade(response):
    with pytest.raises(GradingUnavailable, match="Ollama"):
        grader_with(lambda request: response).grade(PROMPT)


@pytest.mark.parametrize(("provider", "expected"), [("ollama", OllamaRubricGrader), ("groq", GroqRubricGrader)])
def test_picks_the_grader_from_the_configuration(provider, expected):
    service = build_evaluation(Settings(_env_file=None, evaluation_provider=provider), BoundedHttpClient([BASE_URL], 1))

    assert isinstance(service.grader, expected)


def test_without_provider_there_is_no_evaluation_route_so_the_backend_stops_retrying():
    settings = Settings(_env_file=None, evaluation_provider="none")
    services = Services(FakeFeedback(""), FakeIngestion([]), FeedbackCache(0, 0), schema=None,
                        evaluation=build_evaluation(settings, BoundedHttpClient([BASE_URL], 1)))

    response = TestClient(create_app(services, ensure_schema=False)).post("/api/v1/evaluation", json={})

    assert services.evaluation is None
    # El backend toma cualquier 4xx como rechazo: marca FAILED sin reintentar y vale la nota de reglas.
    assert response.status_code == 404
