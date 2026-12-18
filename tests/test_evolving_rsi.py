from __future__ import annotations

import json
from pathlib import Path

from openjiuwen.agent_evolving.dataset import Case as OJCase
from openjiuwen.agent_evolving.evaluator.evaluator import MetricEvaluator
from openjiuwen.agent_evolving.evaluator.metrics.base import Metric

from auratracer_companion.corpus import AuraTracerCorpus
from auratracer_companion.evolving import (
    BASELINE_THRESHOLDS,
    CorrectionMissRateMetric,
    EvalThresholds,
    MatchAccuracyMetric,
    RepeatOpenReductionMetric,
    SubstantiveFalseDupRateMetric,
    build_eval_dataset,
    build_metrics,
    evaluate_split,
    load_dataset,
    predict_case,
    tune_thresholds,
    validate_dataset,
)

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "eval_dataset.json"
REPORT_PATH = ROOT / "data" / "eval_report.json"
SEED_PATH = ROOT / "data" / "seed_events.json"


def test_eval_dataset_size_split_and_zero_event_leakage(corpus):
    dataset = load_dataset(DATASET_PATH)
    ok, errors = validate_dataset(dataset, corpus)
    assert ok, errors
    cases = dataset["cases"]
    assert len(cases) >= 60
    assert len(cases) == 64
    train_cases = [c for c in cases if c["split"] == "train"]
    test_cases = [c for c in cases if c["split"] == "test"]
    assert len(train_cases) == 40
    assert len(test_cases) == 24
    assert len(test_cases) >= 20

    train_events = {c["event_id"] for c in train_cases}
    test_events = {c["event_id"] for c in test_cases}
    assert train_events.isdisjoint(test_events), "train/test event_id leakage!"
    assert len(train_events) == 13
    assert len(test_events) == 8

    # Every referenced event_id exists in raw data/seed_events.json.
    seed_payload = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    seed_event_ids = {e["id"] for e in seed_payload["events"]}
    assert seed_event_ids == {c["event_id"] for c in cases}
    for c in cases:
        assert c["event_id"] in seed_event_ids
        label = c["label"]
        assert label["expected_event_id"] is None or label["expected_event_id"] in seed_event_ids
        assert label["provenance"]["report_id"]
        assert label["provenance"]["report_url"].startswith(("http://", "https://"))
        assert label["provenance"]["annotation_note"]

    # Provenance / protocol metadata and no private content bodies.
    assert dataset["split_by_event_id"] is True
    assert dataset["leakage_verified"] is True
    assert dataset["annotation_protocol"]["grounding"]
    # No private full-text key is present anywhere in the dataset payload.
    assert '"content_text"' not in json.dumps(dataset, ensure_ascii=False).lower()
    assert '"raw_content_text"' not in json.dumps(dataset, ensure_ascii=False).lower()


def test_dataset_generator_is_reproducible(corpus):
    saved = load_dataset(DATASET_PATH)
    rebuilt = build_eval_dataset(corpus, seed=saved["seed"])
    assert rebuilt["case_count"] == saved["case_count"]
    assert rebuilt["train_event_ids"] == saved["train_event_ids"]
    assert rebuilt["test_event_ids"] == saved["test_event_ids"]
    saved_sig = [(c["case_id"], c["event_id"], c["label"]["expected_status"]) for c in saved["cases"]]
    rebuilt_sig = [(c["case_id"], c["event_id"], c["label"]["expected_status"]) for c in rebuilt["cases"]]
    assert rebuilt_sig == saved_sig
    for a, b in zip(saved["cases"], rebuilt["cases"]):
        assert a["inputs"]["probe_claim"]["text"] == b["inputs"]["probe_claim"]["text"]
        assert a["inputs"]["match_probe"] == b["inputs"]["match_probe"]
        assert a["label"]["expected_event_id"] == b["label"]["expected_event_id"]
        assert a["label"]["baseline_repeat_opens"] == b["label"]["baseline_repeat_opens"]


def test_metrics_are_real_openjiuwen_metric_subclasses():
    metrics = build_metrics()
    assert len(metrics) == 4
    assert all(isinstance(m, Metric) for m in metrics)
    by_name = {m.name: m for m in metrics}
    assert set(by_name) == {
        "match_accuracy",
        "substantive_false_dup_rate",
        "correction_miss_rate",
        "repeat_open_reduction",
    }
    assert isinstance(by_name["match_accuracy"], MatchAccuracyMetric)
    assert isinstance(by_name["substantive_false_dup_rate"], SubstantiveFalseDupRateMetric)
    assert isinstance(by_name["correction_miss_rate"], CorrectionMissRateMetric)
    assert isinstance(by_name["repeat_open_reduction"], RepeatOpenReductionMetric)
    assert by_name["match_accuracy"].higher_is_better is True
    assert by_name["substantive_false_dup_rate"].higher_is_better is False
    assert by_name["correction_miss_rate"].higher_is_better is False
    assert by_name["repeat_open_reduction"].higher_is_better is True

    # Direct MetricEvaluator usage produces per-metric outputs.
    evaluator = MetricEvaluator(metrics=metrics, aggregate="mean")
    case = OJCase(
        case_id="unit",
        inputs={"event_id": "ce-b529285c262b"},
        label={
            "expected_event_id": "ce-b529285c262b",
            "expected_is_duplicate": False,
            "expected_is_correction": False,
        },
    )
    evaluated = evaluator.evaluate(case, {
        "matched_event_id": "ce-b529285c262b",
        "status": "new_fact",
        "predicted_duplicate": False,
        "correction_detected": False,
        "cursor_present": True,
        "suppressed_already_read_count": 4,
        "surfaced_fact_count": 2,
    })
    assert evaluated.per_metric is not None
    assert set(evaluated.per_metric) == set(by_name)


def test_repeat_open_reduction_metric_is_data_driven_not_constant():
    metric = RepeatOpenReductionMetric()
    label = {"expected_is_duplicate": True, "expected_should_notify": False}
    pred_a = {
        "cursor_present": True,
        "suppressed_already_read_count": 5,
        "surfaced_fact_count": 5,
        "status": "duplicate",
        "predicted_duplicate": True,
        "probe_excluded_by_diff": True,
    }
    pred_b = {
        "cursor_present": True,
        "suppressed_already_read_count": 1,
        "surfaced_fact_count": 9,
        "status": "new_fact",
        "predicted_duplicate": False,
        "probe_excluded_by_diff": False,
    }
    score_a = metric.compute(pred_a, label)
    score_b = metric.compute(pred_b, label)
    assert 0.0 <= score_a <= 1.0 and 0.0 <= score_b <= 1.0
    assert score_a != score_b
    # Changing only the diff/cursor suppression counts must change the result.
    pred_c = dict(pred_a, suppressed_already_read_count=2, surfaced_fact_count=8)
    score_c = metric.compute(pred_c, label)
    assert score_c != score_a
    assert score_a > score_b and score_a > score_c
    # No cursor -> no suppression signal -> 0.0
    assert metric.compute(dict(pred_a, cursor_present=False), label) == 0.0
    # Not hardcoded to 1.0 anywhere in the dataset predictions.
    corpus = AuraTracerCorpus()
    dataset = load_dataset(DATASET_PATH)
    values = [
        metric.compute(predict_case(c, corpus, BASELINE_THRESHOLDS), c["label"])
        for c in dataset["cases"]
    ]
    assert len(set(values)) > 3
    assert all(0.0 <= v <= 1.0 for v in values)
    assert any(v != 1.0 for v in values)


def test_evaluate_split_calls_real_openjiuwen_batch_evaluate(corpus, monkeypatch):
    dataset = load_dataset(DATASET_PATH)
    test_cases = [c for c in dataset["cases"] if c["split"] == "test"]

    calls = []
    original = MetricEvaluator.batch_evaluate

    def spy(self, cases, predicts, num_parallel=1):
        calls.append((type(self).__name__, len(cases), len(predicts)))
        return original(self, cases, predicts, num_parallel)

    monkeypatch.setattr(MetricEvaluator, "batch_evaluate", spy)
    result = evaluate_split(test_cases, corpus, BASELINE_THRESHOLDS, split_name="test")
    assert calls == [("MetricEvaluator", len(test_cases), len(test_cases))]
    assert result["evaluator"]["class"] == "openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator"
    assert result["evaluator"]["batch_evaluate_called"] is True
    # Real metric classes from openjiuwen.agent_evolving are reported.
    for cls_name in result["evaluator"]["metric_classes"]:
        assert cls_name.startswith("auratracer_companion.evolving.")
    assert result["case_count"] == len(test_cases)
    assert 0.0 <= result["composite_goodness"] <= 1.0


def test_report_is_reproducible_and_train_only_tuning(corpus):
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    dataset = load_dataset(DATASET_PATH)
    cases = dataset["cases"]
    train_cases = [c for c in cases if c["split"] == "train"]
    test_cases = [c for c in cases if c["split"] == "test"]

    assert report["dataset"]["leakage_verified"] is True
    assert report["dataset"]["event_id_overlap"] == []
    assert report["dataset"]["case_count"] >= 60
    assert report["dataset"]["test_cases"] >= 20
    assert report["tuning"]["test_used_for_tuning"] is False
    assert report["tuning"]["candidates_evaluated"] > 0
    assert report["evaluator"]["class"].endswith("MetricEvaluator")
    assert any("opentelemetry.exporter" in n for n in report["upstream_notes"])

    # Re-evaluate baseline + tuned thresholds on both splits; must match report.
    baseline = EvalThresholds.from_dict(report["thresholds"]["baseline"])
    tuned = EvalThresholds.from_dict(report["thresholds"]["tuned"])
    assert baseline.to_dict() == BASELINE_THRESHOLDS.to_dict()
    for split_name, split_cases in (("train", train_cases), ("test", test_cases)):
        for label, th in (("baseline", baseline), ("tuned", tuned)):
            recomputed = evaluate_split(split_cases, corpus, th, split_name=split_name)
            stored = report["splits"][split_name][label]
            assert recomputed["composite_goodness"] == stored["composite_goodness"]
            for metric_name in (
                "match_accuracy",
                "substantive_false_dup_rate",
                "correction_miss_rate",
                "repeat_open_reduction",
            ):
                assert (
                    recomputed["metrics"][metric_name]["value"]
                    == stored["metrics"][metric_name]["value"]
                )

    # Tuning guard refuses any non-train case (strict zero-leakage).
    leaked = [dict(test_cases[0])]
    try:
        tune_thresholds(leaked, corpus)
        raise AssertionError("tune_thresholds must refuse test cases")
    except ValueError as exc:
        assert "train" in str(exc)

    # Docs report exists and reflects the same metrics.
    doc_path = ROOT / "docs" / "eval_report.md"
    assert doc_path.is_file()
    doc = doc_path.read_text(encoding="utf-8")
    assert "MetricEvaluator" in doc
    assert "opentelemetry.exporter" in doc
    assert str(report["splits"]["test"]["tuned"]["metrics"]["match_accuracy"]["value"]) in doc
