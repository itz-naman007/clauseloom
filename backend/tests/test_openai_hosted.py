"""OpenAI-compatible hosted provider (e.g. Groq), with HTTP replaced by httpx.MockTransport."""

import asyncio
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from app.config import Settings, settings
from app.llm import client as llm
from app.main import app
from test_hosted import CLAUSE, FLAG, GOOD

KEY = "test-key-not-real"


def make_model(monkeypatch, handler, mode="json_schema"):
    monkeypatch.setenv("HOSTED_LLM_API_KEY", KEY)
    monkeypatch.setattr(settings, "provider", "openai_compatible")
    monkeypatch.setattr(settings, "hosted_url", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(settings, "hosted_model", "test-model")
    monkeypatch.setattr(settings, "hosted_json_mode", mode)
    monkeypatch.setattr(settings, "llm_enabled", True)
    model = llm.HostedOpenAIModel()
    model._transport = httpx.MockTransport(handler)
    model.loaded = True
    return model


def reply(content, finish="stop", status=200, headers=None):
    body = {"choices": [{"message": {"content": json.dumps(content)}, "finish_reason": finish}]}
    return httpx.Response(status, json=body, headers=headers)


def test_config_allowlist_and_https():
    ok = Settings(provider="openai_compatible", hosted_url="https://api.groq.com/openai/v1", hosted_model="m", explain_scope="")
    assert ok.hosted and ok.force_redaction and ok.explain_scope == "flagged" and ok.provider_name == "Groq"
    for url in ["http://api.groq.com/openai/v1", "https://evil.example/v1", "https://user:pw@api.groq.com/v1",
                "https://api.groq.com:8443/v1", "https://api.groq.com/v1?x=1"]:
        with pytest.raises(ValueError):
            Settings(provider="openai_compatible", hosted_url=url, hosted_model="m")
    with pytest.raises(ValueError):
        Settings(provider="openai_compatible", hosted_url="https://api.groq.com/openai/v1", hosted_model="")
    with pytest.raises(ValueError):
        Settings(provider="openai_compatible", hosted_url="https://x.example/v1", hosted_model="m",
                 hosted_allowed_hosts=("*",))


def test_request_shape_and_key_only_in_header(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return reply(GOOD)

    model = make_model(monkeypatch, handler)
    result = asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert result["plain_summary"] == GOOD["plain_summary"]
    request = seen[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert KEY not in request.content.decode()
    assert body["model"] == "test-model" and body["response_format"]["type"] == "json_schema"
    assert "maxLength" not in json.dumps(body["response_format"])


def test_strict_schema_closes_every_object():
    # Found live: Groq rejects strict schemas unless every object sets additionalProperties: false.
    schema = {"type": "object", "title": "T", "properties": {
        "hello": {"type": "string", "maxLength": 5},
        "nested": {"type": "object", "properties": {"x": {"type": "string"}}},
    }}
    strict = llm._strict_schema(schema)
    assert strict["additionalProperties"] is False
    assert strict["properties"]["nested"]["additionalProperties"] is False
    assert "title" not in strict and "maxLength" not in strict["properties"]["hello"]


def test_json_object_mode_puts_schema_in_instructions(monkeypatch):
    seen = []
    model = make_model(monkeypatch, lambda r: seen.append(r) or reply(GOOD), mode="json_object")
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    body = json.loads(seen[0].content)
    assert body["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in body["messages"][0]["content"] and "who_benefits" in body["messages"][0]["content"]


def test_redirects_are_not_followed(monkeypatch):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(307, headers={"location": "https://attacker.example/steal"})

    model = make_model(monkeypatch, handler)
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert all(url.startswith("https://api.groq.com/") for url in seen)


def test_auth_failure_stops_calls(monkeypatch):
    seen = []
    model = make_model(monkeypatch, lambda r: seen.append(r) or httpx.Response(401, json={"error": "bad key"}))
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert model.loaded is False
    count = len(seen)
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert len(seen) == count


def test_long_rate_limit_falls_back_without_waiting(monkeypatch):
    seen = []
    model = make_model(monkeypatch, lambda r: seen.append(r) or httpx.Response(429, headers={"retry-after": "45"}))
    monkeypatch.setattr(settings, "hosted_max_wait", 5)
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en")) is None
    assert len(seen) == 1  # the retry inside explain() hits the pause, not the API
    assert model.paused_until > 0


def test_short_rate_limit_waits_then_succeeds(monkeypatch):
    # Found live: free tiers reset the per-minute token budget within seconds, so a short wait beats falling back.
    responses = [httpx.Response(429, headers={"retry-after": "0.6"}), reply(GOOD)]
    model = make_model(monkeypatch, lambda r: responses.pop(0))
    monkeypatch.setattr(settings, "hosted_max_wait", 5)
    result = asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert result and result["plain_summary"] == GOOD["plain_summary"] and not responses


def test_low_token_budget_pauses_before_429(monkeypatch):
    headers = {"x-ratelimit-remaining-tokens": "300", "x-ratelimit-reset-tokens": "12.5s",
               "x-ratelimit-remaining-requests": "900", "x-ratelimit-reset-requests": "2m0s"}
    model = make_model(monkeypatch, lambda r: reply(GOOD, headers=headers))
    monkeypatch.setattr(settings, "hosted_token_reserve", 1500)
    import time
    assert asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert 11 < model.paused_until - time.monotonic() <= 12.5


def test_daily_quota_exhausted_fails_fast(monkeypatch):
    headers = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "7h5m"}
    model = make_model(monkeypatch, lambda r: reply(GOOD, headers=headers))
    import time
    asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert model.paused_until - time.monotonic() > settings.hosted_max_wait


@pytest.mark.parametrize("value,seconds", [("42.397s", 42.397), ("929ms", 0.929), ("17m16.8s", 1036.8), ("1h2m3s", 3723),
                                           ("7", 7.0), ("nonsense", 5.0), (None, 5.0)])
def test_duration_parsing(value, seconds):
    assert llm.HostedOpenAIModel._seconds(value, 5.0) == pytest.approx(seconds)


def test_reasoning_effort_sent_only_when_set(monkeypatch):
    seen = []
    model = make_model(monkeypatch, lambda r: seen.append(json.loads(r.content)) or reply(GOOD))
    monkeypatch.setattr(settings, "hosted_reasoning_effort", "")
    asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    monkeypatch.setattr(settings, "hosted_reasoning_effort", "low")
    asyncio.run(model.explain(CLAUSE, [FLAG], "rental", "en"))
    assert "reasoning_effort" not in seen[0] and seen[1]["reasoning_effort"] == "low"


def test_errors_never_contain_key_or_body(monkeypatch):
    model = make_model(monkeypatch, lambda r: httpx.Response(500, text=f"echo {KEY} secret body"))
    with pytest.raises(RuntimeError) as error:
        asyncio.run(model._request("s", "u", {"type": "object"}))
    assert KEY not in str(error.value) and "secret body" not in str(error.value)


def test_oversized_or_truncated_replies_are_rejected(monkeypatch):
    big = make_model(monkeypatch, lambda r: reply(dict(GOOD, plain_summary="x" * 70000)))
    assert asyncio.run(big.explain(CLAUSE, [FLAG], "rental", "en")) is None
    cut = make_model(monkeypatch, lambda r: reply(GOOD, finish="length"))
    assert asyncio.run(cut.explain(CLAUSE, [FLAG], "rental", "en")) is None


def test_no_key_means_unavailable(monkeypatch):
    model = make_model(monkeypatch, lambda r: httpx.Response(200, json={"data": []}))
    monkeypatch.delenv("HOSTED_LLM_API_KEY")
    assert asyncio.run(model.available()) is False


def test_health_names_provider(monkeypatch):
    monkeypatch.setattr(settings, "provider", "openai_compatible")
    monkeypatch.setattr(settings, "hosted_name", "Groq")
    with TestClient(app) as client:
        health = client.get("/api/health").json()
    assert health["provider"] == "openai_compatible" and health["provider_name"] == "Groq"
