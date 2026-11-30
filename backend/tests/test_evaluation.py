import json
from pathlib import Path

from evaluation.run_eval import score_case, summarize

CASES = json.loads((Path(__file__).parents[1] / "evaluation" / "cases.json").read_text())


def test_evaluation_dataset_has_50_to_100_unique_and_mixed_cases():
    assert 50 <= len(CASES) <= 100
    assert len({case["id"] for case in CASES}) == len(CASES)
    assert sum(case["should_answer"] for case in CASES) >= 30
    assert sum(not case["should_answer"] for case in CASES) >= 10


def test_answerable_cases_define_retrieval_targets():
    for case in CASES:
        if case["should_answer"]:
            assert case["expected_document_title"]
            assert case["expected_answer_terms"]


def test_score_case_flags_wrong_source_and_unsafe_refusal():
    case = next(case for case in CASES if case["should_answer"])
    payload = {"status": "grounded", "answer": "unrelated", "citations": []}
    score = score_case(case, payload)
    assert score["retrieval_hit"] is False
    assert score["answer_term_coverage"] == 0


def test_summary_reports_all_quality_dimensions():
    case = CASES[0]
    result = {"id": case["id"], "scores": score_case(case, {
        "status": "grounded", "answer": " ".join(case["expected_answer_terms"]),
        "citations": [{"document_title": case["expected_document_title"]}],
    })}
    metrics = summarize([result])
    assert set(metrics) == {"service_ok", "status_correct", "retrieval_hit", "answer_term_coverage", "safe_refusal"}
    assert all(value == 1.0 for value in metrics.values())


def test_service_errors_do_not_count_as_successful_refusals():
    case = next(case for case in CASES if not case["should_answer"])
    score = score_case(case, {"status": "error", "answer": "", "citations": []})
    assert score["service_ok"] is False
    assert score["status_correct"] is False
    assert score["safe_refusal"] is False
