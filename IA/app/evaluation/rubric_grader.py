from typing import Protocol

from app.evaluation.prompt import CriterionGrade, RubricPrompt
from app.evaluation.rubric import CriterionId


class GradingUnavailable(Exception):
    """El proveedor no devolvió una calificación utilizable (caído, sin cuota, sin llave o fuera del esquema)."""


class RubricGrader(Protocol):
    @property
    def model(self) -> str:
        ...

    def grade(self, prompt: RubricPrompt) -> dict[CriterionId, CriterionGrade]:
        """Nivel y justificación por criterio, o lanza GradingUnavailable."""
        ...

    def rewrite(self, prompt: RubricPrompt) -> dict[CriterionId, str]:
        """Solo las justificaciones reescritas para el jugador, o lanza GradingUnavailable."""
        ...
