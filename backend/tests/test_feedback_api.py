import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.settings import get_settings


class FakeFeedbackRepo:
    feedback = None

    def __init__(self, settings):
        pass

    async def get_runtime_settings(self):
        return None

    async def save_feedback(self, trace_id, feedback):
        type(self).feedback = (trace_id, feedback)


def client(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setattr(main_module, "SupabaseRepo", FakeFeedbackRepo)
    get_settings.cache_clear()
    FakeFeedbackRepo.feedback = None
    return TestClient(main_module.create_app())


def test_feedback_is_saved_for_an_answer_trace(monkeypatch):
    response = client(monkeypatch).post(
        "/api/answers/00000000-0000-0000-0000-000000000001/feedback",
        json={"helpful": False, "reason": "wrong_source"},
    )

    assert response.status_code == 204
    assert FakeFeedbackRepo.feedback == (
        "00000000-0000-0000-0000-000000000001",
        {"helpful": False, "reason": "wrong_source"},
    )


def test_feedback_rejects_an_invalid_trace_id(monkeypatch):
    response = client(monkeypatch).post(
        "/api/answers/not-a-trace/feedback", json={"helpful": True, "reason": "correct"}
    )
    assert response.status_code == 400
    assert FakeFeedbackRepo.feedback is None
