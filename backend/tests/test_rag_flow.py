import pytest

from app.chat_client import ChatResponseFormatError, GeneratedAnswer, parse_grounded_response
from app.rag import RagService


MATCH = {
    "chunk_id": "chunk-1",
    "document_id": "doc-1",
    "document_title": "Render Runbook",
    "content": "Check Render logs and verify the start command.",
    "similarity": 0.91,
    "chunk_index": 0,
}


class FakeEmbeddings:
    async def embed_texts(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeRepo:
    def __init__(self, matches=None):
        self.matches = [MATCH] if matches is None else matches
        self.match_call = None
        self.saved = None

    async def match_chunks(self, embedding, query_text, match_count, similarity_threshold):
        self.match_call = (embedding, query_text, match_count, similarity_threshold)
        return self.matches

    async def save_chat(self, question, answer, citations):
        self.saved = (question, answer, citations)


class FakeChat:
    def __init__(self, responses=None):
        self.responses = responses or [
            GeneratedAnswer(
                answer="Check the logs and start command [S1].",
                claims=[{"text": "Check logs and the start command.", "source_ids": ["chunk-1"], "evidence_quote": "Check Render logs"}],
            )
        ]
        self.calls = []

    async def answer(self, question, citations, validation_error=None):
        self.calls.append((question, citations, validation_error))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.mark.asyncio
async def test_rag_service_returns_grounded_answer_and_validated_claims():
    repo = FakeRepo()
    service = RagService(embeddings=FakeEmbeddings(), repo=repo, chat=FakeChat())

    result = await service.answer_question("How do I fix a failed deploy?", match_count=3)

    assert result.status == "grounded"
    assert result.answer.startswith("Check logs and the start command.")
    assert result.citations[0].chunk_id == "chunk-1"
    assert result.claims[0].source_ids == ["chunk-1"]
    assert repo.match_call == ([0.1, 0.2, 0.3], "How do I fix a failed deploy?", 3, 0.2)
    assert repo.saved is not None


@pytest.mark.asyncio
async def test_rag_service_returns_insufficient_evidence_without_calling_chat():
    chat = FakeChat()
    service = RagService(embeddings=FakeEmbeddings(), repo=FakeRepo(matches=[]), chat=chat)

    result = await service.answer_question("What is the unreleased migration plan?")

    assert result.status == "insufficient_evidence"
    assert result.claims == []
    assert result.citations == []
    assert chat.calls == []


@pytest.mark.asyncio
async def test_rag_service_retries_once_when_model_cites_an_unknown_source():
    invalid = GeneratedAnswer(
        answer="Restart production [S9].",
        claims=[{"text": "Restart production.", "source_ids": ["chunk-9"], "evidence_quote": "Restart production"}],
    )
    valid = GeneratedAnswer(
        answer="Check the logs [S1].",
        claims=[{"text": "Check the logs.", "source_ids": ["chunk-1"], "evidence_quote": "Check Render logs"}],
    )
    chat = FakeChat([invalid, valid])
    service = RagService(embeddings=FakeEmbeddings(), repo=FakeRepo(), chat=chat)

    result = await service.answer_question("How do I diagnose the deploy?")

    assert result.status == "grounded"
    assert result.claims[0].source_ids == ["chunk-1"]
    assert len(chat.calls) == 2
    assert "chunk-9" in chat.calls[1][2]


@pytest.mark.asyncio
async def test_rag_service_withholds_answer_when_citation_repair_fails():
    invalid = GeneratedAnswer(
        answer="Restart production [S9].",
        claims=[{"text": "Restart production.", "source_ids": ["chunk-9"], "evidence_quote": "Restart production"}],
    )
    chat = FakeChat([invalid, invalid])
    service = RagService(embeddings=FakeEmbeddings(), repo=FakeRepo(), chat=chat)

    result = await service.answer_question("How do I diagnose the deploy?")

    assert result.status == "insufficient_evidence"
    assert result.claims == []
    assert result.citations == []
    assert "withheld" in result.answer.lower()


@pytest.mark.asyncio
async def test_rag_service_withholds_answer_when_model_output_is_malformed():
    chat = FakeChat([
        ChatResponseFormatError("invalid_json"),
        ChatResponseFormatError("invalid_json"),
    ])
    service = RagService(embeddings=FakeEmbeddings(), repo=FakeRepo(), chat=chat)

    result = await service.answer_question("How do I diagnose the deploy?")

    assert result.status == "insufficient_evidence"
    assert len(chat.calls) == 2


def test_parse_grounded_response_accepts_json_code_fence():
    parsed = parse_grounded_response(
        '```json\n{"answer":"Check logs [S1].","claims":[{"text":"Check logs.","source_ids":["chunk-1"],"evidence_quote":"Check logs"}],"insufficient_evidence":false}\n```'
    )

    assert parsed.answer == "Check logs [S1]."
    assert parsed.claims[0]["source_ids"] == ["chunk-1"]
    assert parsed.insufficient_evidence is False


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '{"answer":"missing claims","claims":[],"insufficient_evidence":false}',
        '{"answer":"blank source","claims":[{"text":"x","source_ids":[]}],"insufficient_evidence":false}',
    ],
)
def test_parse_grounded_response_rejects_unsafe_shapes(raw):
    with pytest.raises(ChatResponseFormatError):
        parse_grounded_response(raw)
