from typing import Protocol

from app.evaluation.prompt import RubricPrompt
from app.evaluation.rubric import CriterionId


class JustificationUnavailable(Exception):
    """El modelo no devolvió justificaciones utilizables (caído, sin tiempo o fuera del esquema)."""


class JustificationWriter(Protocol):
    """Redacta para el jugador la justificación de cada criterio. El nivel ya lo decidieron las reglas."""

    @property
    def model(self) -> str:
        ...

    def justify(self, prompt: RubricPrompt) -> dict[CriterionId, str]:
        """Justificación por criterio, o lanza JustificationUnavailable."""
        ...
