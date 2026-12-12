"""Deterministic document parsing used first by the classifier and extractor agents.

Cheap, exact rules handle the common layouts (English and Hindi labels); only documents or
fields these rules cannot read are sent to the LLM.  Dates are read as day-first (Indian style).
"""
import re
from datetime import date

DOC_TYPES = ["id_card", "address_proof", "salary_slip", "other"]
KEYWORDS = {
    "id_card": [r"aadhaa?r card", r"आधार", r"permanent account number", r"income tax department", r"voter", r"election commission",
                r"passport", r"driving licen[cs]e", r"pan card", r"identity card"],
    "address_proof": [r"electricity bill", r"बिजली", r"utility bill", r"gas bill", r"water bill", r"bank (account )?statement",
                      r"खाता विवरण", r"rent agreement", r"consumer (name|no)", r"telephone bill", r"address proof"],
    "salary_slip": [r"salary slip", r"pay ?slip", r"वेतन", r"net pay", r"gross salary", r"employee name", r"take home"],
}
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def classify(text):
    """Return (doc_type, confident). Confident when exactly one type has the top keyword score."""
    t = text.lower()
    scores = {k: sum(bool(re.search(p, t)) for p in pats) for k, pats in KEYWORDS.items()}
    best = max(scores.values())
    if best == 0:
        return "other", False
    top = [k for k, v in scores.items() if v == best]
    return top[0], len(top) == 1


def parse_date(s):
    """'14/03/1991', '14-03-1991', '14.03.1991', '1991-03-14', '12-Aug-1985', '12 August 1985' -> 'YYYY-MM-DD'."""
    s = s.strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        m = re.search(r"(\d{1,2})[\s\-]([A-Za-z]{3,9})[\s\-,]+(\d{4})", s)
        if m and m[2][:3].lower() in MONTHS:
            return date(int(m[3]), MONTHS[m[2][:3].lower()], int(m[1])).isoformat()
    except ValueError:
        return None
    return None


def parse_amount(s):
    m = re.search(r"(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)", s, re.I)
    if not m:
        return None
    try:
        return int(float(m[1].replace(",", "")))
    except ValueError:
        return None


def _value(line):
    return line.split(":", 1)[1].strip() if ":" in line else ""


NAME_LABEL = re.compile(r"(^|\b)(name|employee name|consumer name|account holder|customer|applicant)\b|नाम|खाताधारक", re.I)
DOB_LABEL = re.compile(r"\bdob\b|d\.o\.b|date of birth|birth date|जन्म", re.I)
DOC_DATE_LABEL = re.compile(r"bill date|statement date|issue date|issued on|date of issue|valuation date|\bdate\b|दिनांक|तारीख", re.I)
INCOME_NET = re.compile(r"net pay|net salary|take home|शुद्ध वेतन|in-hand", re.I)
INCOME_GROSS = re.compile(r"gross salary|gross pay|total earnings|कुल वेतन", re.I)


def extract(text):
    """Return dict(name, dob, monthly_income_inr, doc_date, pan) - None where not found."""
    out = {"name": None, "dob": None, "monthly_income_inr": None, "doc_date": None, "pan": None}
    gross = None
    doc_dates = []
    for line in text.splitlines():
        if ":" not in line:
            continue
        label = line.split(":", 1)[0]
        val = _value(line)
        if not val:
            continue
        if DOB_LABEL.search(label):
            out["dob"] = out["dob"] or parse_date(val)
        elif NAME_LABEL.search(label) and not re.search(r"father|mother|husband|पिता|employer|नियोक्ता", label, re.I):
            out["name"] = out["name"] or re.sub(r"\s+", " ", val).title()
        elif INCOME_NET.search(label):
            out["monthly_income_inr"] = parse_amount(val)
        elif INCOME_GROSS.search(label):
            gross = parse_amount(val)
        elif DOC_DATE_LABEL.search(label):
            d = parse_date(val)
            if d:
                doc_dates.append(d)
    if out["monthly_income_inr"] is None:
        out["monthly_income_inr"] = gross  # decision: net (take-home) pay is income; gross only if net is absent
    if doc_dates:
        out["doc_date"] = max(doc_dates)
    m = re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", text)
    out["pan"] = m.group(0) if m else None
    return out
