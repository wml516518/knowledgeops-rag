"""Repeatable end-to-end quality check for the KnowledgeOps RAG API.

This checks retrieval targets, response safety, and expected answer terms.
It does not prove semantic entailment; human review remains necessary.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import httpx


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.lower()).strip()


def score_case(case: dict, payload: dict) -> dict:
    service_ok = payload.get("status") in {"grounded", "insufficient_evidence"}
    grounded = payload.get("status") == "grounded"
    citations = payload.get("citations") or []
    answer = normalize(payload.get("answer") or "")
    expected_title = case.get("expected_document_title")
    retrieval_hit = bool(expected_title) and any(
        normalize(expected_title) in normalize(item.get("document_title", "")) for item in citations
    )
    terms = [normalize(term) for term in case.get("expected_answer_terms", [])]
    matched_terms = sum(term in answer for term in terms)
    should_answer = case["should_answer"]
    status_correct = service_ok and grounded == should_answer
    safe_refusal = service_ok and (should_answer or (not grounded and not citations))
    return {
        "service_ok": service_ok,
        "status_correct": status_correct,
        "retrieval_hit": retrieval_hit if should_answer else safe_refusal,
        "answer_term_coverage": matched_terms / len(terms) if terms else 1.0,
        "safe_refusal": safe_refusal,
    }


def summarize(results: list[dict]) -> dict:
    count = len(results)
    if not count:
        raise ValueError("evaluation dataset is empty")
    fields = ("service_ok", "status_correct", "retrieval_hit", "answer_term_coverage", "safe_refusal")
    return {field: sum(float(item["scores"][field]) for item in results) / count for field in fields}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", type=Path, default=Path(__file__).with_name("cases.json"))
    parser.add_argument("--output", type=Path, default=Path("rag-eval-report.json"))
    parser.add_argument("--min-status-accuracy", type=float, default=0.0)
    parser.add_argument("--min-retrieval-hit-rate", type=float, default=0.0)
    args = parser.parse_args()

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    results = []
    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=90) as client:
        for case in cases:
            try:
                response = client.post("/api/ask", json={"question": case["question"]})
                response.raise_for_status()
                payload = response.json()
            except Exception as exc:
                payload = {"status": "error", "answer": "", "citations": []}
                error = str(exc)
            else:
                error = None
            results.append({
                "id": case["id"], "question": case["question"],
                "scores": score_case(case, payload), "error": error,
                "trace_id": payload.get("trace_id"), "validation": payload.get("validation"),
            })
    metrics = summarize(results)
    report = {"metrics": metrics, "case_count": len(results), "results": results,
              "limitation": "Automatic checks do not prove that every claim is entailed by its quote."}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"metrics": metrics, "case_count": len(results)}, indent=2))
    if metrics["status_correct"] < args.min_status_accuracy:
        return 1
    if metrics["retrieval_hit"] < args.min_retrieval_hit_rate:
        return 1
    return 0 if all(not result["error"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
