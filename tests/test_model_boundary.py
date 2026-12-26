import pytest

from aftercare.conversation import parse_model
from aftercare.policy import DomainError


def test_model_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("AFTERCARE_LLM_ENABLED", raising=False)
    with pytest.raises(DomainError) as error:
        parse_model("改签", {}, "2026-06-01T12:00:00+00:00")
    assert error.value.code == "MODEL_CONFIG"


def test_model_only_typed_facts_no_execution_fields(monkeypatch):
    monkeypatch.setenv("AFTERCARE_LLM_ENABLED", "1")
    monkeypatch.setenv("AFTERCARE_LLM_URL", "https://unused.example.test")
    monkeypatch.setenv("AFTERCARE_LLM_MODEL", "isolated-fake")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": '{"reservation_id":"AF1001","action":"change","date":"2026-06-06"}'}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10}}

    class Client:
        def __init__(self, **kwargs):
            assert not kwargs["follow_redirects"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            assert "tools" not in kwargs["json"]
            return Response()

    monkeypatch.setattr("aftercare.conversation.httpx.Client", Client)
    facts, metrics = parse_model("模拟需求", {}, "2026-06-01T12:00:00+00:00")
    assert facts["date"] == "2026-06-06"
    assert metrics["usage"]["prompt_tokens"] == 20


def test_request_schema_rejects_model_confirmation():
    from pydantic import ValidationError
    from aftercare.models import RequestPatch

    with pytest.raises(ValidationError):
        RequestPatch.model_validate({"confirmed": True, "amount": 0})
