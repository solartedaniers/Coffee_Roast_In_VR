import json

import pytest

from app.config import SERVICE_ROOT
from app.voice.analysis.base import Figure, QuestionAnalysis, QuestionVocabulary, VocabularyMatcher, plain
from app.voice.analysis.evaluation import load_cases, score

VOCABULARY = QuestionVocabulary.from_file(SERVICE_ROOT / "config" / "question_vocabulary.json")


def words(text):
    """Normalización mínima, sin spaCy ni NLTK: separa por espacios y quita signos."""
    return [plain(token.strip("¿?¡!.,")) for token in text.split() if token.strip("¿?¡!.,")]


MATCHER = VocabularyMatcher(VOCABULARY, words)


def test_finds_single_and_multiword_topics():
    assert MATCHER.topics_in(words("¿Cuánto falta para el primer crack?")) == ("first_crack", "time")
    assert MATCHER.topics_in(words("¿Ya le subo al gas?")) == ("gas",)
    assert MATCHER.topics_in(words("¿Quién ganó el partido?")) == ()


def test_reads_figures_with_their_unit_without_accents_or_spaces_mattering():
    assert MATCHER.figures_in("¿Lo saco a 210 grados o a 205°C?") == (Figure(210, "celsius"), Figure(205, "celsius"))
    assert MATCHER.figures_in("Puse el gas al 40 % hace 2 minutos") == (Figure(40, "percent"), Figure(2, "minutes"))
    assert MATCHER.figures_in("¿Y si lo dejo en 12,5?") == (Figure(12.5, None),)


def test_a_followup_starts_with_a_connective_or_points_back():
    assert MATCHER.is_followup(words("¿Y cuánto le falta?"))
    assert MATCHER.is_followup(words("¿Eso es mucho?"))
    assert not MATCHER.is_followup(words("¿Ya le bajo al gas?"))
    assert not MATCHER.is_followup([])


def test_rejects_a_topic_without_terms(tmp_path):
    path = tmp_path / "vocabulary.json"
    data = json.loads((SERVICE_ROOT / "config" / "question_vocabulary.json").read_text(encoding="utf-8"))
    data["topics"]["gas"] = []
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        QuestionVocabulary.from_file(path)


def test_spacy_lemmatizes_the_question_and_the_vocabulary_alike():
    pytest.importorskip("spacy")
    from app.voice.analysis.spacy_analyzer import SpacyQuestionAnalyzer

    analyzer = SpacyQuestionAnalyzer("es_core_news_sm", VOCABULARY)
    try:
        analyzer.load()
    except OSError:
        pytest.skip("es_core_news_sm no está instalado")

    analysis = analyzer.analyze("¿Cuánto le falta para el primer crack?")

    assert analysis.analyzer == "spacy" and "faltar" in analysis.lemmas
    assert set(analysis.topics) >= {"first_crack", "time"} and analysis.in_domain


def test_nltk_stems_the_question_and_the_vocabulary_alike():
    pytest.importorskip("nltk")
    from app.voice.analysis.nltk_analyzer import NltkQuestionAnalyzer

    analyzer = NltkQuestionAnalyzer("spanish", VOCABULARY)
    try:
        analyzer.load()
    except LookupError:
        pytest.skip("faltan los datos de NLTK")

    analysis = analyzer.analyze("¿Y eso es mucho?")

    assert analysis.analyzer == "nltk" and analysis.is_followup and not analysis.in_domain
    assert "eso" not in analysis.keywords


class ScriptedAnalyzer:
    name = "scripted"

    def __init__(self, answers):
        self.answers = answers

    def load(self):
        pass

    def analyze(self, text):
        topics, followup, figures = self.answers[text]
        return QuestionAnalysis(self.name, (), (), topics, figures, followup)


def test_scores_topics_domain_followups_and_figures_against_the_labels(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"cases": [
        {"id": "a", "question": "¿ya le bajo al gas?", "topics": ["gas"], "followup": False, "figures": []},
        {"id": "b", "question": "¿y eso a 200 grados?", "topics": ["temperature"], "followup": True,
         "figures": [[200, "celsius"]]},
        {"id": "c", "question": "¿quién ganó?", "topics": [], "followup": False, "figures": []},
    ]}), encoding="utf-8")
    analyzer = ScriptedAnalyzer({
        "¿ya le bajo al gas?": (("gas", "time"), False, ()),
        "¿y eso a 200 grados?": (("temperature",), False, (Figure(200, "celsius"),)),
        "¿quién ganó?": ((), False, ()),
    })
    ticks = iter([0, 0.002, 0, 0.004, 0, 0.006])

    report = score(load_cases(path), analyzer, clock=lambda: next(ticks))

    assert (report["topicPrecision"], report["topicRecall"]) == (66.7, 100.0)
    assert (report["exactTopics"], report["domain"], report["followup"], report["figures"]) == (66.7, 100.0, 66.7, 100.0)
    assert report["p50Millis"] == 4.0
    assert [(m["id"], m["failed"]) for m in report["mistakes"]] == [("a", ["topics"]), ("b", ["followup"])]
