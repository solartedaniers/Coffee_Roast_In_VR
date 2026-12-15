"""Compara un analizador contra preguntas etiquetadas a mano (eval/voice/analysis_cases.json)."""
import json
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.voice.analysis.base import Figure, QuestionAnalyzer

PERCENT_DECIMALS = 1


@dataclass(frozen=True)
class AnalysisCase:
    id: str
    question: str
    topics: frozenset[str]
    followup: bool
    figures: tuple[Figure, ...]


def load_cases(path: Path) -> list[AnalysisCase]:
    return [AnalysisCase(raw["id"], raw["question"], frozenset(raw["topics"]), raw["followup"],
                         tuple(Figure(float(value), unit) for value, unit in raw["figures"]))
            for raw in json.loads(path.read_text(encoding="utf-8"))["cases"]]


def percent(part: int, whole: int) -> float | None:
    return round(100 * part / whole, PERCENT_DECIMALS) if whole else None


def score(cases: list[AnalysisCase], analyzer: QuestionAnalyzer,
          clock: Callable[[], float] = time.perf_counter) -> dict:
    analyzer.load()
    hits = extra = missed = exact = domain_ok = followup_ok = figures_ok = 0
    millis, mistakes = [], []
    for case in cases:
        started = clock()
        analysis = analyzer.analyze(case.question)
        millis.append((clock() - started) * 1000)
        found = set(analysis.topics)
        hits += len(found & case.topics)
        extra += len(found - case.topics)
        missed += len(case.topics - found)
        checks = {"topics": found == case.topics, "domain": bool(found) == bool(case.topics),
                  "followup": analysis.is_followup == case.followup, "figures": analysis.figures == case.figures}
        exact += checks["topics"]
        domain_ok += checks["domain"]
        followup_ok += checks["followup"]
        figures_ok += checks["figures"]
        if not all(checks.values()):
            mistakes.append({"id": case.id, "question": case.question, "failed": [k for k, ok in checks.items() if not ok],
                             "expectedTopics": sorted(case.topics), "topics": sorted(found),
                             "followup": analysis.is_followup, "figures": [[f.value, f.unit] for f in analysis.figures]})
    total = len(cases)
    return {
        "analyzer": analyzer.name, "cases": total,
        "topicPrecision": percent(hits, hits + extra), "topicRecall": percent(hits, hits + missed),
        "exactTopics": percent(exact, total), "domain": percent(domain_ok, total),
        "followup": percent(followup_ok, total), "figures": percent(figures_ok, total),
        "p50Millis": round(statistics.median(millis), PERCENT_DECIMALS) if millis else None,
        "p95Millis": round(statistics.quantiles(millis, n=20)[18], PERCENT_DECIMALS) if len(millis) > 1 else None,
        "mistakes": mistakes,
    }
