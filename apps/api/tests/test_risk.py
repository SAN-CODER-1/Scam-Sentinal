from app.core.extract import extract_indicators
from app.core.risk import assess


def test_rule_file_loaded_and_versioned(rules):
    assert rules["version"] == "v1"
    assert "categories" in rules and "indicator_weights" in rules


def test_score_is_capped_and_explained(rules):
    text = (
        "Work from home guaranteed. Registration fee required. Pay immediately or account will be blocked. "
        "Visit http://a.example/x pay jobsupport@oksbi call +91 9876543210 telegram @somehandle"
    )
    r = assess(text, extract_indicators(text), rules)
    assert r.rule_score == 100
    assert r.review_priority == "high"
    assert r.evidence_confidence == "high"
    assert all({"rule", "points", "detail"} <= set(f) for f in r.fired_rules)
    assert r.rule_version == "v1"


def test_tamil_terms_fire(rules):
    text = "உங்கள் KYC காலாவதியாகிறது. உடனே update செய்யவும்"
    r = assess(text, extract_indicators(text), rules)
    names = {f["rule"] for f in r.fired_rules}
    assert "category:urgency_or_threat" in names
    assert r.rule_score == 20
    assert r.evidence_confidence == "low"
    assert r.review_priority == "low"


def test_whole_word_matching_avoids_substring_false_positive(rules):
    r = assess("The display was repainted yesterday", [], rules)
    assert r.rule_score == 0


def test_missing_intel_does_not_change_score(rules):
    text = "Verify immediately at http://secure-bank-check.example/login"
    inds = extract_indicators(text)
    a = assess(text, inds, rules)
    b = assess(text, inds, rules, intel_hits=0)
    assert a.rule_score == b.rule_score == 35
    assert a.evidence_confidence == "low"


def test_evidence_confidence_from_breadth(rules):
    weak = "Visit http://a.example"
    rich = "Visit http://a.example pay x@ybl call +91 9876543210 telegram @somehandle"
    assert assess(weak, extract_indicators(weak), rules).evidence_confidence == "low"
    assert assess(rich, extract_indicators(rich), rules).evidence_confidence == "high"
