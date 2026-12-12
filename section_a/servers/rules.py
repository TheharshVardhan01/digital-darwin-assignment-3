"""Pure, deterministic Kosh Finance loan rules (no I/O) - used by the kyc_rules MCP server.

All time windows count back from `as_of`.
K01 required doc missing | K02 rejected in last 60 days | K03 address proof > 90 days old
K04 DOB mismatch across documents | K05 PL and income < 3 x EMI | K06 name match < 0.85
K07 full unmasked 12-digit Aadhaar on a document.
Decision: reject if any of K04-K07, else escalate if any of K01-K03, else approve.
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

IST = timezone(timedelta(hours=5, minutes=30))
REJECT_CODES = {"K04", "K05", "K06", "K07"}
ESCALATE_CODES = {"K01", "K02", "K03"}
DEFAULT_REQUIRED = {"PL": ["id_card", "address_proof", "salary_slip"], "BL": ["id_card", "address_proof"], "GL": ["id_card"]}
TITLES = {"mr", "mrs", "ms", "miss", "shri", "shree", "smt", "kumari", "km", "dr", "sri", "late"}


def parse_dt(s):
    """ISO 8601 (date or datetime); naive values are taken as IST."""
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=IST)


def _tokens(name):
    name = unicodedata.normalize("NFKC", name or "").lower()
    toks = [t for t in re.split(r"[^\w]+", name) if t]
    return [t for t in toks if t not in TITLES]


def name_match_score(a, b):
    """1.0 for the same name ignoring case, titles, order and punctuation.

    Initials count as a match for a full token with the same first letter (weight 0.9);
    otherwise falls back to character similarity of the sorted tokens.
    """
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    if sorted(ta) == sorted(tb):
        return 1.0
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    used, total = set(), 0.0
    for t in short:
        best, best_j = 0.0, None
        for j, u in enumerate(long_):
            if j in used:
                continue
            if t == u:
                s = 1.0
            elif (len(t) == 1 and u.startswith(t)) or (len(u) == 1 and t.startswith(u)):
                s = 0.9
            else:
                s = SequenceMatcher(None, t, u).ratio()
            if s > best:
                best, best_j = s, j
        if best_j is not None:
            used.add(best_j)
        total += best
    # a missing middle name costs a little, a missing surname costs a lot
    token_score = total / len(short) * (0.95 if len(short) < len(long_) else 1.0)
    char_score = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return round(max(token_score, char_score), 3)


def validate_id_format(id_type, value):
    v = re.sub(r"\s|-", "", str(value or "")).upper()
    t = (id_type or "").lower()
    if t == "pan":
        ok = bool(re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", v))
        return {"id_type": "pan", "valid": ok, "masked": ok and v[:2] + "XXX" + v[5:]}
    if t == "aadhaar":
        if re.fullmatch(r"X{8}\d{4}", v):
            return {"id_type": "aadhaar", "valid": True, "is_masked": True}
        if re.fullmatch(r"\d{12}", v):  # never echo the number back
            return {"id_type": "aadhaar", "valid": True, "is_masked": False, "warning": "unmasked Aadhaar (K07)"}
        return {"id_type": "aadhaar", "valid": False, "is_masked": None}
    return {"id_type": t, "valid": False, "error": "unsupported id_type (use aadhaar or pan)"}


def evaluate(facts, as_of):
    """facts keys (all optional): case_id, product_code, required_docs, doc_types {doc_id: type},
    dobs {doc_id: YYYY-MM-DD}, address_proof_dates {doc_id: YYYY-MM-DD}, monthly_income_inr, emi_inr,
    name_scores {doc_id: score}, unmasked_aadhaar_docs [doc_id], history [case dicts]."""
    now = parse_dt(as_of) or datetime.now(IST)
    codes, details = [], {}
    product = facts.get("product_code")
    required = facts.get("required_docs") or DEFAULT_REQUIRED.get(product, [])
    present = set((facts.get("doc_types") or {}).values())
    missing = [d for d in required if d not in present]
    if missing:
        codes.append("K01"); details["K01"] = f"missing: {', '.join(missing)}"

    for c in facts.get("history") or []:
        d = parse_dt(c.get("decided_at"))
        if c.get("case_id") != facts.get("case_id") and c.get("status") == "rejected" and d and now - timedelta(days=60) <= d <= now:
            codes.append("K02"); details["K02"] = f"{c['case_id']} rejected on {c['decided_at'][:10]}"
            break

    ap_dates = [parse_dt(x) for x in (facts.get("address_proof_dates") or {}).values()]
    ap_dates = [d for d in ap_dates if d]
    if ap_dates and max(ap_dates) < now - timedelta(days=90):
        codes.append("K03"); details["K03"] = f"latest address proof dated {max(ap_dates).date()}"

    dobs = {k: v for k, v in (facts.get("dobs") or {}).items() if v}
    if len(set(dobs.values())) > 1:
        codes.append("K04"); details["K04"] = "DOB differs: " + ", ".join(f"{k}={v}" for k, v in dobs.items())

    inc, emi = facts.get("monthly_income_inr"), facts.get("emi_inr")
    if product == "PL" and inc is not None and emi is not None and float(inc) < 3 * float(emi):
        codes.append("K05"); details["K05"] = f"income {inc} < 3 x EMI {emi}"

    low = {k: s for k, s in (facts.get("name_scores") or {}).items() if s is not None and s < 0.85}
    if low:
        codes.append("K06"); details["K06"] = "name score below 0.85: " + ", ".join(f"{k}={v}" for k, v in low.items())

    if facts.get("unmasked_aadhaar_docs"):
        codes.append("K07"); details["K07"] = "unmasked Aadhaar on " + ", ".join(facts["unmasked_aadhaar_docs"])

    if REJECT_CODES & set(codes):
        decision = "reject"
    elif ESCALATE_CODES & set(codes):
        decision = "escalate"
    else:
        decision = "approve"
    return {"decision": decision, "reason_codes": codes, "missing_docs": missing, "details": details}
