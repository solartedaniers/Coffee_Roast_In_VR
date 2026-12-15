import json

import pytest

from app.config import SERVICE_ROOT
from app.voice.analysis.base import QuestionAnalysis, QuestionVocabulary, VocabularyMatcher
from app.voice.answer.figures import SupportedFigures
from app.voice.contracts import RoastState
from app.voice.state_answers import StateAnswerTexts, StateQuestionResponder, StateQuestions, roast_phase
from tests.voice.test_question_analysis import words

CONFIG = SERVICE_ROOT / "config"
VOCABULARY = QuestionVocabulary.from_file(CONFIG / "question_vocabulary.json")


class WordAnalyzer:
    """Analizador sin spaCy ni NLTK: palabras sin tildes, con el mismo vocabulario del servicio."""

    name = "words"
    matcher = VocabularyMatcher(VOCABULARY, words)

    def load(self):
        pass

    def normalize(self, text):
        return words(text)

    def analyze(self, text):
        tokens = words(text)
        return QuestionAnalysis(self.name, tuple(tokens), tuple(tokens), self.matcher.topics_in(tokens),
                                self.matcher.figures_in(text), self.matcher.is_followup(tokens))


ANALYZER = WordAnalyzer()
DRYING = RoastState(elapsed_seconds=150, bean_temperature=140.4, first_crack_reached=False, heat_level_percent=60)
MAILLARD = RoastState(elapsed_seconds=430, bean_temperature=185.6, first_crack_reached=False, target_temperature=210)
DEVELOPMENT = RoastState(elapsed_seconds=624, bean_temperature=204.4, first_crack_reached=True,
                         first_crack_elapsed_seconds=560, target_temperature=210, heat_level_percent=20)


def responder(answers_path=CONFIG / "state_answers.json"):
    return StateQuestionResponder(StateQuestions.from_file(CONFIG / "state_questions.json"),
                                  StateAnswerTexts.from_file(answers_path), SupportedFigures(0.5))


def ask(question, state):
    return responder().respond(ANALYZER.analyze(question), ANALYZER, state)


@pytest.mark.parametrize(("question", "state", "intent", "text"), [
    ("¿cuánto llevo?", DEVELOPMENT, "elapsed", "Llevas 10 minutos y 24 segundos."),
    ("¿a cuánto está el grano?", MAILLARD, "bean_temperature", "El grano está a 186 °C."),
    ("¿en qué fase voy?", DRYING, "phase", "Vas en la fase de secado. El grano está a 140 °C."),
    ("¿cómo voy?", DEVELOPMENT, "phase",
     "Vas en la fase de desarrollo, después del primer crack. El grano está a 204 °C."),
    ("¿cuánto falta?", DEVELOPMENT, "remaining", "Te faltan 6 °C para tu objetivo de 210 °C."),
    ("¿en cuánto tengo el gas?", DRYING, "gas", "Tienes el gas al 60 %."),
    ("¿ya pasé el secado?", MAILLARD, "drying_done", "Sí, ya pasaste el secado. Vas en la fase de Maillard."),
    ("¿ya pasé el secado?", DRYING, "drying_done", "Todavía no, sigues en el secado."),
    ("¿ya sonó el crack?", DEVELOPMENT, "first_crack", "Sí, el primer crack sonó a los 9 minutos y 20 segundos."),
    ("¿ya sonó el crack?", MAILLARD, "first_crack", "Todavía no ha sonado el primer crack. El grano está a 186 °C."),
])
def test_answers_simple_state_questions_only_with_roast_state(question, state, intent, text):
    answer = ask(question, state)

    assert (answer.intent, answer.text) == (intent, text)


@pytest.mark.parametrize(("question", "state"), [
    ("¿cuánto falta?", MAILLARD),
    ("¿en cuánto tengo el gas?", MAILLARD),
    ("¿cargo a 190 grados?", MAILLARD),
    ("¿y cuánto falta?", DEVELOPMENT),
    ("¿a cuánto está, es normal?", MAILLARD),
    ("¿ya van como 9 minutos, voy bien?", MAILLARD),
    ("cuanto le falta pal crack", MAILLARD),
    ("¿ya le bajo al gas?", MAILLARD),
    ("¿qué es la reacción de maillard?", MAILLARD),
    ("¿quién ganó el partido de anoche?", MAILLARD),
], ids=["remaining-before-crack", "gas-missing", "figure", "followup", "advice", "figure-and-advice",
        "two-topics", "gas-advice", "concept", "off-topic"])
def test_lets_the_model_answer_when_it_is_not_sure(question, state):
    assert ask(question, state) is None


def test_never_says_a_figure_that_is_not_in_the_roast_state(tmp_path):
    texts = json.loads((CONFIG / "state_answers.json").read_text(encoding="utf-8"))
    texts["bean_temperature"] = "El grano está a {temperature} °C y llega al crack a 196 °C."
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(texts), encoding="utf-8")

    assert responder(path).respond(ANALYZER.analyze("¿a cuánto está el grano?"), ANALYZER, MAILLARD) is None


def test_the_phase_follows_the_prompt_thresholds_and_the_first_crack():
    assert [roast_phase(state) for state in (DRYING, MAILLARD, DEVELOPMENT)] == ["drying", "maillard", "development"]
    assert roast_phase(DEVELOPMENT.model_copy(update={"bean_temperature": 226})) == "second_crack"


def test_rejects_an_intent_without_triggers(tmp_path):
    data = json.loads((CONFIG / "state_questions.json").read_text(encoding="utf-8"))
    data["intents"]["gas"]["triggers"] = []
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        StateQuestions.from_file(path)


def test_measures_right_answers_misses_and_wrong_answers(tmp_path):
    from app.voice.state_evaluation import load_state_cases, measure

    questions = tmp_path / "questions.json"
    questions.write_text(json.dumps({"cases": [
        {"id": "a", "question": "¿cuánto llevo?"}, {"id": "b", "question": "¿a cuánto está el grano?"},
        {"id": "c", "question": "¿ya le bajo al gas?"}, {"id": "d", "question": "¿cuánto falta?"},
    ]}), encoding="utf-8")
    cases = tmp_path / "state.json"
    cases.write_text(json.dumps({
        "otherQuestionsState": "late", "states": {"late": DEVELOPMENT.model_dump(by_alias=True)},
        "cases": [
            {"question": "a", "state": "late", "expected": "answer", "intent": "elapsed",
             "text": "Llevas 10 minutos y 24 segundos."},
            {"question": "b", "state": "late", "expected": "answer", "intent": "bean_temperature",
             "text": "El grano está a 999 °C."},
            {"question": "c", "state": "late", "expected": "answer", "intent": "gas", "text": "x"},
        ]}), encoding="utf-8")

    report = measure(load_state_cases(cases, questions), ANALYZER, responder())

    assert (report["stateQuestions"], report["answeredCorrectly"], report["passedToModel"]) == (3, 1, 1)
    assert (report["shouldGoToModel"], report["wentToModel"], report["wrongAnswers"]) == (1, 0, 2)
