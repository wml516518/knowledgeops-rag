import logging
import re
import time
import uuid

from app.chat_client import ChatResponseFormatError
from app.schemas import AnswerClaim, AskResponse, Citation

logger = logging.getLogger(__name__)


def refusal(question: str, withheld: bool = False) -> AskResponse:
    chinese = bool(re.search(r"[\u4e00-\u9fff]", question))
    if chinese:
        message = "回答未通过引用校验，已隐藏。请补充更明确的资料或缩小问题范围。" if withheld else "现有知识库没有足够的证据回答这个问题，请补充相关文档或缩小问题范围。"
    else:
        message = "Answer withheld because citation validation failed. Add clearer sources or narrow the question." if withheld else "The indexed sources do not provide enough evidence to answer. Add relevant documents or narrow the question."
    return AskResponse(answer=message, citations=[], status="insufficient_evidence",
                       validation="failed" if withheld else "insufficient_evidence")


def validate_claims(claims: list[dict], sources: list[dict]) -> str | None:
    if not claims:
        return "missing_claims"
    available = {item["chunk_id"]: item["content"] for item in sources}
    for claim in claims:
        ids = claim.get("source_ids", [])
        if not ids:
            return "missing_source_ids"
        unknown = [source_id for source_id in ids if source_id not in available]
        if unknown:
            return "unknown_source_ids: " + ", ".join(unknown)
        quote = claim.get("evidence_quote", "").strip()
        if not quote or not any(quote in available[source_id] for source_id in ids):
            return "evidence_quote_not_found"
        if not claim.get("text", "").strip():
            return "empty_claim"
    return None


class RagService:
    def __init__(self, embeddings, repo, chat):
        self.embeddings = embeddings
        self.repo = repo
        self.chat = chat

    async def answer_question(self, question: str, match_count: int = 5) -> AskResponse:
        started = time.monotonic()
        query_embedding = (await self.embeddings.embed_texts([question]))[0]
        matches = await self.repo.match_chunks(
            query_embedding, query_text=question, match_count=match_count, similarity_threshold=0.2,
        )
        # Some legacy RPC versions omit IDs. Document ID + index is stable for that index.
        matches = [{**item, "chunk_id": item.get("chunk_id") or
                    f"{item['document_id']}:{item['chunk_index']}"} for item in matches]
        if not matches:
            result = refusal(question)
        else:
            validation_error = None
            result = refusal(question, withheld=True)
            for _ in range(2):
                try:
                    generated = await self.chat.answer(question, matches, validation_error)
                except ChatResponseFormatError as exc:
                    validation_error = str(exc)
                    continue
                if generated.insufficient_evidence:
                    result = refusal(question)
                    break
                validation_error = validate_claims(generated.claims, matches)
                if validation_error:
                    continue
                used = {source_id for claim in generated.claims for source_id in claim["source_ids"]}
                citations = [Citation(**item) for item in matches if item["chunk_id"] in used]
                labels = {item.chunk_id: f"S{index + 1}" for index, item in enumerate(citations)}
                # Render only validated claims. Provider's uncited free-text answer is never displayed.
                answer = "\n\n".join(
                    claim["text"].strip() + " " + " ".join(f"[{labels[i]}]" for i in dict.fromkeys(claim["source_ids"]))
                    for claim in generated.claims
                )
                result = AskResponse(answer=answer, citations=citations,
                                     claims=[AnswerClaim(**claim) for claim in generated.claims],
                                     status="grounded", validation="references_and_quotes_checked")
                break
        trace_id = str(uuid.uuid4())
        result.trace_id = trace_id
        metadata = {"trace_id": trace_id, "status": result.status,
                    "validation": result.validation,
                    "latency_ms": round((time.monotonic() - started) * 1000),
                    "context_chars": sum(len(item["content"]) for item in matches),
                    "retrieved_chunks": [{"chunk_id": item["chunk_id"], "similarity": item["similarity"]}
                                         for item in matches]}
        # A history outage must not replace a validated answer with an API failure.
        try:
            await self.repo.save_chat(question, result.answer,
                                      [item.model_dump() for item in result.citations])
        except Exception:
            logger.exception("chat_history_save_failed trace_id=%s", trace_id)
        if hasattr(self.repo, "save_answer_trace"):
            try:
                await self.repo.save_answer_trace(question, result.model_dump(), metadata)
            except Exception:
                # Do not offer feedback for a trace that was not persisted.
                result.trace_id = None
                logger.exception("answer_trace_save_failed trace_id=%s", trace_id)
        else:
            result.trace_id = None
        logger.info("rag_result trace_id=%s status=%s latency_ms=%s", trace_id, result.status, metadata["latency_ms"])
        return result
