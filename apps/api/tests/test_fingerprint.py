from app.core.fingerprint import (
    dom_hash,
    dom_skeleton,
    hamming64,
    simhash64,
    simhash_similarity,
    visible_text,
)

PAGE = """<!doctype html><html><head><title>Job</title>
<link rel="stylesheet" href="/static/app.abc123def.css"><script>var t={};</script></head>
<body><header><h1>Work From Home</h1></header><main><p>Pay Rs 499 registration fee now.</p></main></body></html>"""

# Same template, different copy, different asset hash, different nonce, extra comment
SAME_TEMPLATE = """<!doctype html><html><head><title>Fast Cash</title>
<link rel="stylesheet" href="/static/app.ffee0011.css"><script nonce="xyz987">var x=2;</script></head>
<body><!-- build 42 --><header><h1>Fast Cash Jobs</h1></header><main><p>Transfer Rs 999 today to activate.</p></main></body></html>"""

DIFFERENT_TEMPLATE = """<!doctype html><html><body><section><article><form action="/login"><input name="user"></form></article></section></body></html>"""


def test_dom_hash_ignores_text_scripts_and_asset_versions():
    assert dom_hash(PAGE) == dom_hash(SAME_TEMPLATE)


def test_dom_hash_detects_different_structure():
    assert dom_hash(PAGE) != dom_hash(DIFFERENT_TEMPLATE)


def test_skeleton_does_not_contain_visible_text():
    skel = dom_skeleton(PAGE)
    assert "registration" not in skel and "Work From Home" not in skel
    assert "<main>" in skel and "</main>" in skel


def test_simhash_identical_and_near_duplicate():
    a = simhash64(PAGE)
    assert simhash_similarity(a, simhash64(PAGE)) == 1.0
    near = PAGE.replace("Rs 499", "Rs 999").replace("now", "today")
    assert simhash_similarity(a, simhash64(near)) >= 0.80
    unrelated = simhash64("Weather forecast for the coastal district tomorrow with light rain expected")
    assert simhash_similarity(a, unrelated) < 0.70


def test_hamming_distance():
    assert hamming64(0b1011, 0b1001) == 1


def test_visible_text_strips_markup():
    assert visible_text(PAGE) == "Job Work From Home Pay Rs 499 registration fee now."
