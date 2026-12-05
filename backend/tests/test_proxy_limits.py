"""Visitor address behind a reverse proxy, and the site-wide daily cap on AI explanations."""

from types import SimpleNamespace
import pytest
from app.config import Settings, settings
from app.main import client_ip, explain_daily, explain_limits
from test_explain_on_demand import on_demand, clauses  # noqa: F401  (fixture)


def request(peer, forwarded=None):
    headers = {"x-forwarded-for": forwarded} if forwarded is not None else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_off_uses_direct_peer(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_for", "off")
    assert client_ip(request("10.0.0.7", "1.1.1.1")) == "10.0.0.7"


@pytest.mark.parametrize("forwarded,expected", [
    ("1.1.1.1", "1.1.1.1"),                          # visitor only
    ("1.1.1.1, 10.20.30.40", "1.1.1.1"),             # visitor, then Render's private proxy address
    ("9.9.9.9, 1.1.1.1, 10.20.30.40", "1.1.1.1"),    # visitor tried to spoof 9.9.9.9 on the left
    ("not-an-ip, 1.1.1.1, 172.16.0.2", "1.1.1.1"),   # junk entries are skipped
    ("2606:4700:4700::1111, 10.0.0.1", "2606:4700:4700::1111"),
    ("10.0.0.1, 192.168.1.1", "10.0.0.7"),           # no public address: fall back to the peer
    ("", "10.0.0.7"),
])
def test_rightmost_public(monkeypatch, forwarded, expected):
    monkeypatch.setattr(settings, "forwarded_for", "rightmost_public")
    assert client_ip(request("10.0.0.7", forwarded)) == expected


def test_invalid_mode_rejected():
    with pytest.raises(ValueError):
        Settings(forwarded_for="trust_everything")


def test_daily_cap_applies_across_visitors(on_demand, monkeypatch):  # noqa: F811
    client, sid, calls, _ = on_demand
    monkeypatch.setattr(settings, "explain_daily_limit", 2)
    monkeypatch.setattr(settings, "forwarded_for", "rightmost_public")
    explain_daily.clear()
    explain_limits.clear()
    cid = next(c for c in clauses(client, sid) if c["flags"])["clause"]["id"]
    statuses = [client.post(f"/api/analyze/{sid}/explain/{cid}", headers={"X-Forwarded-For": f"8.8.4.{n}"}).status_code
                for n in range(3)]
    explain_daily.clear()
    assert statuses == [200, 200, 429]  # three different visitors, one shared daily budget
