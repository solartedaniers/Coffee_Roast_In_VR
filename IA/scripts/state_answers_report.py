"""Mide las respuestas del estado del tueste sin el modelo y guarda el resultado.

    .venv/Scripts/python scripts/state_answers_report.py

Usa QUESTION_ANALYZER del .env (nltk o spacy). Escribe eval/results/state-answers.json.
"""
import argparse
import json
import sys
from pathlib import Path

from app.config import SERVICE_ROOT, get_settings
from app.voice.assembly import build_question_analyzer, build_state_responder
from app.voice.state_evaluation import load_state_cases, measure

DEFAULT_STATE_CASES = SERVICE_ROOT / "eval" / "voice" / "state_cases.json"
DEFAULT_QUESTIONS = SERVICE_ROOT / "eval" / "voice" / "analysis_cases.json"
DEFAULT_OUTPUT = SERVICE_ROOT / "eval" / "results" / "state-answers.json"
SUMMARY_KEYS = ["stateQuestions", "answeredCorrectly", "passedToModel", "shouldGoToModel", "wentToModel",
                "wrongAnswers", "p50Millis", "p95Millis"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", type=Path, default=DEFAULT_STATE_CASES)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    settings = get_settings()
    analyzer, responder = build_question_analyzer(settings), build_state_responder(settings)
    if analyzer is None or responder is None:
        raise SystemExit("Pon QUESTION_ANALYZER=nltk (o spacy) y STATE_ANSWERS_ENABLED=true para medir")
    report = measure(load_state_cases(args.cases, args.questions), analyzer, responder)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ["analyzer", *SUMMARY_KEYS]}, ensure_ascii=False, indent=1))
    for result in report["results"]:
        if result["outcome"] not in ("answered_ok", "model_ok"):
            print(result["outcome"], result["id"], result["state"], result["question"], "->", result["text"])
    print(f"Resultado en {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
