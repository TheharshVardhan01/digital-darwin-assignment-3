"""MCP server `kyc_rules` (stdio): ID checks, name matching, required documents and the K01-K07 rules.

Tools: validate_id_format, name_match_score, required_docs (+ evaluate_rules, which applies K01-K07
so the decision logic lives in one deterministic, testable place).
"""
import json

from mcp.server import MCPServer

from servers import rules
from servers.common import connect, split_csv

mcp = MCPServer("kyc_rules")


@mcp.tool(description="Check the format of an ID number. id_type is 'aadhaar' or 'pan'. Never echoes full Aadhaar numbers.")
def validate_id_format(id_type: str, value: str) -> str:
    return json.dumps(rules.validate_id_format(id_type, value))


@mcp.tool(description="Similarity score 0-1 between two person names (ignores case, titles, word order; handles initials).")
def name_match_score(name_a: str, name_b: str) -> str:
    return json.dumps({"name_a": name_a, "name_b": name_b, "score": rules.name_match_score(name_a, name_b)}, ensure_ascii=False)


@mcp.tool(description="List the document types required for a loan product code (PL, BL, GL).")
def required_docs(product_code: str) -> str:
    try:
        with connect() as con:
            r = con.execute("SELECT required_docs FROM products WHERE product_code=?", (product_code,)).fetchone()
        docs = split_csv(r["required_docs"]) if r else rules.DEFAULT_REQUIRED.get(product_code)
    except Exception:
        docs = rules.DEFAULT_REQUIRED.get(product_code)
    if docs is None:
        return json.dumps({"product_code": product_code, "error": "unknown product"})
    return json.dumps({"product_code": product_code, "required_docs": docs})


@mcp.tool(description="Apply loan rules K01-K07 to collected case facts (JSON object) as of an ISO datetime; returns decision and reason codes.")
def evaluate_rules(facts_json: str, as_of: str = "") -> str:
    return json.dumps(rules.evaluate(json.loads(facts_json), as_of or None))


if __name__ == "__main__":
    mcp.run("stdio")
