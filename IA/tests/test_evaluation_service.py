import pytest

from app.evaluation.contracts import EvaluationRequest, EvaluationStatus, OperationMode
from app.evaluation.justification_writer import JustificationUnavailable
from app.evaluation.rubric import CriterionId
from app.evaluation.service import RoastEvaluationService, clip, rubric_score
from tests.test_evaluation_facts import trace
from tests.test_evaluation_prompt import RUBRIC


class FakeWriter:
    model = "phi4-mini"

    def __init__(self, texts=None, error=None):
        self.texts = texts or {}
        self.error = error
        self.prompts = []

    def justify(self, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return {CriterionId(i): self.texts.get(i, plain(i)) for i in prompt.schema["properties"]["criteria"]["required"]}


def plain(criterion_id):
    return f"Justificación sobre {RUBRIC.criterion(CriterionId(criterion_id)).title.lower()}."


def evaluate(writer, **trace_changes):
    request = EvaluationRequest(trace=trace(**trace_changes))
    return RoastEvaluationService(RUBRIC, writer).evaluate(request)


def fallback(criterion_id, level):
    return RUBRIC.render(RUBRIC.criterion(criterion_id).fallback_justifications[level])


@pytest.mark.parametrize("levels, expected", [([3, 3, 3], 100.0), ([3, 2, 1], 66.7), ([0], 0.0), ([1, 2], 50.0)])
def test_the_score_is_the_share_of_the_maximum(levels, expected):
    assert rubric_score(levels, 3) == expected


def test_the_rules_decide_the_levels_and_the_model_only_writes():
    writer = FakeWriter()

    response = evaluate(writer)

    assert response.status is EvaluationStatus.COMPLETED
    assert response.score == 100.0 and response.model == "phi4-mini"
    assert response.rubric_version == RUBRIC.rubric_version
    assert [(c.id, c.level, c.max_level) for c in response.criteria] == [
        (CriterionId.DRYING_GAS, 3, 3), (CriterionId.RISE_TO_FIRST_CRACK, 3, 3),
        (CriterionId.GAS_AFTER_FIRST_CRACK, 3, 3)]
    assert response.not_applicable == [CriterionId.ALERT_REACTION]
    [prompt] = writer.prompts
    assert f"{RUBRIC.prompt_labels.assigned_level}: 3 / 3." in prompt.user
    assert "level" not in prompt.schema["properties"]["criteria"]["properties"]["DRYING_GAS"]["properties"]


def test_auto_mode_is_not_applicable_without_calling_the_model():
    writer = FakeWriter()

    response = evaluate(writer, operation_mode=OperationMode.AUTO)

    assert response.status is EvaluationStatus.NOT_APPLICABLE and response.score is None
    assert response.model is None and len(response.not_applicable) == 4
    assert writer.prompts == []


def test_when_the_model_fails_the_levels_stay_and_the_player_gets_the_fallback():
    writer = FakeWriter(error=JustificationUnavailable("timeout"))
    service = RoastEvaluationService(RUBRIC, writer)

    response = service.evaluate(EvaluationRequest(trace=trace()))

    assert response.status is EvaluationStatus.COMPLETED and response.score == 100.0
    assert [criterion.justification for criterion in response.criteria] == [
        fallback(criterion.id, 3) for criterion in response.criteria]
    assert dict(service.justifications.sources) == {"FALLBACK": 3}


def test_clips_long_justifications():
    assert clip("abc", 5) == "abc"
    assert clip("una frase demasiado larga", 10) == "una frase…"
    assert len(clip("x" * 400, 300)) == 300


def test_the_player_never_sees_internal_fact_names_and_the_model_is_asked_once():
    writer = FakeWriter({
        "DRYING_GAS": "La temperatura subió a buen ritmo (inBandPercent = 100) durante el secado.",
        "RISE_TO_FIRST_CRACK": "Tu longestStallSeconds fue cero.",
    })
    service = RoastEvaluationService(RUBRIC, writer)

    response = service.evaluate(EvaluationRequest(trace=trace()))

    texts = {criterion.id: criterion.justification for criterion in response.criteria}
    assert texts[CriterionId.DRYING_GAS] == "La temperatura subió a buen ritmo durante el secado."
    assert texts[CriterionId.RISE_TO_FIRST_CRACK] == fallback(CriterionId.RISE_TO_FIRST_CRACK, 3)
    assert texts[CriterionId.GAS_AFTER_FIRST_CRACK] == plain("GAS_AFTER_FIRST_CRACK")
    assert dict(service.justifications.sources) == {"CLEANED": 1, "FALLBACK": 1, "MODEL": 1}
    assert len(writer.prompts) == 1
