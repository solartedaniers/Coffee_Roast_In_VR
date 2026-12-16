"""Análisis con spaCy (es_core_news_sm): lemas de verdad, por ejemplo "bajo" → "bajar" según la frase."""
import threading

from app.voice.analysis.base import QuestionAnalysis, QuestionVocabulary, VocabularyMatcher, plain

# Solo hacen falta las etiquetas y los lemas; el parser y las entidades solo agregarían tiempo.
UNUSED_PIPES = ["parser", "ner"]


class SpacyQuestionAnalyzer:
    name = "spacy"

    def __init__(self, model: str, vocabulary: QuestionVocabulary):
        self.model = model
        self.vocabulary = vocabulary
        self.nlp = None
        self.matcher: VocabularyMatcher | None = None
        self.lock = threading.Lock()

    def load(self) -> None:
        with self.lock:
            if self.nlp is None:
                import spacy

                self.nlp = spacy.load(self.model, exclude=UNUSED_PIPES)
                self.matcher = VocabularyMatcher(self.vocabulary, self.normalize)

    def analyze(self, text: str) -> QuestionAnalysis:
        self.load()
        words = [token for token in self.nlp(text) if not (token.is_punct or token.is_space)]
        lemmas = [plain(token.lemma_) for token in words]
        keywords = [plain(token.text) for token in words if not token.is_stop]
        return QuestionAnalysis(self.name, tuple(keywords), tuple(lemmas), self.matcher.topics_in(lemmas),
                                self.matcher.figures_in(text), self.matcher.is_followup(lemmas))

    def normalize(self, text: str) -> list[str]:
        return [plain(token.lemma_) for token in self.nlp(text) if not (token.is_punct or token.is_space)]
