import pytest

from app.config import SERVICE_ROOT
from app.evaluation.contracts import EvaluationRequest, EvaluationStatus, OperationMode
from app.evaluation.facts import DecisionFactsExtractor
from app.evaluation.service import RoastEvaluationService
from app.evaluation.validation import ValidationCase, ValidationRunner, describe_case, load_cases, summarize
from tests.test_evaluation_prompt import RUBRIC
from tests.test_evaluation_facts import synthetic
from tests.test_evaluation_service import FakeWriter

CASES = load_cases(SERVICE_ROOT / "eval" / "evaluation" / "cases.json")
BY_ID = {case.trace.id: case for case in CASES}


# Sin llamar al modelo: los hechos de cada caso tienen que dar exactamente los criterios que el caso espera,
# si no, un desacuerdo en la validación sería culpa del caso y no del modelo.
@pytest.mark.parametrize("case", CASES, ids=lambda case: case.trace.id)
def test_each_case_applies_exactly_the_expected_criteria(case):
    response = RoastEvaluationService(RUBRIC, FakeWriter()).evaluate(EvaluationRequest(trace=case.trace.trace()))

    assert response.status is case.expected_status
    assert {criterion.id for criterion in response.criteria} == set(case.expected)
    assert all(0 <= level <= RUBRIC.max_level for level in case.expected.values())


def test_the_cases_cover_every_level_of_every_criterion_but_alerts():
    seen = {(criterion_id, level) for case in CASES for criterion_id, level in case.expected.items()}

    for criterion in RUBRIC.criteria:
        levels = {level for criterion_id, level in seen if criterion_id is criterion.id}
        assert levels >= ({0, 3} if criterion.id.value == "ALERT_REACTION" else {0, 1, 2, 3}), criterion.id


def test_the_facts_behind_some_expected_levels():
    extractor = DecisionFactsExtractor(RUBRIC)
    stall = extractor.extract(BY_ID["stall_medium"].trace.trace())

    assert stall["RISE_TO_FIRST_CRACK"]["longestStallSeconds"] == 20
    drying = extractor.extract(BY_ID["drying_slow_late_fix"].trace.trace())["DRYING_GAS"]
    assert drying["inBandPercent"] < RUBRIC.parameters.drying_in_band_low
    assert drying["slowestCorrectionSeconds"] > RUBRIC.parameters.drying_slow_correction_seconds


# Los casos de abajo usan la traza de prueba y niveles esperados puestos aquí, no los de cases.json: comparar
# las reglas con esos niveles es la medición y se corre una sola vez con scripts/evaluation_validation.py.
TOP = {"DRYING_GAS": 3, "RISE_TO_FIRST_CRACK": 3, "GAS_AFTER_FIRST_CRACK": 3}


def labeled(expected, **changes):
    return ValidationCase(trace=synthetic(**changes), expected=expected)


def runner(writer=None, runs=3, clock=None):
    service = RoastEvaluationService(RUBRIC, writer or FakeWriter())
    return ValidationRunner(service, runs, budget_seconds=40, **({"clock": clock} if clock else {}))


def test_measures_agreement_and_repeatability():
    report = runner(runs=2).run([labeled(TOP | {"RISE_TO_FIRST_CRACK": 2})])

    summary = report["summary"]
    assert summary["gradedLevels"] == 6
    assert summary["exactAgreementPercent"] == 66.7
    assert summary["withinOneAgreementPercent"] == 100.0
    assert summary["stableCriteriaPercent"] == 100.0
    assert summary["stableScoreCases"] == 1
    assert summary["byCriterion"]["RISE_TO_FIRST_CRACK"]["exactAgreementPercent"] == 0.0
    assert summary["disagreements"] == [{"case": "case", "criterion": "RISE_TO_FIRST_CRACK", "expected": 2,
                                         "levels": [3, 3]}]
    [case] = report["cases"]
    assert case["scores"] == [100.0, 100.0]
    assert case["statusMatches"] and case["applicableCriteriaMatch"]


def test_auto_is_checked_by_status_and_never_calls_the_model():
    writer = FakeWriter()
    auto = ValidationCase(trace=synthetic(operation_mode=OperationMode.AUTO), expected={},
                          expected_status=EvaluationStatus.NOT_APPLICABLE)

    report = runner(writer).run([auto])

    assert writer.prompts == []
    assert report["cases"][0]["statusMatches"] is True
    assert report["summary"]["gradedLevels"] == 0
    assert report["summary"]["exactAgreementPercent"] is None
    assert report["summary"]["incompleteCases"] == []


def test_a_wrong_expected_status_is_reported():
    report = runner(runs=1).run([ValidationCase(trace=synthetic(), expected=TOP,
                                                expected_status=EvaluationStatus.NOT_APPLICABLE)])

    assert report["summary"]["statusMismatches"] == ["case"]


def test_reports_where_each_justification_came_from_and_none_has_internal_names():
    writer = FakeWriter({
        "DRYING_GAS": "Mantuviste un buen ritmo de subida todo el secado (inBandPercent = 100).",
        "RISE_TO_FIRST_CRACK": "Tu longestStallSeconds fue cero.",
    })

    report = runner(writer, runs=2).run([labeled(TOP)])

    summary = report["summary"]
    assert summary["justificationsWithInternalNames"] == []
    assert summary["justificationSources"] == {"CLEANED": 2, "FALLBACK": 2, "MODEL": 2}
    drying = report["cases"][0]["criteria"][0]
    assert drying["justifications"] == ["Mantuviste un buen ritmo de subida todo el secado."]
    assert drying["internalNameJustifications"] == []


def test_lists_any_justification_with_internal_names_that_reaches_the_player():
    case = labeled(TOP)
    response = RoastEvaluationService(RUBRIC, FakeWriter()).evaluate(EvaluationRequest(trace=case.trace.trace()))

    result = describe_case(case, [response], [], lambda criterion_id, text: criterion_id == "RISE_TO_FIRST_CRACK")

    [flagged] = summarize([result], 1)["justificationsWithInternalNames"]
    assert flagged["case"] == "case" and flagged["criterion"] == "RISE_TO_FIRST_CRACK"


def test_saves_the_partial_report_after_each_case():
    saved = []

    report = runner(runs=1).run([labeled(TOP), labeled(TOP, id="other")], on_case=saved.append)

    assert [len(partial["cases"]) for partial in saved] == [1, 2]
    assert saved[-1] == report
    assert report["plannedCases"] == 2


def test_times_each_full_evaluation_against_the_backend_budget():
    ticks = iter([0, 12.34, 100, 141, 200, 230.5])

    report = runner(runs=3, clock=lambda: next(ticks)).run([labeled(TOP)])

    assert report["cases"][0]["seconds"] == [12.3, 41, 30.5]
    assert report["summary"]["timing"] == {"evaluations": 3, "p50Seconds": 30.5, "p95Seconds": 40.0,
                                           "maxSeconds": 41, "budgetSeconds": 40, "overBudget": 1}
