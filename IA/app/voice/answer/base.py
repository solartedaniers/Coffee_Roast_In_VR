from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.voice.answer.prompt import AnswerPrompt

# Mismo esquema para cualquier proveedor: Groq lo usa con strict y Ollama como format.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "sufficient": {"type": "boolean"},
        "answer": {"type": "string"},
        "sourceIds": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["sufficient", "answer", "sourceIds"],
    "additionalProperties": False,
}


class AnswerUnavailable(Exception):
    """El modelo no respondió algo utilizable (caído, sin cuota, sin llave o fuera del esquema)."""


class ModelAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    sufficient: bool
    answer: str
    source_ids: list[str] = Field(alias="sourceIds")


class VoiceAnswerer(Protocol):
    name: str

    def answer(self, prompt: AnswerPrompt, time_budget_seconds: float) -> ModelAnswer:
        """Respuesta con el esquema ANSWER_SCHEMA, o lanza AnswerUnavailable."""
        ...
