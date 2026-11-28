import re
from fastapi.testclient import TestClient
from app.main import app
from app.rules import engine
from app.rules.references import catalog, references_for


def known_rule_ids():
    ids = {rule[0] for rules in engine.RULES.values() for rule in rules}
    # Rules created in code rather than in the RULES table.
    source = open(engine.__file__, encoding="utf-8").read()
    ids |= set(re.findall(r'"([a-z_]+)",\s*\n?\s*"(?:low|medium|high)"', source))
    ids |= set(re.findall(r'\(\s*"(missing_[a-z_]+)"', source))
    ids |= {"large_deposit", "unspecified_escalation", "notice_asymmetry", "registration_check", "slow_payment"}
    return ids


def test_catalog_is_valid_and_links_real_rules():
    data = catalog()
    known = known_rule_ids()
    for doc_type, mapping in data["links"].items():
        assert doc_type in {"rental", "freelance"}
        for rule_id in mapping:
            assert rule_id in known, f"{doc_type}.{rule_id} is not a rule the engine can raise"
    for sid, entry in data["sources"].items():
        assert entry["summary"] and entry["summary_hi"], sid
        assert entry["url"].startswith("https://"), sid
        assert bool(entry["applies"]) == bool(entry["applies_hi"]), sid
        # Summaries orient the reader; they must not declare a clause illegal.
        assert not re.search(r"\billegal\b|\bunenforceable\b", entry["summary"], re.I), sid


def test_lookup_by_rule_and_jurisdiction():
    deposit = references_for("nonrefundable_deposit", "rental")
    assert [r["id"] for r in deposit] == ["mta_s11"]
    assert deposit[0]["applies"]
    assert references_for("nonrefundable_deposit", "freelance") == []
    assert references_for("no_such_rule", "rental") == []
    assert references_for("nonrefundable_deposit", "rental", "default") == []


def test_stream_attaches_references_outside_the_prompt(monkeypatch):
    prompts = []

    async def spy(clause, flags, doc_type, lang):
        prompts.append([f.model_dump() for f in flags])
        return None

    monkeypatch.setattr("app.core.pipeline.model.explain", spy)
    with TestClient(app) as client:
        for kind in ["rental", "freelance"]:
            sample = client.get("/api/sample/" + kind)
            sid = client.post(
                "/api/analyze", files={"file": ("sample.txt", sample.content)}, data={"doc_type": kind, "lang": "en"}
            ).json()["session_id"]
            client.get(f"/api/analyze/{sid}/stream")
            result = client.get(f"/api/analyze/{sid}").json()
            flags = [f for c in result["clauses"] for f in c["flags"]]
            assert all("references" in f for f in flags)
            assert any(f["references"] for f in flags), f"no {kind} sample flag has a reference"
            pdf = client.get(f"/api/analyze/{sid}/report.pdf")
            assert pdf.content.startswith(b"%PDF-")
            client.delete(f"/api/analyze/{sid}")
    assert all("references" not in flag for flags in prompts for flag in flags)
