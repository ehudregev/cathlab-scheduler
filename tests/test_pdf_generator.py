"""
Tests for the availability PDF generation logic.
Run with: pytest tests/
"""
from datetime import date
from unittest.mock import MagicMock

from app.pdf_generator import (
    _avail_tokens,
    generate_availability_pdf,
)


def make_doctor(id, name):
    doc = MagicMock()
    doc.id = id
    doc.name = name
    return doc


def make_request(doctor_id, unavailable_oncall=None, unavailable_session=None,
                  preferred_oncall=None, preferred_session=None):
    req = MagicMock()
    req.doctor_id = doctor_id
    req.unavailable_oncall = set(unavailable_oncall or [])
    req.unavailable_session = set(unavailable_session or [])
    req.preferred_oncall = set(preferred_oncall or [])
    req.preferred_session = set(preferred_session or [])
    return req


# ── _avail_tokens ─────────────────────────────────────────────────────────

def test_avail_tokens_includes_doctor_with_no_request():
    """A doctor with no submitted request is treated as available, not preferred."""
    docs = [make_doctor(1, "דוד כהן")]
    tokens = _avail_tokens("2026-10-05", docs, {}, "oncall")
    assert tokens == [("דוד", False)]


def test_avail_tokens_excludes_unavailable_doctor():
    docs = [make_doctor(1, "דוד כהן")]
    reqs = {1: make_request(1, unavailable_oncall=["2026-10-05"])}
    tokens = _avail_tokens("2026-10-05", docs, reqs, "oncall")
    assert tokens == []


def test_avail_tokens_marks_preferred_oncall():
    docs = [make_doctor(1, "דוד כהן")]
    reqs = {1: make_request(1, preferred_oncall=["2026-10-05"])}
    tokens = _avail_tokens("2026-10-05", docs, reqs, "oncall")
    assert tokens == [("דוד", True)]


def test_avail_tokens_marks_preferred_session_independently_of_oncall():
    """want_oncall_no_session-style combos: preferred for one kind, unavailable/neutral for the other."""
    docs = [make_doctor(1, "דוד כהן")]
    # Model already folds want_oncall_no_session into preferred_oncall + unavailable_session
    reqs = {1: make_request(
        1,
        unavailable_session=["2026-10-05"],
        preferred_oncall=["2026-10-05"],
    )}
    oncall_tokens = _avail_tokens("2026-10-05", docs, reqs, "oncall")
    session_tokens = _avail_tokens("2026-10-05", docs, reqs, "session")
    assert oncall_tokens == [("דוד", True)]
    assert session_tokens == []  # excluded — unavailable that day


def test_avail_tokens_preserves_doctor_order():
    docs = [make_doctor(1, "אבי לוי"), make_doctor(2, "בני שגב")]
    tokens = _avail_tokens("2026-10-05", docs, {}, "oncall")
    assert [t[0] for t in tokens] == ["אבי", "בני"]


def test_avail_tokens_unaffected_by_other_dates():
    docs = [make_doctor(1, "דוד כהן")]
    reqs = {1: make_request(1, unavailable_oncall=["2026-10-06"], preferred_oncall=["2026-10-07"])}
    tokens = _avail_tokens("2026-10-05", docs, reqs, "oncall")
    assert tokens == [("דוד", False)]


# ── generate_availability_pdf (smoke tests) ─────────────────────────────────

def test_generate_availability_pdf_returns_pdf_bytes():
    days = [date(2026, 10, d) for d in range(1, 8)]  # one week
    oncall_docs = [make_doctor(1, "דוד כהן"), make_doctor(2, "רונית לוי")]
    session_docs = [make_doctor(2, "רונית לוי"), make_doctor(3, "משה בר")]
    reqs = {
        1: make_request(1, preferred_oncall=["2026-10-01"]),
        2: make_request(2, unavailable_session=["2026-10-02"], preferred_oncall=["2026-10-03"]),
    }

    pdf_bytes = generate_availability_pdf(
        2026, 10, "אוקטובר", days, holiday_set=set(),
        oncall_doctors=oncall_docs, session_doctors=session_docs, req_by_doctor=reqs,
    )

    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 1000


def test_generate_availability_pdf_handles_no_requests():
    """Doctors with no submitted request at all should not crash generation."""
    days = [date(2026, 10, 1)]
    oncall_docs = [make_doctor(1, "דוד כהן")]
    session_docs = [make_doctor(1, "דוד כהן")]

    pdf_bytes = generate_availability_pdf(
        2026, 10, "אוקטובר", days, holiday_set=set(),
        oncall_doctors=oncall_docs, session_doctors=session_docs, req_by_doctor={},
    )

    assert pdf_bytes.startswith(b"%PDF")


def test_generate_availability_pdf_handles_empty_doctor_lists():
    days = [date(2026, 10, d) for d in range(1, 4)]
    pdf_bytes = generate_availability_pdf(
        2026, 10, "אוקטובר", days, holiday_set=set(),
        oncall_doctors=[], session_doctors=[], req_by_doctor={},
    )
    assert pdf_bytes.startswith(b"%PDF")
