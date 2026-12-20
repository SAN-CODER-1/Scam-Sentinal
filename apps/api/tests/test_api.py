import pytest

fastapi = pytest.importorskip("fastapi")

from app.main import create_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def client():
    return TestClient(create_app())


def test_health_and_overview(client):
    assert client.get("/health").json()["status"] == "ok"
    ov = client.get("/api/v1/overview").json()
    assert ov["complaints"] == 12
    assert ov["campaigns"] == 0
    assert ov["proposed_links"] >= 7


def test_complaints_sorted_by_risk_and_have_spans(client):
    rows = client.get("/api/v1/complaints").json()
    scores = [r["risk"]["rule_score"] for r in rows]
    assert scores == sorted(scores, reverse=True)
    assert all(i["type"] and i["start"] <= i["end"] for r in rows for i in r["indicators"])


def test_review_flow_creates_campaign_and_successor_alert(client):
    r = client.post("/api/v1/correlations/CS-001/CS-002/review", json={"decision": "approved", "actor": "analyst-1"})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    client.post("/api/v1/correlations/CS-001/CS-006/review", json={"decision": "approved", "actor": "analyst-1"})
    campaigns = client.get("/api/v1/campaigns").json()
    assert len(campaigns) == 1 and campaigns[0]["members"] == ["CS-001", "CS-002", "CS-006"]

    alert_resp = client.post("/api/v1/monitor/simulate-successor").json()
    alerts = alert_resp["alerts_raised"]
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["type"] == "successor_domain" and alert["confidence"] == "high"
    assert alert["new_domains"] == ["wallet-safe-jobs.example"]
    kinds = {m["pattern_type"] for m in alert["matched_patterns"]}
    assert {"upi", "template_hash"} <= kinds

    # analyst triage
    assert client.post(f"/api/v1/alerts/{alert['id']}/dismiss", json={"actor": "analyst-1"}).status_code == 200
    assert client.get("/api/v1/overview").json()["open_alerts"] == 0


def test_rejecting_a_link_prevents_campaign(client):
    r = client.post("/api/v1/correlations/CS-004/CS-009/review", json={"decision": "rejected", "actor": "analyst-1"})
    assert r.json()["status"] == "rejected"
    assert client.get("/api/v1/campaigns").json() == []


def test_unknown_correlation_is_404(client):
    r = client.post("/api/v1/correlations/CS-001/CS-012/review", json={"decision": "approved"})
    assert r.status_code == 404


def test_import_validates_rows(client):
    resp = client.post(
        "/api/v1/complaints/import",
        json={
            "actor": "analyst-1",
            "rows": [
                {"complaint_id": "IMP-1", "message": "Pay registration fee to newscam@ybl now", "platform": "SMS", "reported_date": "2026-12-22"},
                {"complaint_id": "IMP-2", "message": "", "platform": "SMS", "reported_date": "2026-12-22"},
            ],
        },
    ).json()
    assert resp["accepted"] == 1 and resp["errors"] == 1
    assert resp["imported_ids"] == ["IMP-1"]
    # importing the same batch again is idempotent for already-known ids
    again = client.post(
        "/api/v1/complaints/import",
        json={"rows": [{"complaint_id": "IMP-1", "message": "Pay registration fee to newscam@ybl now", "platform": "SMS", "reported_date": "2026-12-22"}]},
    ).json()
    assert again["imported_ids"] == []


def test_audit_trail_records_actions(client):
    client.post("/api/v1/correlations/CS-004/CS-009/review", json={"decision": "approved", "actor": "analyst-7"})
    audit = client.get("/api/v1/audit").json()
    assert any(e["actor"] == "analyst-7" and e["action"] == "correlation.approved" for e in audit)
