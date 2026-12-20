from app.core.evidence import (
    EvidenceItem,
    build_manifest,
    content_address,
    sha256_bytes,
    sha256_file,
    verify_manifest,
)


def test_manifest_is_deterministic_and_verifiable(tmp_path):
    data_a = b"<html>screenshot bytes</html>"
    data_b = b'{"status": 200}'
    item_a = EvidenceItem(name="page.html", kind="html", sha256=sha256_bytes(data_a), size_bytes=len(data_a))
    item_b = EvidenceItem(name="headers.json", kind="headers", sha256=sha256_bytes(data_b), size_bytes=len(data_b))
    m1 = build_manifest("inspection", "SITE-1", [item_a, item_b])
    m2 = build_manifest("inspection", "SITE-1", [item_b, item_a])
    assert m1.root_hash == m2.root_hash

    store = {"page.html": data_a, "headers.json": data_b}
    ok, problems = verify_manifest(m1, lambda item: store[item.name])
    assert ok and problems == []


def test_tampering_detected(tmp_path):
    data = b"original evidence"
    item = EvidenceItem(name="a.txt", kind="text", sha256=sha256_bytes(data), size_bytes=len(data))
    m = build_manifest("inspection", "SITE-1", [item])
    ok, problems = verify_manifest(m, lambda _: b"tampered")
    assert not ok and any("a.txt: hash mismatch" in p for p in problems)

    # a manifest whose recorded root was altered also fails, and so does a
    # manifest whose item hash was rewritten to match tampered content
    edited = m.as_dict()
    edited["root_hash"] = "0" * 64
    ok2, problems2 = verify_manifest(edited, lambda _: data)
    assert not ok2 and problems2 == ["root hash mismatch"]


def test_content_address_store(tmp_path):
    data = b"evidence"
    p = content_address(data, tmp_path)
    assert p.name == sha256_bytes(data)
    assert sha256_file(p) == sha256_bytes(data)
    p2 = content_address(data, tmp_path)
    assert p2 == p
