import pytest

from app.config import SERVICE_ROOT
from app.evaluation.facts import DecisionFactsExtractor
from app.evaluation.level_rules import LevelRules
from app.evaluation.rubric import CriterionId, Rubric
from tests.test_evaluation_facts import trace

RUBRIC = Rubric.from_file(SERVICE_ROOT / "config" / "roast_rubric.json")
RULES = LevelRules(RUBRIC)


def drying(**changes):
    facts = {"inBandPercent": 100, "wrongDirectionChanges": 0, "correctedEpisodes": 0, "uncorrectedEpisodes": 0,
             "slowestCorrectionSeconds": None}
    return facts | changes


def rise(**changes):
    facts = {"firstCrackReached": True, "longestStallSeconds": 0, "minutesOutsideFirstCrackWindow": 0}
    return facts | changes


def gas(**changes):
    facts = {"firstDropSecondsAfterCrack": 0, "fullDropSecondsAfterCrack": 0, "raisedAboveStartingGas": False,
             "burnWarningReached": False, "droppedBeforeBurnWarning": True}
    return facts | changes


@pytest.mark.parametrize("facts, level", [
    (drying(), 3),
    (drying(inBandPercent=80, correctedEpisodes=1, slowestCorrectionSeconds=45), 3),
    (drying(inBandPercent=70, correctedEpisodes=2, slowestCorrectionSeconds=20), 3),
    (drying(inBandPercent=79, correctedEpisodes=1, slowestCorrectionSeconds=21), 2),
    (drying(inBandPercent=70, correctedEpisodes=1, uncorrectedEpisodes=1, slowestCorrectionSeconds=5), 2),
    (drying(inBandPercent=60, uncorrectedEpisodes=1), 2),
    # Con poco tiempo en la franja, corregir rápido todas las salidas pesa más que el porcentaje.
    (drying(inBandPercent=0, correctedEpisodes=1, slowestCorrectionSeconds=20), 3),
    (drying(inBandPercent=0, correctedEpisodes=1, slowestCorrectionSeconds=45), 2),
    (drying(inBandPercent=0, correctedEpisodes=1, slowestCorrectionSeconds=61), 1),
    (drying(inBandPercent=59, correctedEpisodes=1, uncorrectedEpisodes=1, slowestCorrectionSeconds=5), 1),
    (drying(inBandPercent=59, uncorrectedEpisodes=1), 0),
    # Decisión a): un solo movimiento al revés da 0 aunque casi todo el secado haya ido bien.
    (drying(inBandPercent=95, wrongDirectionChanges=1, correctedEpisodes=1, slowestCorrectionSeconds=5), 0),
])
def test_drying_gas_levels(facts, level):
    assert RULES.level(CriterionId.DRYING_GAS, facts) == level


@pytest.mark.parametrize("facts, level", [
    (rise(longestStallSeconds=10), 3),
    (rise(longestStallSeconds=11), 2),
    (rise(minutesOutsideFirstCrackWindow=1), 2),
    (rise(longestStallSeconds=16), 1),
    (rise(minutesOutsideFirstCrackWindow=1.1), 1),
    (rise(longestStallSeconds=30), 0),
    (rise(firstCrackReached=False, minutesOutsideFirstCrackWindow=None), 0),
])
def test_rise_to_first_crack_levels(facts, level):
    assert RULES.level(CriterionId.RISE_TO_FIRST_CRACK, facts) == level


def test_without_first_crack_the_missing_window_fact_is_not_needed():
    facts = {"firstCrackReached": False, "longestStallSeconds": 0}

    assert RULES.level(CriterionId.RISE_TO_FIRST_CRACK, facts) == 0


@pytest.mark.parametrize("facts, level", [
    (gas(fullDropSecondsAfterCrack=30), 3),
    (gas(fullDropSecondsAfterCrack=31), 2),
    (gas(fullDropSecondsAfterCrack=None), 2),
    # Decisión c): bajó a tiempo pero el grano igual llegó al aviso de quemado.
    (gas(burnWarningReached=True), 2),
    (gas(firstDropSecondsAfterCrack=91, fullDropSecondsAfterCrack=91), 1),
    (gas(burnWarningReached=True, droppedBeforeBurnWarning=False), 1),
    (gas(firstDropSecondsAfterCrack=None, fullDropSecondsAfterCrack=None, droppedBeforeBurnWarning=False), 0),
    (gas(raisedAboveStartingGas=True), 0),
])
def test_gas_after_first_crack_levels(facts, level):
    assert RULES.level(CriterionId.GAS_AFTER_FIRST_CRACK, facts) == level


@pytest.mark.parametrize("percent, level", [(100, 3), (90, 3), (89, 2), (60, 2), (59, 1), (30, 1), (29, 0), (0, 0)])
def test_alert_reaction_levels(percent, level):
    assert RULES.level(CriterionId.ALERT_REACTION, {"reactedPercent": percent}) == level


def test_a_rule_on_a_missing_fact_fails_clearly():
    with pytest.raises(ValueError, match="reactedPercent"):
        RULES.level(CriterionId.ALERT_REACTION, {})


def test_the_correct_roast_gets_the_top_level_from_the_extracted_facts():
    facts = DecisionFactsExtractor(RUBRIC).extract(trace())

    assert {RULES.level(criterion_id, criterion_facts) for criterion_id, criterion_facts in facts.items()} == {3}
