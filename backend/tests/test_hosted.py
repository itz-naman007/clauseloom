"""Hosted Claude API mode, with the Anthropic client replaced by fakes (no key, no network)."""

import asyncio
import json
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app.config import Settings, settings
from app.llm import client as llm
from app.main import app, limits
from app.models import Clause, Flag

CLAUSE = Clause(id="c1", index=1, heading="Deposit", text="The deposit is non-refundable.", page=1, char_start=0, char_end=30)
FLAG = Flag(flag_id="nonrefundable_deposit", severity="high", category="Deposit", matched_text="deposit is non-refundable",
            explanation_template="x", suggestion_template="y")
GOOD = {
    "plain_summary": "You may not get the deposit back.",
    "who_benefits": "landlord",
    "risk_level": "high",
    "why_it_matters": "You could lose money even without damage.",
    "what_to_ask_or_negotiate": "Ask for a refundable deposit.",
    "evidence_quote": "The deposit is non-refundable.",
}


class FakeAuthError(Exception):
    pass


class FakeMessages:
    def __init__(self, reply=None, stop="end_turn", error=None):
        self.calls, self.reply, self.stop, self.error = [], reply, stop, error

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=json.dumps(self.reply))])


def hosted_model(monkeypatch, messages):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setattr(settings, "provider", "anthropic")
    monkeypatch.setattr(settings, "llm_enabled", True)
    model = llm.AnthropicModel()
    model._anthropic = SimpleNamespace(AuthenticationError=FakeAuthError, PermissionDeniedError=FakeAuthError,
                                       NotFoundError=FakeAuthError)
    model.client = SimpleNamespace(messages=messages, models=SimpleNamespace(retrieve=lambda *_: asyncio.sleep(0)))
    model.loaded = True
    return model


def test_settings_for_hosted_provider():
    # Settings reads the environment once at import, so values are passed directly here.
    hosted = Settings(provider="anthropic", explain_scope="")
    assert hosted.hosted and hosted.explain_scope == "flagged" and hosted.force_redaction
    assert hosted.model_name == "claude-haiku-5-5"
    local = Settings(provider="local", explain_scope="")
    assert local.explain_scope == "all" and not local.force_redaction
    with pytest.raises(ValueError):
        Settings(provider="openai")
    with pytest.raises(ValueError):
        Settings(provider="anthropic", anthropic_effort="max")
    # Opting into the hosted API does not relax the local-endpoint check for LLM_BASE_URL.
    with pytest.raises(ValueError):
        Settings(provider="anthropic", llm_base_url="https://api.example.com")


def test_explain_uses_structured_output(monkeypatch):
    messages = FakeMessages(reply=GOOD)
    model = hosted_model(monkeypatch, messages)
    result = asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert result["plain_summary"] == GOOD["plain_summary"]
    call = messages.calls[0]
    assert call["model"] == settings.anthropic_model
    assert call["output_config"]["effort"] == settings.anthropic_effort
    schema = call["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False
    assert "maxLength" not in json.dumps(schema) and "title" not in schema
    assert "temperature" not in call
    assert "non-refundable" in call["messages"][0]["content"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_unusable_stop_reason_falls_back(monkeypatch, stop):
    model = hosted_model(monkeypatch, FakeMessages(reply=GOOD, stop=stop))
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None


def test_ungrounded_reply_is_rejected(monkeypatch):
    bad = dict(GOOD, evidence_quote="The deposit doubles every month.")
    model = hosted_model(monkeypatch, FakeMessages(reply=bad))
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None


def test_bad_credentials_stop_further_calls(monkeypatch):
    messages = FakeMessages(error=FakeAuthError("invalid x-api-key"))
    model = hosted_model(monkeypatch, messages)
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert model.loaded is False
    calls = len(messages.calls)
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert len(messages.calls) == calls


def test_flagged_scope_sends_only_flagged_clauses_and_forces_redaction(monkeypatch):
    sent, other_calls = [], []

    async def explain(clause, flags, doc_type, lang):
        sent.append((clause.text, [f.flag_id for f in flags]))
        return None

    async def forbidden(*args, **kwargs):
        other_calls.append(args)
        return None

    monkeypatch.setattr(settings, "explain_scope", "flagged")
    monkeypatch.setattr(settings, "force_redaction", True)
    monkeypatch.setattr(settings, "provider", "anthropic")
    monkeypatch.setattr("app.core.pipeline.model.explain", explain)
    monkeypatch.setattr("app.core.pipeline.model.classify", forbidden)
    monkeypatch.setattr("app.core.pipeline.model.extract_term", forbidden)
    limits.clear()
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["provider"] == "anthropic" and health["redaction_required"] and health["explain_scope"] == "flagged"
        text = client.get("/api/sample/rental").content
        sid = client.post("/api/analyze", files={"file": ("contract.txt", text)},
                          data={"doc_type": "auto", "lang": "en", "redact_pii": "false"}).json()["session_id"]
        client.get(f"/api/analyze/{sid}/stream")
        result = client.get(f"/api/analyze/{sid}").json()
        client.delete(f"/api/analyze/{sid}")
    limits.clear()
    assert sent and all(flags for _, flags in sent)
    assert not other_calls
    unflagged = [c for c in result["clauses"] if not c["flags"] and not c.get("boilerplate")]
    assert unflagged and all("not sent" in c["explanation"]["plain_summary"] for c in unflagged)
    assert any("redaction" in w.lower() for w in result["doc_info"]["warnings"])
