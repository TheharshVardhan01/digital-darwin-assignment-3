"""Shared prompt, JSON parsing and metrics for Section B (used by train, eval and predict)."""
import json
import re

FIELDS = ["role_category", "work_mode", "company", "location", "min_experience_years", "salary_lpa_max"]
ROLE_CATS = ["software_engineering", "data_ai", "product", "design", "sales", "marketing", "operations", "finance_hr"]
WORK_MODES = ["onsite", "hybrid", "remote"]

SYSTEM = (
    "Extract fields from the Indian job post. Reply with only one JSON object with keys: "
    f"role_category (one of {', '.join(ROLE_CATS)}), work_mode (onsite, hybrid or remote), company, "
    "location (city), min_experience_years (number), salary_lpa_max (number, in LPA). "
    "Use null for any field not stated in the post."
)


def build_messages(post, answer=None):
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": post}]
    if answer is not None:
        msgs.append({"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)})
    return msgs


def parse_output(text):
    """Return (dict, valid_json). Takes the first {...} block; strips <think> blocks."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return empty(), False
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return empty(), False
    if not isinstance(obj, dict):
        return empty(), False
    return {k: obj.get(k) for k in FIELDS}, True


def empty():
    return {k: None for k in FIELDS}


def _norm(k, v):
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "null", "none")):
        return None
    if k in ("min_experience_years", "salary_lpa_max"):
        try:
            return round(float(v), 2)
        except (TypeError, ValueError):
            return str(v).strip().lower()
    return str(v).strip().lower()


def score(golds, preds, valid_flags):
    """Valid-JSON share, micro field F1 over non-null slots, and exact match of all 6 fields."""
    tp = fp = fn = exact = 0
    per_field = {k: 0 for k in FIELDS}
    for g, p in zip(golds, preds):
        all_ok = True
        for k in FIELDS:
            gv, pv = _norm(k, g.get(k)), _norm(k, p.get(k))
            if gv == pv:
                per_field[k] += 1
                if gv is not None:
                    tp += 1
            else:
                all_ok = False
                if pv is not None:
                    fp += 1
                if gv is not None:
                    fn += 1
        exact += all_ok
    n = max(len(golds), 1)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"n": len(golds), "valid_json": sum(valid_flags) / n, "field_f1": f1, "exact_match": exact / n,
            "field_accuracy": {k: v / n for k, v in per_field.items()}}
