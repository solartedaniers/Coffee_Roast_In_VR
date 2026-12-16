"""Corre la rúbrica con el modelo local (Ollama) sobre los casos de validación y guarda el resultado.

    .venv/Scripts/python scripts/evaluation_validation.py
    .venv/Scripts/python scripts/evaluation_validation.py --runs 5 --only good raw

Usa OLLAMA_MODEL, OLLAMA_NUM_CTX y EVALUATION_OLLAMA_* del .env, con EVALUATION_PROVIDER=ollama. Por defecto escribe
eval/results/evaluation-<versión de la rúbrica>.json.
"""
import argparse
import json
import sys
from pathlib import Path

from app.config import SERVICE_ROOT, get_settings
from app.container import build_evaluation, build_http
from app.evaluation.validation import ValidationRunner, load_cases

DEFAULT_CASES = SERVICE_ROOT / "eval" / "evaluation" / "cases.json"
RESULTS_DIR = SERVICE_ROOT / "eval" / "results"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--only", nargs="*", help="ids de los casos a correr")
    parser.add_argument("--budget-seconds", type=float, default=40,
                        help="lo que espera el backend (AI_SERVICE_EVALUATION_READ_TIMEOUT_MILLIS / 1000)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    settings = get_settings()
    service = build_evaluation(settings, build_http(settings))
    if service is None:
        raise SystemExit("EVALUATION_PROVIDER=none: pon EVALUATION_PROVIDER=ollama para validar la rúbrica")
    cases = [case for case in load_cases(args.cases) if not args.only or case.trace.id in args.only]
    output = args.output or RESULTS_DIR / f"evaluation-{service.rubric.rubric_version}.json"
    header = {"rubricVersion": service.rubric.rubric_version, "model": settings.ollama_model,
              "temperature": settings.evaluation_ollama_temperature, "seed": settings.evaluation_ollama_seed,
              "numCtx": settings.ollama_num_ctx}

    def save(partial: dict) -> None:
        output.write_text(json.dumps(header | partial, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    runner = ValidationRunner(service, args.runs, args.budget_seconds, progress=lambda line: print(line, flush=True))
    report = header | runner.run(cases, on_case=save)
    summary = report["summary"]
    print(json.dumps({key: value for key, value in summary.items() if key != "byCriterion"}, ensure_ascii=False,
                     indent=1))
    print(json.dumps(summary["byCriterion"], ensure_ascii=False, indent=1))
    print(json.dumps(summary["timing"], ensure_ascii=False, indent=1))
    print(f"Resultado en {output}")
    complete = not summary["incompleteCases"]
    return 0 if complete and not summary["justificationsWithInternalNames"] else 1


if __name__ == "__main__":
    sys.exit(main())
