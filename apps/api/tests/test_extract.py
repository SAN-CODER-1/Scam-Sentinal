from app.core.extract import (
    DOMAIN,
    EMAIL,
    HANDLE,
    PHONE,
    UPI,
    URL,
    extract_indicators,
    group_by_type,
    is_valid_upi,
    merge_proposals,
)
from app.core.normalize import normalize_phone, normalize_url


def values(text):
    return group_by_type(extract_indicators(text))


def test_url_phones_upi_handle_in_english_complaint():
    text = "Pay Rs 499 to jobsupport@oksbi. Call +91 98765 43210 or Telegram @jobhelpofficial. Visit http://secure-bank-check.example/login?ref=1 now"
    got = values(text)
    assert got[URL] == {"http://secure-bank-check.example/login?ref=1"}
    assert got[DOMAIN] == {"secure-bank-check.example"}
    assert got[UPI] == {"jobsupport@oksbi"}
    assert got[PHONE] == {"+919876543210"}
    assert got[HANDLE] == {"@jobhelpofficial"}
    assert EMAIL not in got


def test_spans_point_at_original_text():
    text = "Call +91 98765 43210 or pay to jobsupport@oksbi"
    for ind in extract_indicators(text):
        assert text[ind.start:ind.end] == ind.raw, ind
    phones = group_by_type(extract_indicators(text))[PHONE]
    assert phones == {"+919876543210"}


def test_tamil_and_tanglish_text():
    text = "வீட்டிலிருந்தே வேலை! registration fee செலுத்துங்கள். Contact +91 9876543210. Pay to jobsupport@oksbi"
    got = values(text)
    assert got[PHONE] == {"+919876543210"}
    assert got[UPI] == {"jobsupport@oksbi"}


def test_upi_is_not_confused_with_email():
    got = values("Mail support@gmail.com")
    assert got[EMAIL] == {"support@gmail.com"}
    assert UPI not in got
    assert is_valid_upi("name@ybl") and is_valid_upi("name@oksbi")
    assert not is_valid_upi("name@gmail.com")


def test_phone_normalisation_variants():
    assert normalize_phone("+91 98765 43210") == "+919876543210"
    assert normalize_phone("09876543210") == "+919876543210"
    assert normalize_phone("919876543210") == "+919876543210"
    assert normalize_phone("9876543210") == "+919876543210"


def test_url_normalisation():
    assert normalize_url("HTTP://WWW.Example.COM:80/login/") == "http://example.com/login"
    assert normalize_url("https://example.com/path#frag") == "https://example.com/path"


def test_bare_domain_without_scheme():
    got = values("Claim at claim-reward.example today")
    assert got[DOMAIN] == {"claim-reward.example"}


def test_duplicate_indicators_collapsed_to_first_span():
    inds = [i for i in extract_indicators("Pay jobsupport@oksbi or JOBSupport@oksbi") if i.type == UPI]
    assert len(inds) == 1
    assert inds[0].value == "jobsupport@oksbi"


def test_merge_proposals_validates_and_adds_only_valid():
    # `.cfd` is outside the regex TLD list used for bare domains, so a DOMAIN
    # proposal adds something regex missed; everything else must be rejected.
    text = "Send to u.p.i.support@oksbi or visit secure-login.cfd today"
    existing = extract_indicators(text)
    proposals = [
        {"type": "domain", "text": "secure-login.cfd", "score": 0.9, "extractor": "gliner"},
        {"type": PHONE, "text": "not-a-phone", "score": 0.8},
        {"type": URL, "text": "missing in text", "score": 0.8},
        {"type": UPI, "text": "today", "score": 0.7},
        {"type": "person", "text": "Send", "score": 0.9},
        {"type": UPI, "text": "u.p.i.support@oksbi", "score": 0.95},  # already extracted by regex
    ]
    merged = merge_proposals(text, proposals, existing=existing)
    added = [i for i in merged if i.extractor == "gliner"]
    assert len(added) == 1
    assert (added[0].type, added[0].value) == ("domain", "secure-login.cfd")
    assert merged is not None
