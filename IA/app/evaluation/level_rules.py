"""Decide el nivel de cada criterio con la tabla levelRules de la rúbrica. El modelo no interviene."""
import operator

from app.evaluation.facts import Facts
from app.evaluation.rubric import CriterionId, Rubric, RuleCondition, RuleOperator

COMPARISONS = {
    RuleOperator.LT: operator.lt,
    RuleOperator.LE: operator.le,
    RuleOperator.GT: operator.gt,
    RuleOperator.GE: operator.ge,
    RuleOperator.EQ: operator.eq,
}


class LevelRules:
    def __init__(self, rubric: Rubric):
        self.rubric = rubric

    def level(self, criterion_id: CriterionId, facts: Facts) -> int:
        rules = self.rubric.criterion(criterion_id).level_rules
        for level in sorted(rules):
            alternatives = rules[level]
            if not alternatives or any(all(self._holds(criterion_id, condition, facts) for condition in alternative)
                                       for alternative in alternatives):
                return level
        raise ValueError(f"{criterion_id}: no level matched")

    def _holds(self, criterion_id: CriterionId, condition: RuleCondition, facts: Facts) -> bool:
        if condition.fact not in facts:
            raise ValueError(f"{criterion_id}: rule uses unknown fact {condition.fact!r}")
        value = facts[condition.fact]
        if condition.op is RuleOperator.IS_NULL:
            return value is None
        if value is None:
            return False
        target = self.rubric.parameter(condition.param) if condition.param is not None else condition.value
        return COMPARISONS[condition.op](value, target)
