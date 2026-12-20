"""Run offline AI evaluation harness and write machine-readable report."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.schemas import Recipe  # noqa: E402
from evals.metrics.evaluator import ingredient_recall, temporal_ordering_valid  # noqa: E402


def main() -> int:
    dataset_path = ROOT / "evals" / "datasets" / "offline_cases.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    results = []
    all_passed = True

    for case in dataset["cases"]:
        fixture_path = ROOT / case["fixture"]
        raw = json.loads(fixture_path.read_text(encoding="utf-8"))
        recipe = Recipe.model_validate(raw)

        actual_names = [i.name for i in recipe.ingredients]
        recall = ingredient_recall(case["expected_ingredients"], actual_names)
        ordered = temporal_ordering_valid([s.timestamps for s in recipe.steps])
        vague_ok = all(
            any(i.original_expression == expr and i.is_unspecified for i in recipe.ingredients)
            for expr in case["vague_expressions"]
        )
        passed = recall == 1.0 and ordered and vague_ok
        if not passed:
            all_passed = False

        results.append(
            {
                "case_id": case["id"],
                "schema_valid": True,
                "ingredient_recall": recall,
                "temporal_ordering_valid": ordered,
                "vague_quantities_preserved": vague_ok,
                "passed": passed,
            }
        )

    report = {
        "dataset_version": dataset["dataset_version"],
        "prompt_version": "v1.1-multilingual",
        "provider": "offline-fixture",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "all_passed": all_passed,
        "results": results,
    }
    report_path = ROOT / "evals" / "reports" / "latest_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
