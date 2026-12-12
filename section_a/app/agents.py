"""Orchestrator + 3 sub-agents.

Flow per case:  orchestrator.plan -> classifier_agent -> extractor_agent -> verifier_agent -> orchestrator.final
* Agents talk with JSON messages {from, to, goal, inputs} and write into one shared `notes` dict per case.
* Tool choice: each sub-agent gets the tool list *discovered from its MCP servers* and the LLM picks
  which tools to call (OpenAI function calling).  Whatever the LLM did not fetch is filled by a
  schema-driven fallback: call any tool of the agent's servers whose required arguments can be filled
  from the notes.  No case-specific tool wiring exists anywhere.
* The decision itself comes from the deterministic kyc_rules.evaluate_rules tool, so it is reproducible.
"""
import json
import re
from datetime import datetime

from app.infra import ToolFailed, safe
from app.textparse import DOC_TYPES, classify, extract
from servers.rules import IST

UNSUPPORTED = re.compile(r"cibil|credit score|interest rate|rate of interest|\broi\b|processing fee|tenure|foreclos|prepay|ब्याज", re.I)
CASE_RE = re.compile(r"\bC\d{3,}\b")
APP_RE = re.compile(r"\bA\d{3,}\b")


class Abstain(Exception):
    pass


def new_notes(req_id, as_of):
    return {"request_id": req_id, "as_of": as_of, "case_id": None, "applicant_id": None, "product_code": None, "emi_inr": None,
            "doc_ids": [], "texts": {}, "unmasked_aadhaar_docs": [], "doc_types": {}, "per_doc": {}, "applicant": None,
            "history": [], "required_docs": None, "name_scores": {}, "id_checks": [], "called": set(), "citations": set(),
            "messages": [], "agents_called": []}


def ingest(notes, tool, args, data):
    """Store a tool result in the shared notes (keyed by tool name, not by case)."""
    notes["called"].add((tool, json.dumps(args, sort_keys=True)))
    if not isinstance(data, dict) or data.get("error"):
        return
    if tool == "case_docs":
        notes["doc_ids"] = data["doc_ids"]
        notes["case_exists"] = data.get("case_exists", True)
    elif tool == "doc_get_text":
        notes["texts"][data["doc_id"]] = data["text"]
        notes["citations"].add(data["doc_id"])
        if data.get("unmasked_aadhaar_found") and data["doc_id"] not in notes["unmasked_aadhaar_docs"]:
            notes["unmasked_aadhaar_docs"].append(data["doc_id"])
    elif tool in ("product_get", "required_docs"):
        notes["required_docs"] = data["required_docs"]
    elif tool == "case_get":
        notes.update(applicant_id=data["applicant_id"], product_code=data["product_code"], emi_inr=data["emi_inr"], case=data)
        notes["citations"].add(f"cases:{data['case_id']}")
    elif tool == "applicant_get":
        notes["applicant"] = data
        notes["citations"].add(f"applicants:{data['applicant_id']}")
    elif tool == "case_history":
        notes["history"] = data["cases"]
    elif tool == "name_match_score":
        for d, ex in notes["per_doc"].items():
            if ex.get("name") and ex["name"] == data["name_b"]:
                notes["name_scores"][d] = data["score"]
    elif tool == "validate_id_format":
        notes["id_checks"].append(data)


class SubAgent:
    name = ""
    servers = ()
    exclude = ()
    goal = ""

    def __init__(self, hub, llm, trace):
        self.hub, self.llm, self.trace = hub, llm, trace

    @property
    def toolset(self):
        return self.hub.tools_of(self.servers, self.exclude)

    async def call(self, notes, tool, args, chosen_by="fallback"):
        data = await self.hub.call(tool, args, self.trace, self.name, chosen_by=chosen_by)
        ingest(notes, tool, args, data)
        return data

    def facts_for_llm(self, notes):
        return {"case_id": notes["case_id"], "applicant_id": notes["applicant_id"], "product_code": notes["product_code"],
                "doc_ids": notes["doc_ids"], "fetched_docs": list(notes["texts"]),
                "names_on_documents": {d: e.get("name") for d, e in notes["per_doc"].items()},
                "applicant_name": (notes["applicant"] or {}).get("name")}

    async def llm_tool_rounds(self, notes, rounds=2):
        """Let the LLM choose and call tools (parallel tool calls allowed), up to `rounds` LLM calls."""
        msgs = [{"role": "system", "content": f"You are {self.name} in a loan KYC system. Goal: {self.goal} "
                                              "Call every tool you need (you may call several at once). Reply DONE when finished."},
                {"role": "user", "content": "Known facts: " + safe(self.facts_for_llm(notes))}]
        specs = self.hub.openai_specs(self.toolset)
        for _ in range(rounds):
            msg = await self.llm.chat(msgs, tools=specs)
            if msg is None or not getattr(msg, "tool_calls", None):
                return
            msgs.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls]})
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                    if tc.function.name not in self.toolset:
                        raise ToolFailed("tool not available to this agent")
                    res = await self.call(notes, tc.function.name, args, chosen_by="llm")
                    content = safe(res)[:1500]
                except (ToolFailed, json.JSONDecodeError, TypeError) as e:
                    content = json.dumps({"error": str(e)[:200]})
                msgs.append({"role": "tool", "tool_call_id": tc.id, "content": content})

    def resolve_args(self, notes, tool):
        """All argument sets for `tool` that the notes can fill, by parameter name (schema-driven)."""
        props = self.hub.schema(tool).get("properties", {})
        req = self.hub.schema(tool).get("required", list(props))
        app_name = (notes["applicant"] or {}).get("name")
        sources = {
            "case_id": [notes["case_id"]], "applicant_id": [notes["applicant_id"]], "product_code": [notes["product_code"]],
            "doc_id": [d for d in notes["doc_ids"] if d not in notes["texts"]],
        }
        if set(req) == {"name_a", "name_b"}:
            return [{"name_a": app_name, "name_b": e["name"]} for e in notes["per_doc"].values() if app_name and e.get("name")]
        if set(req) == {"id_type", "value"}:
            return [{"id_type": "pan", "value": e["pan"]} for e in notes["per_doc"].values() if e.get("pan")]
        if len(req) == 1 and req[0] in sources:
            return [{req[0]: v} for v in sources[req[0]] if v]
        return []

    async def fallback(self, notes, wanted):
        """Call each wanted tool (from this agent's discovered tool list) for every arg set not yet called."""
        for tool in wanted:
            if tool not in self.toolset:
                continue
            for args in self.resolve_args(notes, tool):
                if (tool, json.dumps(args, sort_keys=True)) not in notes["called"]:
                    try:
                        await self.call(notes, tool, args)
                    except ToolFailed:
                        notes["called"].add((tool, json.dumps(args, sort_keys=True)))


class ClassifierAgent(SubAgent):
    name = "classifier_agent"
    servers = ("doc_store",)
    goal = "list the documents of the case and read each document's text so their types can be identified."

    async def run(self, msg, notes):
        await self.llm_tool_rounds(notes, rounds=2)
        await self.fallback(notes, ["case_docs"])
        if notes.get("case_exists") is False:
            raise Abstain(f"case {notes['case_id']} not found in the database")
        await self.fallback(notes, ["doc_get_text"])
        unsure = []
        for d in notes["doc_ids"]:
            if d not in notes["texts"]:
                continue  # unreadable doc: treated as not provided
            t, confident = classify(notes["texts"][d])
            notes["doc_types"][d] = t
            if not confident:
                unsure.append(d)
        if unsure:
            ans = await self.llm.json(
                "Classify each loan document as one of id_card, address_proof, salary_slip, other. Reply JSON {doc_id: type}.",
                safe({d: notes["texts"][d][:800] for d in unsure}))
            for d, t in (ans or {}).items():
                if d in unsure and t in DOC_TYPES:
                    notes["doc_types"][d] = t
        return {"doc_types": notes["doc_types"]}


class ExtractorAgent(SubAgent):
    name = "extractor_agent"
    servers = ("doc_store",)
    goal = "read name, date of birth, income and document date from each document."

    async def run(self, msg, notes):
        need = {}
        for d, text in notes["texts"].items():
            ex = extract(text)
            notes["per_doc"][d] = ex
            t = notes["doc_types"].get(d)
            missing = [f for f, ok in [("name", True), ("dob", t == "id_card"), ("monthly_income_inr", t == "salary_slip"),
                                       ("doc_date", t == "address_proof")] if ok and ex.get(f) is None]
            if missing:
                need[d] = missing
        if need:  # LLM only for fields the parser could not read
            ans = await self.llm.json(
                "Extract the requested fields from each document. dob and doc_date as YYYY-MM-DD, monthly_income_inr as a number "
                "(net/take-home pay). Use null if the field is not in the text; never guess. Reply JSON {doc_id: {field: value}}.",
                safe({d: {"fields": f, "text": notes["texts"][d][:1000]} for d, f in need.items()}))
            for d, fields in (ans or {}).items():
                if d in need and isinstance(fields, dict):
                    for f in need[d]:
                        v = fields.get(f)
                        if v not in (None, "", "null"):
                            notes["per_doc"][d][f] = v
        return {"per_doc": notes["per_doc"]}


class VerifierAgent(SubAgent):
    name = "verifier_agent"
    servers = ("case_db", "kyc_rules", "doc_store")
    exclude = ("evaluate_rules", "case_docs", "doc_get_text")
    goal = ("collect what is needed to check the loan rules: the case (EMI, product), the applicant record, the applicant's past cases, "
            "the product's required documents, name match scores between the applicant name and each document name, and ID format checks.")

    async def run(self, msg, notes):
        await self.llm_tool_rounds(notes, rounds=2)
        await self.fallback(notes, ["case_get"])
        if notes.get("case") is None:
            raise Abstain("case record could not be read")
        await self.fallback(notes, ["applicant_get", "case_history", "required_docs", "name_match_score", "validate_id_format"])
        dobs = {d: e["dob"] for d, e in notes["per_doc"].items() if e.get("dob")}
        ap = {d: e["doc_date"] for d, e in notes["per_doc"].items() if notes["doc_types"].get(d) == "address_proof" and e.get("doc_date")}
        income = next((e["monthly_income_inr"] for d, e in notes["per_doc"].items()
                       if notes["doc_types"].get(d) == "salary_slip" and e.get("monthly_income_inr") is not None), None)
        facts = {"case_id": notes["case_id"], "product_code": notes["product_code"], "required_docs": notes["required_docs"],
                 "doc_types": notes["doc_types"], "dobs": dobs, "address_proof_dates": ap, "monthly_income_inr": income,
                 "emi_inr": notes["emi_inr"], "name_scores": notes["name_scores"], "unmasked_aadhaar_docs": notes["unmasked_aadhaar_docs"],
                 "history": notes["history"]}
        notes["facts"] = facts
        res = await self.call(notes, "evaluate_rules", {"facts_json": json.dumps(facts), "as_of": notes["as_of"]}, chosen_by="always")
        notes["rules"] = res
        if "K02" in res["reason_codes"]:
            m = re.match(r"(\S+)", res["details"]["K02"])
            notes["citations"].add(f"cases:{m.group(1)}")
        if notes["product_code"]:
            notes["citations"].add(f"products:{notes['product_code']}")
        return res


class Orchestrator:
    name = "orchestrator"

    def __init__(self, hub, llm, trace):
        self.hub, self.llm, self.trace = hub, llm, trace
        self.agents = {a.name: a for a in (ClassifierAgent(hub, llm, trace), ExtractorAgent(hub, llm, trace), VerifierAgent(hub, llm, trace))}

    async def delegate(self, notes, to, goal, inputs):
        msg = {"from": self.name, "to": to, "goal": goal, "inputs": inputs}
        notes["messages"].append(msg)
        notes["agents_called"].append(to)
        self.trace.log(self.name, "delegate", None, msg)
        out = await self.agents[to].run(msg, notes)
        notes["messages"].append({"from": to, "to": self.name, "goal": "result", "inputs": out})
        return out

    async def plan(self, text, notes):
        """Work out what is asked. IDs are taken only from the request text (never invented by the LLM)."""
        cases, apps = CASE_RE.findall(text), APP_RE.findall(text)
        llm_plan = await self.llm.json(
            "You route requests for a loan KYC system that can only DECIDE loan applications (approve/reject/escalate). "
            'Reply JSON {"intent": "decide_loan" | "other_question" | "unclear", "case_id": str|null, "applicant_id": str|null, '
            '"clarifying_question": str|null, "reason": str|null}. Use other_question for anything that is not a loan decision '
            "(credit score, interest rate, ...). Use unclear if no case or applicant ID is given.", text) or {}
        plan = {"case_ids": cases, "applicant_ids": apps, "llm": llm_plan}
        self.trace.log(self.name, "plan", None, plan)
        if UNSUPPORTED.search(text) or (llm_plan.get("intent") == "other_question" and not re.search(
                r"decid|decision|approv|reject|process|kyc|check|निर्णय|फैसला", text, re.I)):
            return "abstained", "This information is not in the case data; the system only decides loan applications."
        if len(set(cases)) > 1:
            return "needs_clarification", f"Which case should I decide: {', '.join(sorted(set(cases)))}?"
        if cases:
            notes["case_id"] = cases[0]
            return "go", None
        if len(set(apps)) == 1:
            notes["applicant_id"] = apps[0]
            hist = await self.hub.call("case_history", {"applicant_id": apps[0]}, self.trace, self.name)
            open_cases = [c["case_id"] for c in hist.get("cases", []) if c["status"] == "open"]
            if not hist.get("cases"):
                return "abstained", f"No loan cases found for applicant {apps[0]}."
            if len(open_cases) == 1:
                notes["case_id"] = open_cases[0]
                return "go", None
            if not open_cases:
                return "abstained", f"Applicant {apps[0]} has no open loan application."
            return "needs_clarification", f"Applicant {apps[0]} has {len(open_cases)} open cases ({', '.join(open_cases)}). Which one should I decide?"
        q = llm_plan.get("clarifying_question") or "Please share the loan case ID (e.g. C0042) or applicant ID you want me to decide."
        return "needs_clarification", q

    async def officer_note(self, notes, res):
        det = "; ".join(f"{k}: {v}" for k, v in res["details"].items()) or "all checks passed"
        default = f"Decision: {res['decision']} for case {notes['case_id']} ({notes['product_code']}). {det}."
        ans = await self.llm.json(
            "Write a short note (max 60 words) for a loan officer explaining the decision. Use only the given facts. "
            'Reply JSON {"note": "..."}', safe({"decision": res["decision"], "reason_codes": res["reason_codes"], "details": res["details"]}))
        note = (ans or {}).get("note") or default
        if not all(c in note for c in res["reason_codes"]):
            note = default  # keep the note faithful: it must mention every reason code
        words = safe(note).strip('"').split()
        return " ".join(words[:100])

    async def handle(self, req_id, inp):
        as_of = inp.get("as_of") or datetime.now(IST).isoformat(timespec="seconds")
        notes = new_notes(req_id, as_of)
        text = inp.get("text", "")
        try:
            status, msg = await self.plan(text, notes)
            if status != "go":
                return self.finish(notes, status, msg)
            cid = notes["case_id"]
            await self.delegate(notes, "classifier_agent", "Identify the type of each document of the case", {"case_id": cid})
            await self.delegate(notes, "extractor_agent", "Read name, DOB, income and dates from the documents", {"doc_ids": list(notes["texts"])})
            res = await self.delegate(notes, "verifier_agent", "Check documents against each other and the loan rules",
                                      {"case_id": cid, "as_of": as_of})
            ext = self.combine_extracted(notes)
            final = {"decision": res["decision"], "reason_codes": res["reason_codes"], "doc_types": notes["doc_types"],
                     "extracted": ext, "missing_docs": res["missing_docs"], "officer_note": await self.officer_note(notes, res)}
            return self.finish(notes, "answered", None, final)
        except Abstain as e:
            return self.finish(notes, "abstained", str(e))
        except ToolFailed as e:
            return self.finish(notes, "abstained", f"A required tool kept failing: {e}")

    @staticmethod
    def combine_extracted(notes):
        by_type = lambda t: [notes["per_doc"][d] for d, ty in notes["doc_types"].items() if ty == t and d in notes["per_doc"]]
        pick = lambda field, order: next((e[field] for t in order for e in by_type(t) if e.get(field) is not None), None)
        order = ["id_card", "salary_slip", "address_proof", "other"]
        name = pick("name", order) or (notes["applicant"] or {}).get("name")
        inc = pick("monthly_income_inr", ["salary_slip"])
        return {"name": name, "dob": pick("dob", order), "monthly_income_inr": int(inc) if isinstance(inc, (int, float)) else inc}

    def finish(self, notes, status, msg, final=None):
        if final is None:
            final = {"decision": None, "reason_codes": [], "doc_types": notes["doc_types"], "extracted": None,
                     "missing_docs": [], "officer_note": msg}
            final["clarification_question" if status == "needs_clarification" else "abstain_reason"] = msg
        row = {"case_id": notes["request_id"], "status": status, "final_answer": final, "citations": sorted(notes["citations"])}
        self.trace.log(self.name, "final", None, {"status": status, "llm_calls": self.llm.calls, "agents": notes["agents_called"]})
        return json.loads(safe(row)), notes
