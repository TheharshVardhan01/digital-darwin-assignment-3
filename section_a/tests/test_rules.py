"""Unit tests for the deterministic parts: rules K01-K07, name matching, masking, parsing."""
from app.textparse import classify, extract, parse_date
from servers.common import find_and_mask_aadhaar
from servers.rules import evaluate, name_match_score

AS_OF = "2026-12-01T10:00:00+05:30"
BASE = {"case_id": "C1", "product_code": "PL", "required_docs": ["id_card", "address_proof", "salary_slip"],
        "doc_types": {"d1": "id_card", "d2": "address_proof", "d3": "salary_slip"}, "dobs": {"d1": "1990-01-01"},
        "address_proof_dates": {"d2": "2026-11-01"}, "monthly_income_inr": 60000, "emi_inr": 10000,
        "name_scores": {"d1": 1.0}, "unmasked_aadhaar_docs": [], "history": []}


def ev(**kw):
    return evaluate(BASE | kw, AS_OF)


def test_approve():
    assert ev() ["decision"] == "approve" and ev()["reason_codes"] == []


def test_k01_missing_doc_escalates():
    r = ev(doc_types={"d1": "id_card", "d2": "address_proof"})
    assert r["reason_codes"] == ["K01"] and r["decision"] == "escalate" and r["missing_docs"] == ["salary_slip"]


def test_k02_window_is_60_days_from_as_of():
    inside = [{"case_id": "C0", "status": "rejected", "decided_at": "2026-10-03T10:00:00+05:30"}]  # 59 days
    outside = [{"case_id": "C0", "status": "rejected", "decided_at": "2026-10-01T09:00:00+05:30"}]  # 61 days
    assert ev(history=inside)["reason_codes"] == ["K02"]
    assert ev(history=outside)["reason_codes"] == []


def test_k03_old_address_proof():
    assert ev(address_proof_dates={"d2": "2026-08-01"})["reason_codes"] == ["K03"]


def test_k04_dob_mismatch_rejects():
    r = ev(dobs={"d1": "1990-01-01", "d3": "1990-02-01"})
    assert r["reason_codes"] == ["K04"] and r["decision"] == "reject"


def test_k05_only_for_personal_loan():
    assert ev(monthly_income_inr=29999)["reason_codes"] == ["K05"]
    assert ev(monthly_income_inr=30000)["reason_codes"] == []  # exactly 3x EMI is fine
    assert ev(product_code="BL", required_docs=["id_card"], monthly_income_inr=1000)["reason_codes"] == []


def test_k06_k07_and_all_codes_listed():
    r = ev(name_scores={"d1": 0.5}, unmasked_aadhaar_docs=["d1"], address_proof_dates={"d2": "2026-01-01"})
    assert r["reason_codes"] == ["K03", "K06", "K07"] and r["decision"] == "reject"


def test_name_match():
    assert name_match_score("Ravi Kumar", "RAVI KUMAR") == 1.0
    assert name_match_score("Vijay Kumar Reddy", "Shri Vijay K. Reddy") >= 0.85
    assert name_match_score("Rahul Singh", "Rohit Saxena") < 0.85


def test_aadhaar_masking():
    t, found = find_and_mask_aadhaar("Aadhaar No: 5678 1234 9012")
    assert found and "5678 1234" not in t and t.endswith("9012")
    t, found = find_and_mask_aadhaar("Consumer No: 170023456781")
    assert not found and "170023456781" not in t


def test_parsing_mixed_hindi():
    text = "वेतन पर्ची / Salary Slip\nकर्मचारी का नाम / Employee Name: Farhan Ali\nशुद्ध वेतन / Net Pay: Rs 45,000\n"
    assert classify(text) == ("salary_slip", True)
    e = extract(text)
    assert e["name"] == "Farhan Ali" and e["monthly_income_inr"] == 45000
    assert parse_date("12-Aug-1985") == parse_date("12/08/1985") == "1985-08-12"
