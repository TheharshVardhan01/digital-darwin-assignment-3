"""MCP server `case_db` (stdio): applicants and loan cases from the SQLite DB at $DATA_DB.

Tools: applicant_get, case_get, case_history.
"""
import json

from mcp.server import MCPServer

from servers.common import connect, split_csv

mcp = MCPServer("case_db")


def _case(r):
    return {"case_id": r["case_id"], "applicant_id": r["applicant_id"], "product_code": r["product_code"],
            "emi_inr": r["emi_inr"], "status": r["status"], "decided_at": r["decided_at"],
            "reason_codes": split_csv(r["reason_codes"])}


@mcp.tool(description="Get an applicant's name and date of birth by applicant_id.")
def applicant_get(applicant_id: str) -> str:
    with connect() as con:
        r = con.execute("SELECT * FROM applicants WHERE applicant_id=?", (applicant_id,)).fetchone()
    if not r:
        return json.dumps({"applicant_id": applicant_id, "error": "applicant not found"})
    return json.dumps(dict(r), ensure_ascii=False)


@mcp.tool(description="Get one loan case: applicant_id, product_code, emi_inr, status, decided_at, reason_codes.")
def case_get(case_id: str) -> str:
    with connect() as con:
        r = con.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
    if not r:
        return json.dumps({"case_id": case_id, "error": "case not found"})
    return json.dumps(_case(r))


@mcp.tool(description="List all loan cases of an applicant (past decisions, statuses and dates), newest first.")
def case_history(applicant_id: str) -> str:
    with connect() as con:
        rows = con.execute("SELECT * FROM cases WHERE applicant_id=? ORDER BY COALESCE(decided_at,'') DESC",
                           (applicant_id,)).fetchall()
    return json.dumps({"applicant_id": applicant_id, "cases": [_case(r) for r in rows]})


if __name__ == "__main__":
    mcp.run("stdio")
