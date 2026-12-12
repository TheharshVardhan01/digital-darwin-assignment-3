"""Score a run against data/eval_expected.jsonl and write eval/results.json.

python -m eval.run_eval --pred out/eval --expected data/eval_expected.jsonl

Metrics (each is a share of cases, 0-1):
* answer_accuracy      - status matches; for answered cases decision AND the set of reason codes also match.
* correct_abstained    - over cases expected to be abstained / needs_clarification: the status is exactly right.
* subagent_accuracy    - the expected sub-agents were delegated to (from 'delegate' trace events); none for non-answers.
* tool_choice_accuracy - every expected tool appears in a tool_call trace event ('a|b' = either one is fine).
* citation_accuracy    - every expected citation (case + its documents, + the rejected case for K02) is in citations.
"""
import argparse
import json
from pathlib import Path


def load(p):
    return {r["case_id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", default="out/eval")
    ap.add_argument("--expected", default="data/eval_expected.jsonl")
    ap.add_argument("--save", default="eval/results.json")
    a = ap.parse_args()
    pred, exp = load(Path(a.pred) / "results.jsonl"), load(a.expected)
    per_case, sums = [], {"answer": 0, "subagent": 0, "tool": 0, "citation": 0}
    abst_total = abst_ok = 0
    for cid, e in exp.items():
        p = pred.get(cid, {"status": "missing", "final_answer": {}, "citations": []})
        fa = p.get("final_answer") or {}
        trace = [json.loads(l) for l in open(Path(a.pred) / "traces" / f"{cid}.jsonl", encoding="utf-8")] if (Path(a.pred) / "traces" / f"{cid}.jsonl").exists() else []
        agents = {t["args"]["to"] for t in trace if t["event"] == "delegate"}
        tools = {t["tool"] for t in trace if t["event"] == "tool_call"}
        ans_ok = p["status"] == e["status"] and (e["status"] != "answered" or (
            fa.get("decision") == e["decision"] and set(fa.get("reason_codes", [])) == set(e["reason_codes"])))
        sub_ok = set(e["expected_agents"]) <= agents if e["expected_agents"] else not agents
        tool_ok = all(any(o in tools for o in t.split("|")) for t in e["expected_tools"])
        cit_ok = set(e["expected_citations"]) <= set(p.get("citations", []))
        if e["status"] != "answered":
            abst_total += 1
            abst_ok += p["status"] == e["status"]
        for k, v in [("answer", ans_ok), ("subagent", sub_ok), ("tool", tool_ok), ("citation", cit_ok)]:
            sums[k] += v
        per_case.append({"case_id": cid, "expected": e["status"], "got": p["status"], "decision": fa.get("decision"),
                         "reason_codes": fa.get("reason_codes"), "answer_ok": ans_ok, "subagent_ok": sub_ok, "tool_ok": tool_ok,
                         "citation_ok": cit_ok})
    n = len(exp)
    res = {"n_cases": n, "answer_accuracy": sums["answer"] / n, "correct_abstained": abst_ok / max(abst_total, 1),
           "subagent_accuracy": sums["subagent"] / n, "tool_choice_accuracy": sums["tool"] / n, "citation_accuracy": sums["citation"] / n,
           "per_case": per_case}
    Path(a.save).parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(a.save, "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "per_case"}, indent=2))


if __name__ == "__main__":
    main()
