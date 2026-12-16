from app.evaluation.contracts import (CriterionScore, EvaluationRequest, EvaluationResponse, EvaluationStatus,
                                      OperationMode)
from app.evaluation.facts import DecisionFactsExtractor
from app.evaluation.justification_writer import JustificationWriter
from app.evaluation.level_rules import LevelRules
from app.evaluation.player_justifications import PlayerJustifications
from app.evaluation.prompt import RubricPromptBuilder
from app.evaluation.rubric import CriterionId, Rubric

SCORE_DECIMALS = 1
ELLIPSIS = "…"


def rubric_score(levels: list[int], max_level: int) -> float:
    """Porcentaje sobre los criterios que aplican; los que no aplican no entran al denominador."""
    return round(100 * sum(levels) / (max_level * len(levels)), SCORE_DECIMALS)


def clip(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[:max_chars - len(ELLIPSIS)].rstrip() + ELLIPSIS


class RoastEvaluationService:
    """El nivel de cada criterio lo deciden las reglas de la rúbrica; el modelo solo redacta la justificación."""

    def __init__(self, rubric: Rubric, writer: JustificationWriter):
        self.rubric = rubric
        self.extractor = DecisionFactsExtractor(rubric)
        self.rules = LevelRules(rubric)
        self.writer = writer
        self.justifications = PlayerJustifications(rubric, writer, RubricPromptBuilder(rubric))

    def evaluate(self, request: EvaluationRequest) -> EvaluationResponse:
        all_ids = [criterion.id for criterion in self.rubric.criteria]
        # En AUTO el gas lo mueve el simulador: las decisiones no son del jugador.
        facts = {} if request.trace.operation_mode is OperationMode.AUTO else self.extractor.extract(request.trace)
        not_applicable = [criterion_id for criterion_id in all_ids if criterion_id not in facts]
        if not facts:
            return EvaluationResponse(status=EvaluationStatus.NOT_APPLICABLE, rubric_version=self.rubric.rubric_version,
                                      model=None, score=None, criteria=[], not_applicable=not_applicable)
        levels = {criterion_id: self.rules.level(criterion_id, criterion_facts)
                  for criterion_id, criterion_facts in facts.items()}
        texts = self.justifications.write(levels, facts)
        criteria = [self._score(criterion_id, levels[criterion_id], texts[criterion_id]) for criterion_id in facts]
        return EvaluationResponse(
            status=EvaluationStatus.COMPLETED,
            rubric_version=self.rubric.rubric_version,
            model=self.writer.model,
            score=rubric_score([criterion.level for criterion in criteria], self.rubric.max_level),
            criteria=criteria,
            not_applicable=not_applicable,
        )

    def _score(self, criterion_id: CriterionId, level: int, justification: str) -> CriterionScore:
        return CriterionScore(id=criterion_id, level=level, max_level=self.rubric.max_level,
                              justification=clip(justification, self.rubric.parameters.justification_max_chars))
