"""Análisis con NLTK: tokens de Punkt, stopwords y raíces de Snowball (no son lemas: "bajarle" → "baj")."""
import threading

from app.voice.analysis.base import QuestionAnalysis, QuestionVocabulary, VocabularyMatcher, plain


class NltkQuestionAnalyzer:
    name = "nltk"

    def __init__(self, language: str, vocabulary: QuestionVocabulary):
        self.language = language
        self.vocabulary = vocabulary
        self.stemmer = None
        self.stopwords: set[str] = set()
        self.matcher: VocabularyMatcher | None = None
        self.lock = threading.Lock()

    def load(self) -> None:
        with self.lock:
            if self.stemmer is None:
                from nltk.corpus import stopwords
                from nltk.stem.snowball import SnowballStemmer

                self.stopwords = {plain(word) for word in stopwords.words(self.language)}
                self._words("prueba")  # falla aquí, y no en la primera pregunta, si faltan los datos de Punkt
                self.stemmer = SnowballStemmer(self.language)
                self.matcher = VocabularyMatcher(self.vocabulary, self.normalize)

    def analyze(self, text: str) -> QuestionAnalysis:
        self.load()
        words = self._words(text)
        stems = [plain(self.stemmer.stem(word)) for word in words]
        keywords = [plain(word) for word in words if plain(word) not in self.stopwords]
        return QuestionAnalysis(self.name, tuple(keywords), tuple(stems), self.matcher.topics_in(stems),
                                self.matcher.figures_in(text), self.matcher.is_followup(stems))

    def _words(self, text: str) -> list[str]:
        from nltk.tokenize import word_tokenize

        # Punkt deja pegados "¿" y "¡" a la palabra siguiente.
        tokens = (token.strip("¿¡") for token in word_tokenize(text, language=self.language))
        return [token for token in tokens if any(char.isalnum() for char in token)]

    def normalize(self, text: str) -> list[str]:
        return [plain(self.stemmer.stem(word)) for word in self._words(text)]
