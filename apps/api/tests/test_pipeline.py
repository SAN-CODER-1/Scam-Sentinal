import json

from app.core.campaign import match_successor
from app.services import pipeline
from app.services.ingestion import load_complaints_csv
from app.services.inspection import observe_html


def run(repo_root, rules):
    report = load_complaints_csv(repo_root / "data" / "synthetic" / "complaints.csv")
    analysis = pipeline.analyse(report.accepted, rules=rules)
    reviewed = pipeline.review(analysis.correlations, approve_relations=("exact", "strong"), reviewer="test-analyst")
    campaigns = pipeline.form_campaigns(analysis, reviewed)
    return report, analysis, reviewed, campaigns


def test_synthetic_batch_ingests_cleanly(repo_root, rules):
    report, *_ = run(repo_root, rules)
    assert report.errors == [] and report.duplicates == []
    assert len(report.accepted) == 12


def test_campaigns_match_expected_links(repo_root, rules):
    expected = json.loads((repo_root / "data" / "synthetic" / "expected_links.json").read_text(encoding="utf-8"))
    _, _, _, campaigns = run(repo_root, rules)
    got = {frozenset(c.members) for c in campaigns}
    want = {frozenset(c["members"]) for c in expected["expected_campaigns"]}
    assert got == want


def test_no_link_between_unrelated_complaints(repo_root, rules):
    expected = json.loads((repo_root / "data" / "synthetic" / "expected_links.json").read_text(encoding="utf-8"))
    _, analysis, _, _ = run(repo_root, rules)
    linked = {(c.a, c.b) for c in analysis.correlations}
    for a, b in expected["expected_no_links"]:
        assert (a, b) not in linked and (b, a) not in linked


def test_expected_correlations_present(repo_root, rules):
    expected = json.loads((repo_root / "data" / "synthetic" / "expected_links.json").read_text(encoding="utf-8"))
    _, analysis, _, _ = run(repo_root, rules)
    got = {(c.a, c.b): c.relation for c in analysis.correlations}
    for exp in expected["expected_relations"]:
        key = (exp["a"], exp["b"]) if (exp["a"], exp["b"]) in got else (exp["b"], exp["a"])
        assert key in got, exp
        assert got[key] == exp["relation"], (exp, got[key])


def test_risk_scores_are_bounded_and_labelled(repo_root, rules):
    _, analysis, _, _ = run(repo_root, rules)
    for item in analysis.items:
        r = item.risk
        assert 0 <= r.rule_score <= 100
        assert r.evidence_confidence in {"low", "medium", "high"}
        assert r.review_priority in {"low", "medium", "high"}
        assert "not a probability" in r.disclaimer


def test_successor_site_raises_alert_for_job_campaign(repo_root, rules):
    _, _, _, campaigns = run(repo_root, rules)
    job = next(c for c in campaigns if "CS-001" in c.members)
    original_html = (repo_root / "data/fixtures/sites/fast-cash-jobs/index.html").read_text(encoding="utf-8")
    successor_html = (repo_root / "data/fixtures/sites/wallet-safe-v2/index.html").read_text(encoding="utf-8")
    original = observe_html("SITE-1", "http://fast-cash-jobs.example", original_html)
    pipeline.attach_observation([job], original.to_feature())

    successor = observe_html("SITE-2", "http://wallet-safe-jobs.example", successor_html)
    alerts = pipeline.detect_successors(campaigns, successor.to_feature())
    alerting = [(c.id, m) for c, m in alerts if m.is_alert]
    assert len(alerting) == 1
    cid, match = alerting[0]
    assert cid == job.id and match.confidence == "high"
    # other campaigns must not alert on this site
    for c in campaigns:
        if c.id == job.id:
            continue
        assert not match_successor(c, successor.to_feature()).matched
