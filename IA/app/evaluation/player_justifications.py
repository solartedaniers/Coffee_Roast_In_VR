"""Decide qué justificación ve el jugador por criterio.

Una sola llamada al modelo con los niveles ya decididos; lo que no sirva (o si el modelo no responde a tiempo)
sale de la justificación de respaldo de la rúbrica. El nivel nunca cambia.
"""
import logging
from collections import Counter
from enum import StrEnum

from app.evaluation.facts import Facts
from app.evaluation.justification_guard import JustificationGuard
from app.evaluation.justification_writer import JustificationUnavailable, JustificationWriter
from app.evaluation.prompt import RubricPromptBuilder
from app.evaluation.rubric import CriterionId, Rubric

log = logging.getLogger(__name__)


class JustificationSource(StrEnum):
    MODEL = "MODEL"
    CLEANED = "CLEANED"
    FALLBACK = "FALLBACK"


class PlayerJustifications:
    def __init__(self, rubric: Rubric, writer: JustificationWriter, prompts: RubricPromptBuilder):
        self.rubric = rubric
        self.writer = writer
        self.prompts = prompts
        self.guard = JustificationGuard(rubric)
        # Cuántas justificaciones salieron de cada fuente; la validación de la rúbrica las reporta.
        self.sources: Counter[JustificationSource] = Counter()

    def write(self, levels: dict[CriterionId, int], facts: dict[CriterionId, Facts]) -> dict[CriterionId, str]:
        try:
            written = self.writer.justify(self.prompts.justify(facts, levels))
        except JustificationUnavailable as error:
            log.warning("Justifications unavailable, using the rubric fallback: %s", error)
            written = {}
        texts = {}
        for criterion_id, level in levels.items():
            reviewed = self.guard.review(written.get(criterion_id, ""), facts.get(criterion_id))
            if reviewed.text is None:
                texts[criterion_id] = self.fallback(criterion_id, level)
                self.sources[JustificationSource.FALLBACK] += 1
            else:
                texts[criterion_id] = reviewed.text
                self.sources[JustificationSource.CLEANED if reviewed.cleaned else JustificationSource.MODEL] += 1
        return texts

    def fallback(self, criterion_id: CriterionId, level: int) -> str:
        return self.rubric.render(self.rubric.criterion(criterion_id).fallback_justifications[level])
