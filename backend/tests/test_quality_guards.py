import pytest
from app.rag import validate_claims
from app.chat_client import GeneratedAnswer
from app.rag import RagService
from test_rag_flow import FakeEmbeddings, FakeRepo, FakeChat, MATCH


def test_quote_must_exist_in_cited_source():
    assert validate_claims([{"text": "Run a destructive reset.", "source_ids": ["chunk-1"],
                             "evidence_quote": "Run a destructive reset."}], [MATCH]) == "evidence_quote_not_found"


@pytest.mark.asyncio
async def test_uncited_free_text_is_never_exposed():
    chat = FakeChat([GeneratedAnswer(
        answer="Invented uncited claim.",
        claims=[{"text": "Check Render logs.", "source_ids": ["chunk-1"],
                 "evidence_quote": "Check Render logs"}],
    )])
    result = await RagService(FakeEmbeddings(), FakeRepo(), chat).answer_question("What to check?")
    assert "Invented" not in result.answer
    assert result.answer == "Check Render logs. [S1]"


@pytest.mark.asyncio
async def test_chinese_no_evidence_response_is_localized():
    result = await RagService(FakeEmbeddings(), FakeRepo(matches=[]), FakeChat()).answer_question("公司明年收入是多少？")
    assert "没有足够的证据" in result.answer
