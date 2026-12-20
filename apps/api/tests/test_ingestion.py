from app.services.ingestion import ingest_rows, language_profile, load_complaints_csv, text_hash

HEADER = {"complaint_id": "X", "message": "A sufficiently long complaint message here", "platform": "SMS", "reported_date": "2026-12-01"}


def row(**kw):
    return {**HEADER, **kw}


def test_valid_rows_accepted_and_hashed():
    rep = ingest_rows([row(complaint_id="C-1"), row(complaint_id="C-2", message="Another long enough complaint message")])
    assert rep.summary() == {"total_rows": 2, "accepted": 2, "duplicates": 0, "errors": 0}
    assert all(len(c.text_hash) == 64 for c in rep.accepted)


def test_errors_are_reported_per_row():
    rep = ingest_rows([
        row(complaint_id="C-1", message=""),
        row(complaint_id="C-2", reported_date="12/01/2026"),
        row(complaint_id="C-3", message="short"),
        row(complaint_id="C-4", platform=""),
    ])
    assert rep.accepted == []
    assert len(rep.errors) == 4
    assert [e.row for e in rep.errors] == [2, 3, 4, 5]
    assert "missing required" in rep.errors[0].error
    assert "YYYY-MM-DD" in rep.errors[1].error


def test_duplicate_text_is_reported_not_silently_dropped():
    rep = ingest_rows([
        row(complaint_id="C-1", message="Pay Rs 499 registration fee to jobsupport@oksbi now"),
        row(complaint_id="C-2", message="  pay rs 499   registration fee to jobsupport@oksbi now "),
    ])
    assert len(rep.accepted) == 1 and len(rep.duplicates) == 1
    assert rep.duplicates[0].complaint_id == "C-2"


def test_duplicate_complaint_id_is_error():
    rep = ingest_rows([row(complaint_id="C-1"), row(complaint_id="C-1", message="A different long complaint message")])
    assert len(rep.errors) == 1 and "duplicate complaint_id" in rep.errors[0].error


def test_text_hash_ignores_case_and_whitespace():
    assert text_hash("Pay  Now") == text_hash("pay now")


def test_language_profile():
    assert language_profile("Pay now") == "latin"
    assert language_profile("உடனே update செய்யவும்") == "mixed"
    assert language_profile("உடனே செலுத்துங்கள்") == "tamil"


def test_missing_columns_raise(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("complaint_id,message\n1,hello\n", encoding="utf-8")
    try:
        load_complaints_csv(p)
    except ValueError as exc:
        assert "missing required column" in str(exc)
    else:
        raise AssertionError("expected ValueError")
