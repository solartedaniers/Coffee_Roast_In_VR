from app.config import SERVICE_ROOT
from app.evaluation.facts import DecisionFactsExtractor
from app.evaluation.level_rules import LevelRules
from app.evaluation.prompt import RubricPromptBuilder
from app.evaluation.rubric import CriterionId, Rubric
from tests.support.recorded_sessions import SNAPSHOTS_DIR, read_snapshot
from tests.test_evaluation_facts import trace

RUBRIC = Rubric.from_file(SERVICE_ROOT / "config" / "roast_rubric.json")


def good_prompt():
    facts = DecisionFactsExtractor(RUBRIC).extract(trace())
    levels = {criterion_id: LevelRules(RUBRIC).level(criterion_id, values) for criterion_id, values in facts.items()}
    return RubricPromptBuilder(RUBRIC).justify(facts, levels)


def test_the_prompt_matches_the_snapshot_of_the_correct_roast():
    # Si la rúbrica cambia a propósito, regenerar con: python -m tests.test_evaluation_prompt
    prompt = good_prompt()

    assert prompt.system + "\n---\n" + prompt.user == read_snapshot("evaluation-good-prompt.txt")


def test_the_prompt_never_shows_the_rules_score_or_the_result():
    text = good_prompt().user.lower()

    assert "qualityscore" not in text and "perfect" not in text and "dtr" not in text


def test_the_schema_only_asks_for_the_applicable_criteria():
    schema = RubricPromptBuilder(RUBRIC).schema([CriterionId.DRYING_GAS, CriterionId.ALERT_REACTION])

    criteria = schema["properties"]["criteria"]
    assert criteria["required"] == ["DRYING_GAS", "ALERT_REACTION"]
    assert criteria["additionalProperties"] is False
    assert criteria["properties"]["DRYING_GAS"]["required"] == ["justification"]


def test_the_model_gets_the_decided_level_with_its_meaning():
    prompt = RubricPromptBuilder(RUBRIC).justify({CriterionId.ALERT_REACTION: {"reactedPercent": 50}},
                                                 {CriterionId.ALERT_REACTION: 1})

    level_text = RUBRIC.render(RUBRIC.criterion(CriterionId.ALERT_REACTION).levels[1])
    assert f"{RUBRIC.prompt_labels.assigned_level}: 1 / 3. {level_text}" in prompt.user
    assert "con reglas" in prompt.system


if __name__ == "__main__":
    prompt = good_prompt()
    (SNAPSHOTS_DIR / "evaluation-good-prompt.txt").write_text(prompt.system + "\n---\n" + prompt.user,
                                                              encoding="utf-8", newline="\n")
