from app.core.campaign import attach_observation as attach_to_campaign
from app.core.campaign import build_campaigns, campaign_id, match_successor
from app.core.correlation import EXACT, UNVERIFIED, WEAK, Correlation, FeatureSet
from app.core.extract import Indicator, extract_indicators
from app.services.inspection import observe_html

JOB_PAGE = """<html><body><header><h1>Work From Home</h1></header><main>
<p>Pay registration fee to jobsupport@oksbi. Call +91 98765 43210.</p></main><footer>(c)</footer></body></html>"""
SUCCESSOR_PAGE = JOB_PAGE.replace("Work From Home", "Earn From Home")
OTHER_PAGE = "<html><body><form action='/login'><input name='u'/></form></body></html>"


def feature(ref, raw):
    return FeatureSet.from_indicators(ref, extract_indicators(raw))


def approved(a, b, relation=EXACT, score=0.4):
    return Correlation(a=a, b=b, relation=relation, score=score, signals=[], status="approved")


def test_campaign_requires_approved_links():
    feats = [feature("A", "pay x@ybl"), feature("B", "pay x@ybl"), feature("C", "pay y@ybl")]
    proposed = Correlation(a="A", b="B", relation=EXACT, score=0.4, signals=[], status="proposed")
    assert build_campaigns(feats, [proposed]) == []
    campaigns = build_campaigns(feats, [approved("A", "B")])
    assert len(campaigns) == 1 and campaigns[0].members == ["A", "B"]
    assert campaigns[0].id == campaign_id(["A", "B"]) == campaign_id(["B", "A"])


def test_weak_and_unverified_relations_need_attention():
    feats = [feature("A", "hello world"), feature("B", "hello there")]
    # unverified is never used for grouping, even when marked approved
    unv = Correlation(a="A", b="B", relation=UNVERIFIED, score=0.0, signals=[], status="approved")
    assert build_campaigns(feats, [unv]) == []
    weak = Correlation(a="A", b="B", relation=WEAK, score=0.25, signals=[], status="approved")
    assert len(build_campaigns(feats, [weak])) == 1


def test_unapproved_record_not_grouped():
    feats = [feature("A", "pay x@ybl"), feature("B", "pay x@ybl"), feature("C", "pay x@ybl")]
    campaigns = build_campaigns(feats, [approved("A", "B")])
    assert campaigns[0].members == ["A", "B"]


def test_observe_html_and_attach_then_successor_alert():
    feats = [feature("A", "pay jobsupport@oksbi"), feature("B", "pay jobsupport@oksbi")]
    camp = build_campaigns(feats, [approved("A", "B")])[0]
    assert camp.template_hashes == []

    original = observe_html("S-A", "http://original-jobs.example", JOB_PAGE)
    signals = attach_to_campaign(camp, original.to_feature())
    assert signals, "observed site shares a specific identifier with the campaign"
    assert "original-jobs.example" in camp.indicators["domain"]
    assert original.template_hash in camp.template_hashes

    # the original site itself is not a successor
    assert not match_successor(camp, original.to_feature()).is_alert

    successor = observe_html("S-B", "http://new-jobs.example", SUCCESSOR_PAGE)
    match = match_successor(camp, successor.to_feature())
    assert match.is_alert and match.new_domains == ["new-jobs.example"]
    assert match.confidence == "high"
    kinds = {m["pattern_type"] for m in match.matched}
    assert {"upi", "phone", "template_hash", "simhash"} <= kinds
    assert "not common ownership" in match.rationale or "not common ownership" in match.rationale.lower()

    unrelated = observe_html("S-C", "http://unrelated.example", OTHER_PAGE)
    m2 = match_successor(camp, unrelated.to_feature())
    assert not m2.matched and not m2.is_alert


def test_attach_requires_shared_specific_identifier():
    feats = [feature("A", "pay x@ybl"), feature("B", "pay x@ybl")]
    camp = build_campaigns(feats, [approved("A", "B")])[0]
    page = observe_html("S", "http://lookalike.example", "<html><body><p>Different offer, call 9000000000</p></body></html>")
    assert attach_to_campaign(camp, page.to_feature()) == []
    assert "lookalike.example" not in camp.indicators.get("domain", [])


def test_template_match_upgrades_exact_to_strong_in_engine():
    # integration of fingerprint + correlation: template equality is an independent signal
    from app.core.correlation import STRONG, correlate_pair

    a = observe_html("S-A", "http://a.example", JOB_PAGE).to_feature()
    b = observe_html("S-B", "http://b.example", SUCCESSOR_PAGE).to_feature()
    c = correlate_pair(a, b)
    assert c.relation == STRONG
    assert any(s["type"] == "template_match" for s in c.signals)


def test_manual_indicator_helper():
    ind = Indicator("domain", "x.example", "x.example", 0, 9, extractor="inspection")
    assert FeatureSet.from_indicators("R", [ind]).indicators == {"domain": {"x.example"}}
