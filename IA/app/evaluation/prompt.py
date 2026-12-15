"""Prompt y esquema JSON estricto con los que el modelo redacta la justificación de cada criterio.

El nivel ya viene decidido por las reglas: el modelo solo lo explica al jugador.
"""
import json
from dataclasses import dataclass

from app.evaluation.facts import Facts
from app.evaluation.rubric import CriterionId, Rubric


@dataclass(frozen=True)
class RubricPrompt:
    system: str
    user: str
    schema: dict


class RubricPromptBuilder:
    def __init__(self, rubric: Rubric):
        self.rubric = rubric

    def justify(self, facts: dict[CriterionId, Facts], levels: dict[CriterionId, int]) -> RubricPrompt:
        user = "\n\n".join(self._criterion_block(criterion_id, facts[criterion_id], level)
                           for criterion_id, level in levels.items())
        system = "\n".join(self.rubric.render(line) for line in self.rubric.justification_instructions)
        return RubricPrompt(system, user, self.schema(list(levels)))

    def _criterion_block(self, criterion_id: CriterionId, facts: Facts, level: int) -> str:
        labels = self.rubric.prompt_labels
        criterion = self.rubric.criterion(criterion_id)
        return (f"{labels.criterion} {criterion.id} - {criterion.title}\n"
                f"{labels.description}: {self.rubric.render(criterion.description)}\n"
                f"{labels.assigned_level}: {level} / {self.rubric.max_level}. "
                f"{self.rubric.render(criterion.levels[level])}\n"
                f"{labels.facts}: {json.dumps(facts, ensure_ascii=False, sort_keys=True)}")

    @staticmethod
    def schema(criterion_ids: list[CriterionId]) -> dict:
        criterion_schema = {
            "type": "object",
            "properties": {"justification": {"type": "string"}},
            "required": ["justification"],
            "additionalProperties": False,
        }
        ids = [str(criterion_id) for criterion_id in criterion_ids]
        return {
            "type": "object",
            "properties": {
                "criteria": {
                    "type": "object",
                    "properties": {criterion_id: criterion_schema for criterion_id in ids},
                    "required": ids,
                    "additionalProperties": False,
                },
            },
            "required": ["criteria"],
            "additionalProperties": False,
        }
