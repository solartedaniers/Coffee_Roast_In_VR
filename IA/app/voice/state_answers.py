"""Responde sin el modelo las preguntas simples sobre el estado del tueste ("¿cuánto llevo?", "¿a cuánto está?").

Solo responde si está seguro: la pregunta coincide con una sola intención de config/state_questions.json, su tema
coincide con el del analizador, no trae cifras, no pide consejo, no depende de la respuesta anterior y el dato viene
en roastState. En cualquier otro caso devuelve None y la pregunta sigue al RAG y al modelo.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from app.roast_reference import DRYING_PHASE_END_C, MAILLARD_PHASE_END_C, SECOND_CRACK_PHASE_START_C
from app.voice.analysis.base import QuestionAnalysis, QuestionAnalyzer, contains
from app.voice.answer.figures import SupportedFigures
from app.voice.answer.prompt import VoiceAnswerPromptBuilder
from app.voice.contracts import RoastState

SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class StateIntent:
    name: str
    topic: str
    triggers: list[str]


@dataclass(frozen=True)
class StateQuestions:
    intents: list[StateIntent]
    advice_words: list[str]

    @classmethod
    def from_file(cls, path: Path) -> "StateQuestions":
        data = json.loads(path.read_text(encoding="utf-8"))
        intents = [StateIntent(name, raw["topic"], raw["triggers"]) for name, raw in data["intents"].items()]
        if not intents or not all(intent.triggers for intent in intents):
            raise ValueError(f"{path.name} needs at least one trigger per intent")
        return cls(intents, data["adviceWords"])


class StateAnswerTexts:
    """config/state_answers.json: una frase por respuesta con espacios para los valores de roastState."""

    def __init__(self, texts: dict):
        self.texts = texts

    @classmethod
    def from_file(cls, path: Path) -> "StateAnswerTexts":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def render(self, key: str, **values) -> str:
        return self.texts[key].format(**values)

    def phase(self, key: str) -> str:
        return self.texts["phases"][key]

    def duration(self, seconds: float) -> str:
        minutes, rest = divmod(int(round(seconds)), SECONDS_PER_MINUTE)
        return self.render("duration", minutes=minutes, seconds=rest)


@dataclass(frozen=True)
class StateAnswer:
    intent: str
    text: str


def roast_phase(state: RoastState) -> str:
    """Después del primer crack la fase es el desarrollo; antes se decide con los mismos umbrales del prompt."""
    if state.bean_temperature >= SECOND_CRACK_PHASE_START_C:
        return "second_crack"
    if state.first_crack_reached:
        return "development"
    return "drying" if state.bean_temperature <= DRYING_PHASE_END_C else "maillard"


def degrees(value: float) -> str:
    return f"{value:.0f}"


class StateQuestionResponder:
    name = "roast-state"

    def __init__(self, questions: StateQuestions, texts: StateAnswerTexts, figures: SupportedFigures):
        self.questions = questions
        self.texts = texts
        self.figures = figures
        self.normalized: dict[str, list[tuple[str, ...]]] | None = None
        self.advice: list[tuple[str, ...]] = []

    def respond(self, analysis: QuestionAnalysis, analyzer: QuestionAnalyzer, state: RoastState) -> StateAnswer | None:
        if analysis.figures or analysis.is_followup:
            return None
        self._normalize_once(analyzer)
        words = list(analysis.lemmas)
        if any(contains(words, phrase) for phrase in self.advice):
            return None
        matched = [intent for intent in self.questions.intents
                   if any(contains(words, trigger) for trigger in self.normalized[intent.name])]
        if len(matched) != 1:
            return None
        intent = matched[0]
        other_topics = {other.topic for other in self.questions.intents} - {intent.topic}
        if intent.topic not in analysis.topics or other_topics & set(analysis.topics):
            return None
        text = self._text(intent.name, state)
        if text is None or not self._supported(text, state):
            return None
        return StateAnswer(intent.name, text)

    def _normalize_once(self, analyzer: QuestionAnalyzer) -> None:
        if self.normalized is None:
            self.normalized = {intent.name: [tuple(analyzer.normalize(trigger)) for trigger in intent.triggers]
                               for intent in self.questions.intents}
            self.advice = [tuple(analyzer.normalize(word)) for word in self.questions.advice_words]

    def _text(self, intent: str, state: RoastState) -> str | None:
        texts = self.texts
        temperature = degrees(state.bean_temperature)
        if intent == "elapsed":
            return texts.render("elapsed", elapsed=texts.duration(state.elapsed_seconds))
        if intent == "bean_temperature":
            return texts.render("bean_temperature", temperature=temperature)
        if intent == "phase":
            return texts.render("phase", phase=texts.phase(roast_phase(state)), temperature=temperature)
        if intent == "drying_done":
            phase = roast_phase(state)
            if phase == "drying":
                return texts.render("drying_pending")
            return texts.render("drying_done", phase=texts.phase(phase))
        if intent == "gas":
            if state.heat_level_percent is None:
                return None
            return texts.render("gas", gas=degrees(state.heat_level_percent))
        if intent == "first_crack":
            if not state.first_crack_reached:
                return texts.render("first_crack_pending", temperature=temperature)
            if state.first_crack_elapsed_seconds is None:
                return texts.render("first_crack_reached")
            return texts.render("first_crack_at", first_crack=texts.duration(state.first_crack_elapsed_seconds))
        if intent == "remaining":
            # Antes del primer crack no hay un dato de cuánto falta que no sea inventado: lo decide el modelo.
            if not state.first_crack_reached or state.target_temperature is None:
                return None
            gap = state.target_temperature - state.bean_temperature
            if gap <= 0:
                return texts.render("remaining_reached", target=degrees(state.target_temperature),
                                    temperature=temperature)
            return texts.render("remaining", gap=degrees(gap), target=degrees(state.target_temperature))
        return None

    def _supported(self, text: str, state: RoastState) -> bool:
        """Cada cifra de la respuesta tiene que estar en el estado del tueste que vería el modelo."""
        evidence = "\n".join(VoiceAnswerPromptBuilder.state_lines(state))
        return self.figures.keep_supported(text, evidence) == text
