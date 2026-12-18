"""Build the D6 annotated evaluation dataset and run offline RSI threshold tuning.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_eval_rsi.py
    .venv\\Scripts\\python.exe scripts\\run_eval_rsi.py --write-dataset-only

Outputs:
    data/eval_dataset.json   (64 real-event-grounded cases, 40 train / 24 test)
    data/eval_report.json    (baseline vs tuned metrics on train + held-out test)
    docs/eval_report.md      (human-readable report)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from auratracer_companion.corpus import AuraTracerCorpus  # noqa: E402
from auratracer_companion.evolving import (  # noqa: E402
    build_eval_dataset,
    run_rsi_evaluation,
    validate_dataset,
    write_report_files,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build eval dataset and run offline RSI tuning")
    parser.add_argument(
        "--dataset",
        default=str(ROOT / "data" / "eval_dataset.json"),
        help="Path to write/read data/eval_dataset.json",
    )
    parser.add_argument(
        "--report",
        default=str(ROOT / "data" / "eval_report.json"),
        help="Path to write data/eval_report.json",
    )
    parser.add_argument(
        "--doc",
        default=str(ROOT / "docs" / "eval_report.md"),
        help="Path to write docs/eval_report.md",
    )
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument("--write-dataset-only", action="store_true")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate existing dataset without rebuilding it",
    )
    args = parser.parse_args()

    corpus = AuraTracerCorpus()
    dataset_path = Path(args.dataset)

    if args.validate_only:
        existing = json.loads(dataset_path.read_text(encoding="utf-8"))
        ok, errors = validate_dataset(existing, corpus)
        print(f"validate: ok={ok} cases={len(existing.get('cases', []))} errors={errors}")
        return 0 if ok else 1

    dataset = build_eval_dataset(corpus, seed=args.seed)
    dataset_path.parent.mkdir(parents=True, exist_ok=True)
    dataset_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    ok, errors = validate_dataset(dataset, corpus)
    print(
        f"dataset: {len(dataset['cases'])} cases "
        f"(train={dataset['split_counts']['train']}, test={dataset['split_counts']['test']}) "
        f"train_events={len(dataset['train_event_ids'])} test_events={len(dataset['test_event_ids'])} "
        f"overlap=0 valid={ok}"
    )
    if not ok:
        print("errors:", errors)
        return 1
    if args.write_dataset_only:
        return 0

    report, _ = run_rsi_evaluation(corpus, dataset_path=dataset_path)
    rp, dp = write_report_files(report, report_path=args.report, doc_path=args.doc)
    print(f"wrote report: {rp}")
    print(f"wrote doc: {dp}")
    print("thresholds baseline:", report["thresholds"]["baseline"])
    print("thresholds tuned:   ", report["thresholds"]["tuned"])
    for split in ("train", "test"):
        b = report["splits"][split]["baseline"]
        t = report["splits"][split]["tuned"]
        print(f"[{split}] baseline composite={b['composite_goodness']} tuned composite={t['composite_goodness']}")
        for name in (
            "match_accuracy",
            "substantive_false_dup_rate",
            "correction_miss_rate",
            "repeat_open_reduction",
        ):
            print(f"  {name}: {b['metrics'][name]['value']} -> {t['metrics'][name]['value']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
