"""'Explain this clause': no model calls during analysis, then one call per clause the user asks about."""

import pytest
from fastapi.testclient import TestClient
from app.config import Settings, settings
from app.main import app, limits, explain_limits

AI = {"plain_summary": "Plain words.", "who_benefits": "landlord", "risk_level": "low",
      "why_it_matters": "Because.", "what_to_ask_or_negotiate": "Ask.", "evidence_quote": ""}


@pytest.fixture
def on_demand(monkeypatch):
    calls = []
    reply = {"value": AI}

    async def explain(clause, flags, doc_type, lang):
        calls.append((clause.id, [f.flag_id for f in flags], lang))
        return dict(reply["value"]) if reply["value"] else None

    monkeypatch.setattr(settings, "explain_mode", "on_demand")
    monkeypatch.setattr(settings, "explain_scope", "flagged")
    monkeypatch.setattr("app.core.pipeline.model.explain", explain)
    limits.clear()
    explain_limits.clear()
    with TestClient(app) as client:
        sample = client.get("/api/sample/rental").content
        sid = client.post("/api/analyze", files={"file": ("c.txt", sample)}, data={"doc_type": "rental", "lang": "en"}).json()["session_id"]
        client.get(f"/api/analyze/{sid}/stream")
        yield client, sid, calls, reply
    limits.clear()
    explain_limits.clear()


def clauses(client, sid):
    return client.get(f"/api/analyze/{sid}").json()["clauses"]


def test_defaults():
    assert Settings(provider="anthropic").explain_mode == "on_demand"
    assert Settings().explain_mode == "on_demand"
    assert Settings(explain_mode="auto").explain_mode == "auto"
    with pytest.raises(ValueError):
        Settings(explain_mode="sometimes")


def test_analysis_makes_no_model_calls(on_demand):
    client, sid, calls, _ = on_demand
    assert calls == []
    items = clauses(client, sid)
    flagged = [c for c in items if c["flags"]]
    assert flagged and all(c["ai_requestable"] and not c["ai_available"] for c in flagged)
    assert all("Explain this clause" in c["explanation"]["plain_summary"] for c in flagged)
    assert not any(c["ai_requestable"] for c in items if not c["flags"])
    assert client.get("/api/health").json()["explain_mode"] == "on_demand"


def test_explain_one_clause_then_cached(on_demand):
    client, sid, calls, _ = on_demand
    target = next(c for c in clauses(client, sid) if c["flags"])
    cid = target["clause"]["id"]
    response = client.post(f"/api/analyze/{sid}/explain/{cid}")
    assert response.status_code == 200
    item = response.json()
    assert item["ai_available"] and not item["ai_requestable"] and item["confidence"] == "grounded"
    assert item["explanation"]["plain_summary"] == "Plain words."
    # Severity always comes from the rules, never from the model.
    assert item["explanation"]["risk_level"] == target["explanation"]["risk_level"]
    assert calls == [(cid, [f["flag_id"] for f in target["flags"]], "en")]
    # Stored in the session (so the PDF report includes it), and a repeat request does not call the model again.
    assert next(c for c in clauses(client, sid) if c["clause"]["id"] == cid)["ai_available"]
    assert client.post(f"/api/analyze/{sid}/explain/{cid}").status_code == 200
    assert len(calls) == 1
    assert client.get(f"/api/analyze/{sid}/report.pdf").content.startswith(b"%PDF-")


def test_unflagged_unknown_and_deleted(on_demand):
    client, sid, calls, _ = on_demand
    unflagged = next(c for c in clauses(client, sid) if not c["flags"])
    assert client.post(f"/api/analyze/{sid}/explain/{unflagged['clause']['id']}").status_code == 403
    assert client.post(f"/api/analyze/{sid}/explain/no-such-clause").status_code == 404
    assert client.post(f"/api/analyze/{sid}/explain/bad%20id%3B").status_code == 404
    flagged = next(c for c in clauses(client, sid) if c["flags"])["clause"]["id"]
    client.delete(f"/api/analyze/{sid}")
    assert client.post(f"/api/analyze/{sid}/explain/{flagged}").status_code == 404
    assert calls == []


def test_model_failure_is_503_and_retryable(on_demand):
    client, sid, calls, reply = on_demand
    cid = next(c for c in clauses(client, sid) if c["flags"])["clause"]["id"]
    reply["value"] = None
    assert client.post(f"/api/analyze/{sid}/explain/{cid}").status_code == 503
    assert next(c for c in clauses(client, sid) if c["clause"]["id"] == cid)["ai_requestable"]
    reply["value"] = AI
    assert client.post(f"/api/analyze/{sid}/explain/{cid}").status_code == 200


def test_per_ip_limit(on_demand, monkeypatch):
    client, sid, calls, reply = on_demand
    monkeypatch.setattr(settings, "explain_rate_limit", 2)
    reply["value"] = None
    cid = next(c for c in clauses(client, sid) if c["flags"])["clause"]["id"]
    statuses = [client.post(f"/api/analyze/{sid}/explain/{cid}").status_code for _ in range(3)]
    assert statuses == [503, 503, 429]
