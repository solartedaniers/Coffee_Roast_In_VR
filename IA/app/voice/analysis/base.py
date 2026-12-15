"""Análisis de la pregunta transcrita: temas del tueste, cifras con unidad y si se refiere a la respuesta anterior.

Por ahora corre en modo sombra: el resultado solo va al log y la respuesta no cambia.
"""
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

NUMBER = r"\d+(?:[.,]\d+)?"


def plain(text: str) -> str:
    """Minúsculas y sin tildes: Whisper a veces las pone y a veces no."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


@dataclass(frozen=True)
class Figure:
    value: float
    unit: str | None


@dataclass(frozen=True)
class QuestionAnalysis:
    analyzer: str
    keywords: tuple[str, ...]
    lemmas: tuple[str, ...]
    topics: tuple[str, ...]
    figures: tuple[Figure, ...]
    is_followup: bool

    @property
    def in_domain(self) -> bool:
        return bool(self.topics)


@dataclass(frozen=True)
class QuestionVocabulary:
    """config/question_vocabulary.json: términos de cada tema, palabras de seguimiento y unidades."""

    topics: dict[str, list[str]]
    followup_starters: list[str]
    followup_references: list[str]
    units: dict[str, list[str]]

    @classmethod
    def from_file(cls, path: Path) -> "QuestionVocabulary":
        data = json.loads(path.read_text(encoding="utf-8"))
        vocabulary = cls(data["topics"], data["followupStarters"], data["followupReferences"], data["units"])
        if not vocabulary.topics or not all(vocabulary.topics.values()):
            raise ValueError(f"{path.name} needs at least one term per topic")
        return vocabulary


class VocabularyMatcher:
    """Busca el vocabulario normalizado con la misma función que la pregunta (lemas de spaCy o raíces de NLTK),
    para que "bajarle", "bajo" y "bajar" caigan en el mismo término."""

    def __init__(self, vocabulary: QuestionVocabulary, normalize: Callable[[str], list[str]]):
        self.topics = {topic: [tuple(normalize(term)) for term in terms] for topic, terms in vocabulary.topics.items()}
        self.starters = {token for word in vocabulary.followup_starters for token in normalize(word)}
        self.references = {token for word in vocabulary.followup_references for token in normalize(word)}
        aliases = sorted(((plain(alias), unit) for unit, names in vocabulary.units.items() for alias in names),
                         key=lambda pair: -len(pair[0]))
        self.unit_of = dict(aliases)
        alternatives = "|".join(re.escape(alias) for alias, _ in aliases)
        self.figure = re.compile(rf"(?<![\w.,])({NUMBER})\s*({alternatives})?(?!\w)")

    def topics_in(self, tokens: list[str]) -> tuple[str, ...]:
        return tuple(topic for topic, terms in self.topics.items()
                     if any(term and contains(tokens, term) for term in terms))

    def is_followup(self, tokens: list[str]) -> bool:
        return bool(tokens) and (tokens[0] in self.starters or any(token in self.references for token in tokens))

    def figures_in(self, text: str) -> tuple[Figure, ...]:
        return tuple(Figure(float(number.replace(",", ".")), self.unit_of.get(alias) if alias else None)
                     for number, alias in self.figure.findall(plain(text)))


def contains(tokens: list[str], term: tuple[str, ...]) -> bool:
    size = len(term)
    return any(tuple(tokens[start:start + size]) == term for start in range(len(tokens) - size + 1))


class QuestionAnalyzer(Protocol):
    name: str

    def load(self) -> None:
        """Carga el modelo o los datos; lanza una excepción si no están instalados."""

    def analyze(self, text: str) -> QuestionAnalysis: ...

    def normalize(self, text: str) -> list[str]:
        """Las palabras de un texto como quedan en QuestionAnalysis.lemmas (lemas o raíces)."""
