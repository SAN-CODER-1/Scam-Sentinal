from app.core.correlation import (
    EXACT,
    STRONG,
    UNVERIFIED,
    WEAK,
    FeatureSet,
    correlate_all,
    correlate_pair,
    reused_identifiers,
)


def fs(ref, **inds):
    return FeatureSet(ref=ref, indicators={k: set(v) if isinstance(v, (list, tuple, set)) else {v} for k, v in inds.items()})


def test_shared_upi_is_exact():
    c = correlate_pair(fs("A", upi="x@ybl"), fs("B", upi="x@ybl"))
    assert c.relation == EXACT and c.score == 0.4


def test_shared_upi_plus_template_is_strong():
    a = fs("A", upi="x@ybl"); a.template_hash = "t1"
    b = fs("B", upi="x@ybl"); b.template_hash = "t1"
    c = correlate_pair(a, b)
    assert c.relation == STRONG
    assert c.score == 0.65
    assert any(s["type"] == "template_match" for s in c.signals)


def test_template_only_is_weak():
    a = fs("A"); a.template_hash = "t1"
    b = fs("B"); b.template_hash = "t1"
    c = correlate_pair(a, b)
    assert c.relation == WEAK and c.score == 0.25


def test_semantic_only_weak_and_below_threshold_ignored():
    a, b = fs("A"), fs("B")
    assert correlate_pair(a, b, semantic_similarity=0.50) is None
    c = correlate_pair(a, b, semantic_similarity=0.82)
    assert c.relation == WEAK


def test_shared_infrastructure_alone_is_unverified_and_not_a_link():
    c = correlate_pair(fs("A", ip="203.0.113.10", asn="AS64500"), fs("B", ip="203.0.113.10", asn="AS64500"))
    assert c.relation == UNVERIFIED and c.score == 0.0


def test_unrelated_records_produce_nothing():
    assert correlate_pair(fs("A", upi="a@ybl"), fs("B", phone="+919800000000")) is None


def test_unverified_infra_does_not_upgrade_exact_link():
    c = correlate_pair(fs("A", upi="x@ybl"), fs("B", upi="x@ybl", ip="203.0.113.10"))
    # B has no ip shared with A's empty set; result is exact and contains no infra signal
    assert c.relation == EXACT


def test_correlate_all_sorted_by_strength():
    feats = [
        fs("A", upi="x@ybl", url="http://a.example/"),
        fs("B", upi="x@ybl", url="http://b.example/"),
        fs("C", url="http://c.example/"),
        fs("D", url="http://d.example/"),
    ]
    feats[2].template_hash = feats[3].template_hash = "t"
    result = correlate_all(feats)
    assert [c.relation for c in result] == [EXACT, WEAK]
    assert {(c.a, c.b) for c in result} == {("A", "B"), ("C", "D")}


def test_reused_identifiers():
    feats = [fs("A", upi="x@ybl"), fs("B", upi="x@ybl"), fs("C", upi="z@ybl")]
    reused = reused_identifiers(feats)
    assert reused == {"upi": {"x@ybl": ["A", "B"]}}
