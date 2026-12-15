"""Mide las respuestas del estado del tueste: cuáles responde bien, cuáles deja al modelo y cuánto tarda.

Los casos (eval/voice/state_cases.json) apuntan a preguntas de eval/voice/analysis_cases.json con un roastState fijo.
Las demás preguntas de esa lista se corren con un estado fijo y todas deberían pasar al modelo.
"""
import json
import statistics
import time
from collections.abc import Callable
from pathlib import Path

from app.voice.analysis.base import QuestionAnalyzer
from app.voice.contracts import RoastState
from app.voice.state_answers import StateQuestionResponder

DECIMALS = 1
MILLIS_PER_SECOND = 1000


def load_state_cases(state_path: Path, questions_path: Path) -> list[dict]:
    """Una fila por pregunta y estado: question, state, expected ("answer" o "model"), intent y text."""
    data = json.loads(state_path.read_text(encoding="utf-8"))
    questions = {raw["id"]: raw["question"] for raw in json.loads(questions_path.read_text(encoding="utf-8"))["cases"]}
    states = {name: RoastState.model_validate(raw) for name, raw in data["states"].items()}
    rows = [{"id": case["question"], "question": questions[case["question"]], "stateName": case["state"],
             "state": states[case["state"]], "expected": case["expected"], "intent": case.get("intent"),
             "text": case.get("text")} for case in data["cases"]]
    listed = {case["question"] for case in data["cases"]}
    other = data["otherQuestionsState"]
    rows += [{"id": question_id, "question": question, "stateName": other, "state": states[other],
              "expected": "model", "intent": None, "text": None}
             for question_id, question in questions.items() if question_id not in listed]
    return rows


def measure(rows: list[dict], analyzer: QuestionAnalyzer, responder: StateQuestionResponder,
            clock: Callable[[], float] = time.perf_counter) -> dict:
    analyzer.load()
    results, millis = [], []
    for row in rows:
        started = clock()
        answer = responder.respond(analyzer.analyze(row["question"]), analyzer, row["state"])
        millis.append((clock() - started) * MILLIS_PER_SECOND)
        if answer is None:
            outcome = "model_ok" if row["expected"] == "model" else "missed"
        elif row["expected"] == "model":
            outcome = "wrong_answer"
        else:
            outcome = "answered_ok" if (answer.intent, answer.text) == (row["intent"], row["text"]) else "wrong_answer"
        results.append({"id": row["id"], "question": row["question"], "state": row["stateName"],
                        "expected": row["expected"], "outcome": outcome,
                        "intent": answer.intent if answer else None, "text": answer.text if answer else None})
    expected_answers = [r for r in results if r["expected"] == "answer"]
    expected_model = [r for r in results if r["expected"] == "model"]
    count = lambda subset, outcome: sum(1 for r in subset if r["outcome"] == outcome)
    return {
        "analyzer": analyzer.name,
        "stateQuestions": len(expected_answers),
        "answeredCorrectly": count(expected_answers, "answered_ok"),
        "passedToModel": count(expected_answers, "missed"),
        "shouldGoToModel": len(expected_model),
        "wentToModel": count(expected_model, "model_ok"),
        "wrongAnswers": count(results, "wrong_answer"),
        "p50Millis": round(statistics.median(millis), DECIMALS) if millis else None,
        "p95Millis": round(statistics.quantiles(millis, n=20)[18], DECIMALS) if len(millis) > 1 else None,
        "results": results,
    }
