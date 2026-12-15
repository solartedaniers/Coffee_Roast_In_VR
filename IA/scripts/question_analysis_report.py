"""Compara los analizadores de la pregunta sobre las preguntas etiquetadas y guarda el resultado.

    .venv/Scripts/python scripts/question_analysis_report.py
    .venv/Scripts/python scripts/question_analysis_report.py --analyzers spacy

Necesita el extra [nlp] y sus datos (ver README). Escribe eval/results/question-analysis.json.
"""
import argparse
import json
import sys
from pathlib import Path

from app.config import SERVICE_ROOT, get_settings
from app.voice.analysis.evaluation import load_cases, score
from app.voice.assembly import build_question_analyzer

DEFAULT_CASES = SERVICE_ROOT / "eval" / "voice" / "analysis_cases.json"
DEFAULT_OUTPUT = SERVICE_ROOT / "eval" / "results" / "question-analysis.json"
SUMMARY_KEYS = ["topicPrecision", "topicRecall", "exactTopics", "domain", "followup", "figures", "p50Millis", "p95Millis"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--analyzers", nargs="+", default=["spacy", "nltk"], choices=["spacy", "nltk"])
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    settings = get_settings()
    reports = [score(cases, build_question_analyzer(settings.model_copy(update={"question_analyzer": name})))
               for name in args.analyzers]
    args.output.write_text(json.dumps({"reports": reports}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(" | ".join(["analizador", *SUMMARY_KEYS]))
    for report in reports:
        print(" | ".join(str(report[key]) for key in ["analyzer", *SUMMARY_KEYS]))
    print(f"Resultado en {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
