from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    chat_model: str
    embedding_model: str
    embedding_dimensions: int


class RuntimeSettings(BaseModel):
    embedding_base_url: str = Field(min_length=1, max_length=500)
    embedding_model: str = Field(min_length=1, max_length=120)
    embedding_dimensions: int = Field(ge=128, le=10000)
    chat_base_url: str = Field(min_length=1, max_length=500)
    chat_model: str = Field(min_length=1, max_length=120)


class UpdateRuntimeSettings(RuntimeSettings):
    """Public model settings returned by and accepted by the settings API."""


class DocumentSummary(BaseModel):
    id: str
    title: str
    file_name: str
    file_type: str
    tags: list[str] = Field(default_factory=list)
    status: str
    chunk_count: int
    storage_path: str | None = None


class Citation(BaseModel):
    chunk_id: str = ""
    document_id: str
    document_title: str
    content: str
    similarity: float
    chunk_index: int


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    match_count: int = Field(default=5, ge=1, le=8)


class AnswerClaim(BaseModel):
    text: str
    source_ids: list[str]
    evidence_quote: str


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    status: Literal["grounded", "insufficient_evidence"] = "grounded"
    claims: list[AnswerClaim] = Field(default_factory=list)
    validation: str = "not_checked"
    trace_id: str | None = None


class FeedbackRequest(BaseModel):
    helpful: bool
    reason: Literal["correct", "missing_context", "incorrect_answer", "wrong_source", "other"] = "other"
